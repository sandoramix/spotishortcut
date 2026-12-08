"""Library-wide changes: playlists from Liked Songs by date, and moving every
song of a playlist into / out of another playlist or Liked Songs."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Iterator, Optional

from app.db import Playlist
from app.events import log
from app.liked_playlists import Group, Hemisphere, Period, group_liked, parse_added_at
from app.messages import AppError, Code

if TYPE_CHECKING:
    from app.custom_spotify import CustomSpotify

LIKED = "liked"  # bulk target meaning Liked Songs instead of a playlist


@dataclass
class PlannedPlaylist:
    group: Group
    existing: Optional[Playlist]  # own playlist with the same name, filled up instead of a new one
    new_count: int                # songs it would gain


class LibraryTools:
    def __init__(self, spotify: "CustomSpotify") -> None:
        self.sp = spotify
        self._busy = threading.Lock()
        self._liked: Optional[list[tuple[str, str]]] = None  # (added_at, track id), cached per session
        self.liked_loaded_at: Optional[datetime] = None

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        """One library change at a time (a second one is refused, not queued)."""
        if not self._busy.acquire(blocking=False):
            raise AppError(Code.LIBRARY_BUSY)
        try:
            yield
        finally:
            self._busy.release()

    # ── Liked Songs -> playlists by date ────────────────────────────────────

    def liked(self, reload: bool = False) -> list[tuple[str, str]]:
        if self._liked is None or reload:
            self._liked = [(added_at, raw["id"]) for added_at, raw in self.sp.api.liked_songs() if raw.get("id")]
            self.liked_loaded_at = datetime.now(timezone.utc)
        return self._liked

    def _own_by_name(self) -> dict[str, Playlist]:
        by_name: dict[str, Playlist] = {}
        for p in self.sp.db.list_playlists():  # synced playlists are the user's own
            by_name.setdefault(p.name, p)
        return by_name

    def plan(self, template: str, period: Period, hemisphere: Hemisphere,
             reload: bool = False) -> list[PlannedPlaylist]:
        groups = group_liked(self.liked(reload), template, period, hemisphere)
        own = self._own_by_name()
        plans = []
        for g in groups:
            existing = own.get(g.name)
            have = set(self.sp.db.playlist_track_ids(existing.id)) if existing else set()
            plans.append(PlannedPlaylist(g, existing, sum(1 for t in g.track_ids if t not in have)))
        return plans

    def create(self, template: str, period: Period, hemisphere: Hemisphere, names: list[str],
               public: bool = False) -> tuple[int, int, int]:
        """Create (or fill up) the named playlists. Returns (created, updated, songs added)."""
        with self._exclusive():
            wanted = set(names)
            created = updated = added = 0
            for plan in self.plan(template, period, hemisphere):
                group = plan.group
                if group.name not in wanted:
                    continue
                if plan.existing:
                    playlist_id = plan.existing.id
                    self.sp.sync.sync_playlist(playlist_id)  # compare with its current content
                    have = set(self.sp.db.playlist_track_ids(playlist_id))
                    missing = [t for t in group.track_ids if t not in have]
                    if not missing:
                        continue
                    updated += 1
                else:
                    first, last = parse_added_at(group.first_added), parse_added_at(group.last_added)
                    description = f"Songs liked {first:%b %Y} - {last:%b %Y}. Made with SpotiShortcut."
                    playlist_id = self.sp.api.create_playlist(group.name, description, public)["id"]
                    missing = group.track_ids
                    created += 1
                self.sp.api.add_to_playlist(playlist_id, missing)  # oldest like first
                added += len(missing)
                self.sp.sync.sync_playlist(playlist_id)
            log(Code.LIKED_PLAYLISTS_DONE, "success", created=created, updated=updated, added=added)
            return created, updated, added

    # ── every song of a playlist ────────────────────────────────────────────

    def bulk(self, playlist_id: str, target: str, add: bool) -> int:
        """Add every song of a playlist to `target` (a playlist id or LIKED),
        or remove them from it. Removing from the playlist itself empties it.
        Returns how many songs changed."""
        with self._exclusive():
            sp = self.sp
            if sp.sync.sync_playlist(playlist_id) is None:
                raise AppError(Code.UNKNOWN_PLAYLIST, playlist_id=playlist_id)
            ids = sp.db.playlist_track_ids(playlist_id)
            if target == LIKED:
                liked = sp.api.liked_contains(ids) if ids else []
                change = [t for t, is_liked in zip(ids, liked) if is_liked != add]
                (sp.api.like if add else sp.api.unlike)(change)
                self._liked = None  # liked dates changed: reload next time
                target_name = "Liked Songs"
            else:
                target_playlist = sp.sync.sync_playlist(target)
                if target_playlist is None:
                    raise AppError(Code.UNKNOWN_PLAYLIST, playlist_id=target)
                have = set(sp.db.playlist_track_ids(target))
                change = [t for t in ids if (t in have) != add]
                (sp.api.add_to_playlist if add else sp.api.remove_from_playlist)(target, change)
                if change:
                    sp.sync.sync_playlist(target)
                target_name = target_playlist.name
            log(Code.BULK_ADDED if add else Code.BULK_REMOVED, "success", count=len(change), target=target_name)
            return len(change)

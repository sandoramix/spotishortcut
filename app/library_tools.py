"""Library-wide changes: playlists from Liked Songs by date, and moving every
song of a playlist into / out of another playlist or Liked Songs."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Iterator, Optional, Union

from app.db import Playlist
from app.events import log
from app.liked_playlists import (Group, Hemisphere, LikedSong, Period, SplitOptions, parse_added_at,
                                 split_liked)
from app.messages import AppError, Code
from app.sync import LIKED_SYNCED_AT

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
        """(ISO added_at, track id), newest first. Kept in the database by
        the library sync; `reload` reads it from Spotify now."""
        if reload or self.liked_loaded_at() is None:
            self.sp.sync.sync_liked(force=reload)
        return self.sp.db.liked()

    def liked_loaded_at(self) -> Optional[str]:
        return self.sp.db.get_cache_state(LIKED_SYNCED_AT)

    def _own_by_name(self) -> dict[str, Playlist]:
        by_name: dict[str, Playlist] = {}
        for p in self.sp.db.list_playlists():  # synced playlists are the user's own
            by_name.setdefault(p.name, p)
        return by_name

    def liked_songs(self, reload: bool = False) -> list[LikedSong]:
        """Liked Songs with what the splits need (artist, release date, last play)."""
        self.liked(reload)  # read from Spotify if needed
        return [LikedSong(added_at=a, track_id=t, artist=ar, release=rel, last_played=lp)
                for a, t, ar, rel, lp in self.sp.db.liked_songs()]

    @staticmethod
    def _options(options: Union[str, SplitOptions], period: Optional[Period], hemisphere: Hemisphere) -> SplitOptions:
        if isinstance(options, SplitOptions):
            return options
        return SplitOptions(template=options, period=period or "season", hemisphere=hemisphere)

    def plan(self, options: Union[str, SplitOptions], period: Optional[Period] = None,
             hemisphere: Hemisphere = "north", reload: bool = False) -> list[PlannedPlaylist]:
        """The playlists a split would make. `options`: SplitOptions, or (older
        call shape) a name template followed by period and hemisphere."""
        groups = split_liked(self.liked_songs(reload), self._options(options, period, hemisphere))
        own = self._own_by_name()
        plans = []
        for g in groups:
            existing = own.get(g.name)
            have = set(self.sp.db.playlist_track_ids(existing.id)) if existing else set()
            plans.append(PlannedPlaylist(g, existing, sum(1 for t in g.track_ids if t not in have)))
        return plans

    def create(self, options: Union[str, SplitOptions], period: Optional[Period] = None,
               hemisphere: Hemisphere = "north", names: Optional[list[str]] = None,
               public: bool = False) -> tuple[int, int, int]:
        """Create (or fill up) the named playlists. Returns (created, updated, songs added)."""
        options = self._options(options, period, hemisphere)
        with self._exclusive():
            wanted = set(names or [])
            created = updated = added = 0
            for plan in self.plan(options):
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
                    if options.split == "date":
                        description = f"Songs liked {first:%b %Y} - {last:%b %Y}. Made with SpotiShortcut."
                    else:
                        description = "From Liked Songs. Made with SpotiShortcut."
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
                sp.remember_liked(change, add)
                if change:
                    sp.sync.sync_liked(force=True)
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

    # ── chosen songs (from the playlist / Liked Songs views) ────────────────

    def add_tracks(self, track_ids: list[str], target: str, new_name: Optional[str] = None,
                   public: bool = False) -> tuple[int, str]:
        """Add songs to a playlist (or LIKED), skipping those already there.
        With `new_name`, a new playlist gets them instead. Returns (added, target name)."""
        with self._exclusive():
            sp = self.sp
            if new_name:
                playlist = sp.api.create_playlist(new_name.strip(), "Made with SpotiShortcut.", public)
                target, name, have = playlist["id"], new_name.strip(), set()
            elif target == LIKED:
                liked = sp.api.liked_contains(track_ids) if track_ids else []
                have, name = {t for t, is_liked in zip(track_ids, liked) if is_liked}, "Liked Songs"
            else:
                playlist = sp.sync.sync_playlist(target)
                if playlist is None:
                    raise AppError(Code.UNKNOWN_PLAYLIST, playlist_id=target)
                have, name = set(sp.db.playlist_track_ids(target)), playlist.name
            change = list(dict.fromkeys(t for t in track_ids if t not in have))
            if change:
                if target == LIKED:
                    sp.api.like(change)
                    sp.remember_liked(change, True)
                    sp.sync.sync_liked(force=True)
                else:
                    sp.api.add_to_playlist(target, change)
                    sp.sync.sync_playlist(target)
            log(Code.BULK_ADDED, "success", count=len(change), target=name)
            return len(change), name

    def remove_tracks(self, source: str, track_ids: list[str]) -> int:
        """Remove songs from a playlist, or unlike them (source LIKED)."""
        with self._exclusive():
            sp = self.sp
            ids = list(dict.fromkeys(track_ids))
            if source == LIKED:
                sp.api.unlike(ids)
                sp.remember_liked(ids, False)
                sp.db.unlike_local(ids)
                name = "Liked Songs"
            else:
                playlist = sp.db.get_playlist(source) or sp.sync.sync_playlist(source)
                if playlist is None:
                    raise AppError(Code.UNKNOWN_PLAYLIST, playlist_id=source)
                sp.api.remove_from_playlist(source, ids)
                sp.sync.sync_playlist(source)
                name = playlist.name
            log(Code.BULK_REMOVED, "success", count=len(ids), target=name)
            return len(ids)

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Callable, Iterator, Optional

from spotipy import Spotify
from spotipy.exceptions import SpotifyException

from app.db import Database, Playlist, Track
from app.db.database import now_iso
from app.spotify_api import SpotifyApi

LIKED_MARKER = "liked_marker"
LIKED_SYNCED_AT = "liked_synced_at"


@dataclass
class SyncResult:
    fetched: int = 0     # playlists whose tracks were downloaded
    unchanged: int = 0   # playlists skipped because the snapshot matched
    removed: int = 0     # playlists deleted locally
    error: Optional[BaseException] = None


def iter_items(session: Spotify, page: Optional[dict]) -> Iterator[dict[str, Any]]:
    """Walk every item of a paginated Spotify response."""
    while page:
        yield from page.get("items") or []
        page = session.next(page) if page.get("next") else None


class LibrarySync:
    """Keeps the local DB in step with the user's own playlists.

    Only playlists whose snapshot_id changed are downloaded again, so a
    restart with no remote changes costs a single paged request.
    """

    def __init__(self, session: Spotify, db: Database, user_id: str) -> None:
        self.session = session
        self.api = SpotifyApi(session)
        self.db = db
        self.user_id = user_id
        self._lock = threading.Lock()
        self.done = threading.Event()

    def run(self) -> SyncResult:
        result = SyncResult()
        with self._lock:
            owned = [
                p for p in iter_items(self.session, self.session.current_user_playlists(limit=50))
                if p and (p.get("owner") or {}).get("id") == self.user_id
            ]
            for remote in owned:
                local = self.db.get_playlist(remote["id"])
                if local and local.snapshot_id and local.snapshot_id == remote.get("snapshot_id"):
                    result.unchanged += 1
                    continue
                self._store(Playlist.from_api(remote))
                result.fetched += 1
            result.removed = self.db.delete_playlists_except(p["id"] for p in owned)
            self.sync_liked()
            self.db.prune_orphans()
        return result

    def sync_playlist(self, playlist_id: str) -> Optional[Playlist]:
        """Fetch one playlist on demand (e.g. a hotkey fired before the full
        sync reached it). Returns None if Spotify doesn't know the id."""
        try:
            remote = self.session.playlist(playlist_id, fields="id,name,owner(id),snapshot_id,images")
        except SpotifyException:
            return None
        playlist = Playlist.from_api(remote)
        self._store(playlist)
        return playlist

    def start_background(self, on_done: Optional[Callable[[SyncResult], None]] = None) -> threading.Thread:
        def worker() -> None:
            try:
                result = self.run()
            except Exception as e:  # network down, token revoked, ...
                result = SyncResult(error=e)
            self.done.set()
            if on_done:
                on_done(result)

        thread = threading.Thread(target=worker, name="library-sync", daemon=True)
        thread.start()
        return thread

    def sync_liked(self, force: bool = False) -> bool:
        """Re-read Liked Songs if they changed since last time. True if read."""
        marker = self.api.liked_marker()
        if not force and self.db.get_cache_state(LIKED_MARKER) == marker:
            return False
        items = [(added_at, t) for added_at, t in
                 ((a, Track.from_api(raw)) for a, raw in self.api.liked_songs()) if t]
        self.db.replace_liked(items)
        self.db.set_cache_state(LIKED_MARKER, marker)
        self.db.set_cache_state(LIKED_SYNCED_AT, now_iso())
        return True

    def _store(self, playlist: Playlist) -> None:
        tracks, added = [], {}
        for added_at, raw in self.api.playlist_items(playlist.id):
            track = Track.from_api(raw)
            if track:
                tracks.append(track)
                if added_at:
                    added.setdefault(track.id, added_at)
        self.db.replace_playlist(playlist, tracks, added)


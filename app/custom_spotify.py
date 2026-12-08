from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from spotipy import Spotify
from spotipy.exceptions import SpotifyException
from spotipy.oauth2 import SpotifyPKCE

from app.credentials import DatabaseTokenCache, read_client_id, redirect_url
from app.db import Database, Playlist, Track
from app.events import log
from app.messages import Code
from app.library_tools import LibraryTools
from app.spotify_api import SpotifyApi
from app.history import HistoryRecorder
from app.sync import LibrarySync, SyncResult
from app.utils import SCOPES

VOLUME_TRUST_SECONDS = 4.0  # how long our own volume change beats Spotify's report
VOLUME_SEEN_SECONDS = 5.0  # how long a volume read from Spotify is used by hotkeys
SEEK_TRUST_SECONDS = 3.0  # same for a seek: Spotify reports the old position for a moment


def track_params(track: Track, playlist: Optional[Playlist] = None) -> dict:
    """Message parameters for a track (artists stay a list)."""
    params: dict = {"track": track.name, "artists": [a.name for a in track.artists]}
    if playlist:
        params["playlist"] = playlist.name
    return params


def log_sync_result(result: SyncResult) -> None:
    if result.error:
        log(Code.SYNC_FAILED, "error", error=str(result.error))
    else:
        log(Code.SYNC_DONE, "success", updated=result.fetched, unchanged=result.unchanged, removed=result.removed)


class CustomSpotify:
    """Playback/library actions the hotkeys and the GUI call."""

    def __init__(self, db: Database) -> None:
        """`db` must already hold a Client ID (see app.credentials).
        Blocks until the user is logged in (opens the browser the first time)."""
        client_id = read_client_id(db)
        if not client_id:
            raise RuntimeError("No Spotify Client ID configured")
        # PKCE: no client secret needed. spotipy refreshes the access token
        # by itself when it expires, so no refresh timer thread is needed.
        self.oauth = SpotifyPKCE(
            client_id=client_id,
            redirect_uri=redirect_url(db),
            scope=SCOPES,
            cache_handler=DatabaseTokenCache(db),
        )
        self.session = Spotify(oauth_manager=self.oauth)
        me = self.session.current_user()
        self.user_id: str = me["id"]
        self.display_name: str = me.get("display_name") or self.user_id
        log(Code.LOGGED_IN, "success", user=self.display_name)

        self.db = db
        self.api = SpotifyApi(self.session)  # endpoints spotipy calls on removed paths
        self.sync = LibrarySync(self.session, self.db, self.user_id)
        self.tools = LibraryTools(self)
        self.history = HistoryRecorder(self.api, self.db)
        self._liked_lock = threading.Lock()
        self._volume_lock = threading.Lock()
        self._volume: Optional[tuple[int, float]] = None  # (percent we set, when)
        self._unmuted: Optional[int] = None  # volume before mute
        self._seen_volume: Optional[tuple[int, float]] = None  # (percent Spotify reported, when)
        self._seek: Optional[tuple[str, int, float]] = None  # (track id, position ms, when)
        self._liked_cache: dict[str, tuple[bool, float]] = {}  # track id -> (liked, checked at)
        self.syncing = False
        self.sync_library()
        self.history.start()

    def sync_library(self, on_done: Optional[Callable[[SyncResult], None]] = None) -> bool:
        """Start a background sync. False if one is already running."""
        if self.syncing:
            return False
        self.syncing = True
        log(Code.SYNC_STARTED)

        def done(result: SyncResult) -> None:
            self.syncing = False
            log_sync_result(result)
            if on_done:
                on_done(result)

        self.sync.start_background(done)
        return True

    # ── playback ────────────────────────────────────────────────────────────

    def playback(self) -> Optional[dict]:
        """Raw playback state, None when nothing is playing on any device."""
        return self.session.current_playback() or None

    def _require_playback(self) -> Optional[dict]:
        raw = self.playback()
        if not raw:
            log(Code.NO_PLAYBACK, "warning")
        return raw

    def current_track(self) -> Optional[Track]:
        raw = self.session.currently_playing()
        track = Track.from_api((raw or {}).get("item"))
        if track is None:
            log(Code.NOTHING_PLAYING, "warning")
        return track

    def loop_toggle(self) -> None:
        playback = self._require_playback()
        if not playback:
            return
        next_state = {"off": "context", "context": "track"}.get(playback["repeat_state"], "off")
        self.session.repeat(next_state)
        log({"off": Code.REPEAT_OFF, "context": Code.REPEAT_CONTEXT, "track": Code.REPEAT_TRACK}[next_state])

    def shuffle_toggle(self) -> None:
        playback = self._require_playback()
        if not playback:
            return
        enabled = not playback["shuffle_state"]
        self.session.shuffle(enabled)
        log(Code.SHUFFLE_ON if enabled else Code.SHUFFLE_OFF)

    def play_pause(self) -> None:
        playback = self._require_playback()
        if not playback:
            return
        if playback.get("is_playing"):
            self.session.pause_playback()
            log(Code.PLAYBACK_PAUSED)
        else:
            self.session.start_playback()
            log(Code.PLAYBACK_RESUMED)

    # ── volume ──────────────────────────────────────────────────────────────

    def _device_volume(self) -> Optional[int]:
        """The active device's volume. Right after a change the value we set
        is used: Spotify reports the new one with a delay, and quick repeated
        presses would otherwise all start from the old value."""
        with self._volume_lock:
            if self._volume and time.monotonic() - self._volume[1] < VOLUME_TRUST_SECONDS:
                return self._volume[0]
            if self._seen_volume and time.monotonic() - self._seen_volume[1] < VOLUME_SEEN_SECONDS:
                return self._seen_volume[0]
        playback = self._require_playback()
        if not playback:
            return None
        device = playback.get("device") or {}
        if not device.get("supports_volume", True) or device.get("volume_percent") is None:
            log(Code.VOLUME_UNSUPPORTED, "warning", device=device.get("name") or "?")
            return None
        return int(device["volume_percent"])

    def note_volume(self, percent: Optional[int]) -> None:
        """A volume just read from Spotify (the GUI polls it): hotkeys can
        start from it without asking again."""
        if percent is None:
            return
        with self._volume_lock:
            if not (self._volume and time.monotonic() - self._volume[1] < VOLUME_TRUST_SECONDS):
                self._seen_volume = (percent, time.monotonic())

    def recent_volume(self) -> Optional[int]:
        """The volume set here in the last few seconds, if any."""
        with self._volume_lock:
            if self._volume and time.monotonic() - self._volume[1] < VOLUME_TRUST_SECONDS:
                return self._volume[0]
        return None

    def set_volume(self, percent: int, announce: bool = False) -> int:
        percent = max(0, min(100, int(percent)))
        self.session.volume(percent)
        with self._volume_lock:
            if percent > 0:
                self._unmuted = None
            self._volume = (percent, time.monotonic())
        if announce:
            log(Code.VOLUME, volume=percent)
        return percent

    def volume_step(self, delta: int) -> None:
        current = self._device_volume()
        if current is not None:
            self.set_volume(current + delta, announce=True)

    def mute_toggle(self) -> None:
        """Volume 0, or back to the volume before muting."""
        current = self._device_volume()
        if current is None:
            return
        if current > 0:
            self.set_volume(0)
            with self._volume_lock:
                self._unmuted = current
            log(Code.MUTED)
        else:
            self.set_volume(self._unmuted or 50, announce=True)

    # ── seek ────────────────────────────────────────────────────────────────

    def seek(self, track_id: str, position_ms: int) -> None:
        position_ms = max(0, int(position_ms))
        self.session.seek_track(position_ms)
        with self._volume_lock:
            self._seek = (track_id, position_ms, time.monotonic())

    def recent_position(self, track_id: str, playing: bool) -> Optional[int]:
        """Where a seek made here in the last seconds put this track (moving on
        since then while playing), or None."""
        with self._volume_lock:
            if not self._seek or self._seek[0] != track_id:
                return None
            _, position, at = self._seek
        since = time.monotonic() - at
        if since >= SEEK_TRUST_SECONDS:
            return None
        return position + int(since * 1000) if playing else position

    def devices(self) -> list[dict]:
        """Spotify apps the user is logged into right now (raw API items)."""
        return (self.session.devices() or {}).get("devices") or []

    def play_on(self, device_id: str) -> None:
        """Move playback to a device and start playing there."""
        self.session.transfer_playback(device_id, force_play=True)

    def next_track(self) -> None:
        if self._require_playback():
            self.session.next_track()
            log(Code.SKIPPED_NEXT)

    def previous_track(self) -> None:
        if self._require_playback():
            self.session.previous_track()
            log(Code.SKIPPED_PREVIOUS)

    # ── liked songs ─────────────────────────────────────────────────────────

    def is_liked(self, track_id: str, max_age: float = 0.0) -> bool:
        """Ask Spotify, or answer from the cache if it is at most `max_age` s old.
        Every like/unlike made here updates the cache, so the GUI sees hotkey
        changes right away."""
        with self._liked_lock:
            cached = self._liked_cache.get(track_id)
        if cached and time.monotonic() - cached[1] <= max_age:
            return cached[0]
        liked = self.api.liked_contains([track_id])[0]
        self.remember_liked([track_id], liked)
        return liked

    def remember_liked(self, track_ids: list[str], liked: bool) -> None:
        with self._liked_lock:
            for track_id in track_ids:
                self._liked_cache[track_id] = (liked, time.monotonic())

    def forget_liked(self, track_ids: Optional[list[str]] = None) -> None:
        """Drop cached liked states (all of them by default)."""
        with self._liked_lock:
            if track_ids is None:
                self._liked_cache.clear()
            for track_id in track_ids or ():
                self._liked_cache.pop(track_id, None)

    def set_liked(self, liked: bool, track: Optional[Track] = None) -> bool:
        """Make `track` (default: the playing one) liked or not.
        Returns True if anything changed."""
        track = track or self.current_track()
        if not track:
            return False
        changed = self.is_liked(track.id) != liked
        if changed:
            if liked:
                self.api.like([track.id])
            else:
                self.api.unlike([track.id])
            self.db.set_liked_local(track, liked)
            self.remember_liked([track.id], liked)
            log(Code.LIKED if liked else Code.UNLIKED, "success", **track_params(track))
        else:
            log(Code.ALREADY_LIKED if liked else Code.ALREADY_UNLIKED, **track_params(track))
        return changed

    def add_current_to_liked(self) -> None:
        self.set_liked(True)

    def remove_current_from_liked(self) -> None:
        self.set_liked(False)

    def toggle_liked(self) -> None:
        """Like the playing song, or unlike it if it already is."""
        track = self.current_track()
        if track:
            self.set_liked(not self.is_liked(track.id), track)

    # ── playlists ───────────────────────────────────────────────────────────

    def set_in_playlist(self, playlist_id: str, present: bool, track: Optional[Track] = None) -> bool:
        """Add `track` (default: the playing one) to a playlist, or remove it.
        Returns True if anything changed."""
        track = track or self.current_track()
        if not track:
            return False

        playlist = self.db.get_playlist(playlist_id) or self.sync.sync_playlist(playlist_id)
        if playlist is None:
            log(Code.UNKNOWN_PLAYLIST, "error", playlist_id=playlist_id)
            return False

        changed = self.db.playlist_has_track(playlist_id, track.id) != present
        try:
            if changed and present:
                self.api.add_to_playlist(playlist_id, [track.id])
                self.db.add_to_playlist(playlist_id, track)
            elif changed:
                self.api.remove_from_playlist(playlist_id, [track.id])
                self.db.remove_from_playlist(playlist_id, track.id)
        except SpotifyException as e:
            log(Code.SPOTIFY_REFUSED, "error", error=str(e.msg))
            return False

        if changed:
            log(Code.ADDED_TO_PLAYLIST if present else Code.REMOVED_FROM_PLAYLIST, "success",
                **track_params(track, playlist))
        else:
            log(Code.ALREADY_IN_PLAYLIST if present else Code.NOT_IN_PLAYLIST, **track_params(track, playlist))
        return changed

    def add_current_to_playlist(self, playlist_id: str) -> None:
        self.set_in_playlist(playlist_id, True)

    def remove_current_from_playlist(self, playlist_id: str) -> None:
        self.set_in_playlist(playlist_id, False)

    def toggle_in_playlist(self, playlist_id: str) -> None:
        """Add the playing song to a playlist, or remove it if already there."""
        track = self.current_track()
        if not track:
            return
        if self.db.get_playlist(playlist_id) is None:
            self.sync.sync_playlist(playlist_id)
        self.set_in_playlist(playlist_id, not self.db.playlist_has_track(playlist_id, track.id), track)

    def seek_by(self, delta_ms: int) -> None:
        """Jump forward (or back, if negative) in the playing song."""
        playback = self._require_playback()
        if not playback or not playback.get("item"):
            return
        item = playback["item"]
        position = self.recent_position(item["id"], bool(playback.get("is_playing")))
        if position is None:
            position = playback.get("progress_ms") or 0
        target = min(max(0, position + delta_ms), max(0, (item.get("duration_ms") or 0) - 1000))
        self.seek(item["id"], target)

    # ── shutdown ────────────────────────────────────────────────────────────

    def exit(self) -> None:
        self.history.stop()
        self.db.close()

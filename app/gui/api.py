"""What the web UI can call.

Every public method of Api is callable from the frontend through the
generated client (app/gui/frontend/src/lib/api.gen.ts). Type hints are the
contract: arguments are validated against them, results serialized with
them, and the TypeScript types generated from them. So annotate every
parameter and return value, and use names the frontend may see.

Errors meant for the user are raised as AppError (a translatable code);
anything else reaches the UI as UNEXPECTED_ERROR.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import html
import webbrowser

import requests
from datetime import datetime, timezone
from pathlib import Path

from spotipy.exceptions import SpotifyException
from typing import TYPE_CHECKING, Any, Callable, Optional, get_type_hints

from pydantic import TypeAdapter, ValidationError, validate_call

from app import credentials
from app import events as activity
from app import keys, liked_playlists, playlist_sort, shortcuts as sc, updater
from app.hotkeys import HotkeyManager
from app.version import __version__
from app.library_tools import LIKED
from app.db import Shortcut, Track
from app.events import ActivityEvent, log
from app.gui import native
from app.gui.models import (AppState, LastShortcut, Device, Location, ResizeEdge, ViewMode, NowPlaying, NowPlayingPlaylist, PlaybackCommand, PlaylistRef,
                            PlaylistSummary, SaveShortcutsResult, SetupLocation, SetupOptions, Settings,
                            ShortcutsData, UpdateCheck, LikedOptions, LikedPreview, LikedGroupPreview, LikedResult,
                            HistoryImport, HistoryInfo, ImportKind, LibraryInfo, LibraryTrack, TracksAdded,
                            PlaylistDetails, NotificationLevel, Engine, SortCriterion, SortProgress, SortResult)
from app import history
from app.messages import AppError, Code, Message, message
from app.paths import APP_DIR, user_dir

if TYPE_CHECKING:
    from app.custom_spotify import CustomSpotify
    from app.gui.app import GuiApp
    from app.hotkeys import HotkeyManager

LIKED_OPTIONS = "liked_playlists_options"  # setting: last used LikedOptions (JSON)


def _split_options(o: "LikedOptions") -> liked_playlists.SplitOptions:
    return liked_playlists.SplitOptions(
        template=o.template, split=o.split, period=o.period, hemisphere=o.hemisphere,
        min_songs=max(1, o.min_songs), liked_from=o.liked_from or None, liked_to=o.liked_to or None,
        part_size=max(1, o.part_size))
_LIKED_TTL = 20.0  # seconds before re-asking Spotify whether a track is liked


PLAY_LIMIT = 100  # songs per "play these" (Spotify's queue takes a list of uris)


def _playlist_name(details: PlaylistDetails) -> str:
    name = details.name.strip()
    if not name:
        raise AppError(Code.PLAYLIST_NAME_EMPTY)
    return name[:100]


def _volume(device: dict, recent: Optional[int]) -> Optional[int]:
    """The device's volume; one we just set wins over Spotify's (delayed) report."""
    if not device.get("supports_volume", True) or device.get("volume_percent") is None:
        return None
    return recent if recent is not None else int(device["volume_percent"])


def _iso(seconds: Optional[int]) -> Optional[str]:
    return None if seconds is None else datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

class Api:
    def __init__(self, app: "GuiApp") -> None:
        self._app = app
        self._tracks: dict[str, Track] = {}               # last seen tracks, for actions by id
        self._lock = threading.Lock()
        self._sort_progress: Optional[SortProgress] = None
        self._sort_undo: dict[str, list[Optional[str]]] = {}  # playlist id -> uris before the last sort

    # ── helpers ─────────────────────────────────────────────────────────────

    def _spotify(self) -> "CustomSpotify":
        if self._app.spotify is None:
            raise AppError(Code.NOT_CONNECTED)
        return self._app.spotify

    def _hotkeys(self) -> "HotkeyManager":
        if self._app.hotkeys is None:
            raise AppError(Code.HOTKEYS_NOT_RUNNING)
        return self._app.hotkeys

    def _track(self, track_id: str) -> Track:
        with self._lock:
            track = self._tracks.get(track_id)
        if track is None:
            sp = self._spotify()
            track = sp.db.get_track(track_id) or Track.from_api(sp.session.track(track_id))
        if track is None:
            raise AppError(Code.UNKNOWN_TRACK)
        return track

    def _is_liked(self, track_id: str) -> bool:
        return self._spotify().is_liked(track_id, max_age=_LIKED_TTL)

    # ── app state & setup ───────────────────────────────────────────────────

    def state(self) -> AppState:
        app = self._app
        sp = app.spotify
        return AppState(
            status=app.status,
            error=app.error,
            data_dir=str(app.data_dir) if app.data_dir else None,
            user=sp.display_name if sp else None,
            paused=app.is_paused(),
            syncing=bool(sp and sp.syncing),
            tray=app.has_tray(),
            language=app.language(),
            view_mode=app.view_mode(),
            on_top=app.on_top(),
            opacity=app.opacity(),
            custom_titlebar=app.custom_titlebar(),
            backdrop=app.backdrop(),
            notifications=app.notifications(),
            ask_desktop_shortcut=app.ask_desktop_shortcut() if app.db else False,
            update_ready=app.update_ready,
            suggest_engine=app.suggest_engine() if app.db else False,
        )

    def setup_options(self) -> SetupOptions:
        return SetupOptions(
            locations=[SetupLocation(id=loc, path=str(credentials.location_dir(loc))) for loc in self._app.data_locations()],
            dashboard_url=credentials.DASHBOARD_URL,
            redirect_url=credentials.redirect_url(),
        )

    def complete_setup(self, location: Location, client_id: str) -> None:
        if not credentials.is_valid_client_id(client_id):
            raise AppError(Code.INVALID_CLIENT_ID)
        self._app.complete_setup(credentials.location_dir(location), client_id)

    def retry_connect(self) -> None:
        """Connect again after an error, or log in after a logout."""
        self._app.connect()

    def logout(self, delete_history: bool) -> None:
        """Forget the Spotify login (and the listening history, if asked)."""
        self._app.logout(delete_history)
        self._sort_undo.clear()

    def open_dashboard(self) -> None:
        webbrowser.open(credentials.DASHBOARD_URL)

    def events(self, since: int) -> list[ActivityEvent]:
        return activity.since(since)

    def set_language(self, language: Optional[str]) -> None:
        """None follows the system language."""
        self._app.set_language(language)

    def set_view_mode(self, mode: ViewMode) -> None:
        """Switch between the full window and the mini player (resizes the window)."""
        self._app.set_view_mode(mode)

    def set_on_top(self, enabled: bool) -> None:
        """Keep the mini player above other windows."""
        self._app.set_on_top(enabled)

    def set_desktop_shortcut(self, enabled: bool) -> None:
        """Add or remove the Desktop icon (also answers the first-start question)."""
        self._app.set_desktop_shortcut(enabled)

    def set_notifications(self, level: NotificationLevel) -> None:
        """Which activity pops up: all, problems (warnings/errors) or off."""
        self._app.set_notifications(level)

    def set_close_to_tray(self, enabled: bool) -> None:
        self._app.set_close_to_tray(enabled)

    def set_opacity(self, value: float) -> None:
        """Mini player opacity, 0.2 .. 1."""
        self._app.set_opacity(value)

    def grow_window(self, delta_height: int) -> None:
        """Make the window taller (or shorter, if negative) by this many pixels."""
        self._app.grow_window(delta_height)

    # ── now playing ─────────────────────────────────────────────────────────

    def now_playing(self) -> NowPlaying:
        sp = self._spotify()
        pb = sp.playback()
        if not pb:
            return NowPlaying(active=False, devices=[
                Device(id=d["id"], name=d.get("name") or "?", type=d.get("type") or "")
                for d in sp.devices() if d.get("id") and not d.get("is_restricted")
            ])
        result = NowPlaying(
            active=True,
            is_playing=bool(pb.get("is_playing")),
            progress_ms=pb.get("progress_ms") or 0,
            shuffle=bool(pb.get("shuffle_state")),
            repeat=pb.get("repeat_state") or "off",
            device=(pb.get("device") or {}).get("name"),
            volume=_volume(pb.get("device") or {}, sp.recent_volume()),
        )
        sp.note_volume(_volume(pb.get("device") or {}, None))
        track = Track.from_api(pb.get("item"))
        if track is None:
            return result
        recent = sp.recent_position(track.id, result.is_playing)
        if recent is not None:
            result.progress_ms = min(recent, track.duration_ms or recent)
        with self._lock:
            self._tracks[track.id] = track
        containing = {p.id for p in sp.db.playlists_containing(track.id)}
        result.track = track
        result.liked = self._is_liked(track.id)
        result.playlists = [
            NowPlayingPlaylist(id=p.id, name=p.name, image_url=p.image_url, contains=p.id in containing)
            for p in sp.db.list_playlists() if p.visible
        ]
        return result

    def set_liked(self, track_id: str, liked: bool) -> bool:
        return self._spotify().set_liked(liked, self._track(track_id))

    def seek(self, track_id: str, position_ms: int) -> None:
        """Jump to a position in the playing song."""
        try:
            self._spotify().seek(track_id, position_ms)
        except SpotifyException as e:
            raise AppError(Code.NO_PLAYBACK if e.http_status == 404 else Code.SPOTIFY_REFUSED, error=str(e.msg))

    def set_volume(self, percent: int) -> int:
        """Set the active device's volume (0-100). Returns the value set."""
        try:
            return self._spotify().set_volume(percent)
        except SpotifyException as e:
            raise AppError(Code.NO_PLAYBACK if e.http_status == 404 else Code.SPOTIFY_REFUSED, error=str(e.msg))

    def set_in_playlist(self, track_id: str, playlist_id: str, present: bool) -> bool:
        return self._spotify().set_in_playlist(playlist_id, present, self._track(track_id))

    def open_spotify(self) -> None:
        """Start the Spotify app, then start playing on it once it shows up."""
        sp = self._spotify()
        known = {d["id"] for d in sp.devices()}
        if not native.launch_spotify():
            raise AppError(Code.SPOTIFY_NOT_FOUND)
        activity.log(Code.SPOTIFY_STARTING)

        def wait_and_play() -> None:
            for _ in range(30):  # the app needs a few seconds to register
                time.sleep(1)
                try:
                    fresh = [d for d in sp.devices() if d.get("id") and d["id"] not in known]
                    if fresh:
                        sp.play_on(fresh[0]["id"])
                        return
                except Exception:
                    pass
            activity.log(Code.SPOTIFY_NO_DEVICE, "warning")

        threading.Thread(target=wait_and_play, name="spotify-launch", daemon=True).start()

    def play_on_device(self, device_id: str) -> None:
        self._spotify().play_on(device_id)

    def playback(self, command: PlaybackCommand) -> None:
        sp = self._spotify()
        {
            "play_pause": sp.play_pause,
            "next": sp.next_track,
            "previous": sp.previous_track,
            "shuffle": sp.shuffle_toggle,
            "repeat": sp.loop_toggle,
        }[command]()

    # ── shortcuts ───────────────────────────────────────────────────────────

    def shortcuts(self) -> ShortcutsData:
        current = self._hotkeys().shortcuts
        return ShortcutsData(
            actions=sc.ACTIONS,
            shortcuts=current,
            conflicts=sorted(sc.conflicts(current)),
            playlists=[PlaylistRef(id=p.id, name=p.name) for p in self._spotify().db.list_playlists()],
            config_path=str(self._hotkeys().config_path),
            warnings={s.hotkey: w for s in current if s.hotkey and (w := keys.warning(s.hotkey))},
        )

    def hotkey_warning(self, hotkey: str) -> Optional[str]:
        """"typing", "reserved" or None: see keys.warning."""
        return keys.warning(sc.normalize_hotkey(hotkey)) if hotkey else None

    def last_shortcut(self) -> Optional[LastShortcut]:
        last = getattr(self._app, "last_shortcut", None)
        return LastShortcut(action=last[0], hotkey=last[1], playlist_id=last[2], time=last[3]) if last else None

    def try_shortcut(self, shortcut: Shortcut) -> None:
        """Run a shortcut's action now, as if its keys were pressed."""
        self._hotkeys().run_now(Shortcut(action=shortcut.action, hotkey=shortcut.hotkey,
                                            playlist_id=shortcut.playlist_id or None))

    def save_shortcuts(self, items: list[Shortcut]) -> SaveShortcutsResult:
        shortcuts = [
            Shortcut(action=s.action, hotkey=sc.normalize_hotkey(s.hotkey) if s.hotkey else "",
                     playlist_id=s.playlist_id or None)
            for s in items
        ]
        errors = sc.validate(shortcuts)
        if errors:
            return SaveShortcutsResult(ok=False, errors=errors)
        self._hotkeys().replace(shortcuts)
        activity.log(Code.SHORTCUTS_SAVED, "success", count=len(shortcuts))
        return SaveShortcutsResult(ok=True, conflicts=sorted(sc.conflicts(shortcuts)))

    def record_hotkey(self) -> Optional[str]:
        return self._hotkeys().record() or None

    def cancel_record(self) -> None:
        if self._app.hotkeys:
            self._app.hotkeys.cancel_record()

    def set_paused(self, paused: bool) -> None:
        self._hotkeys().set_paused(paused)

    # ── playlists ───────────────────────────────────────────────────────────

    def playlists(self) -> list[PlaylistSummary]:
        db = self._spotify().db
        counts = db.track_counts()
        return [
            PlaylistSummary(id=p.id, name=p.name, image_url=p.image_url, visible=p.visible,
                            owner_id=p.owner_id, track_count=counts.get(p.id, 0))
            for p in db.list_playlists()
        ]

    # ── library with listening history ──────────────────────────────────────

    def library_info(self) -> LibraryInfo:
        sp = self._spotify()
        summary = sp.db.history_summary()
        return LibraryInfo(
            liked_count=sp.db.liked_count() if sp.tools.liked_loaded_at() else None,
            history=HistoryInfo(plays=summary.plays, tracks=summary.tracks, first=_iso(summary.first),
                                last=_iso(summary.last), recording_error=sp.history.last_error),
        )

    def library_tracks(self, source: str) -> list[LibraryTrack]:
        """Songs of a playlist, or of Liked Songs (source "liked"), with
        when each was added and last played."""
        sp = self._spotify()
        if source == LIKED:
            sp.tools.liked()  # read once if never synced
        entries = sp.db.library(None if source == LIKED else source)
        with self._lock:
            self._tracks.update((e.track.id, e.track) for e in entries)
        return [LibraryTrack(track=e.track, added_at=e.added_at, last_played=_iso(e.last_played), plays=e.plays)
                for e in entries]

    def tracks_play(self, track_ids: list[str]) -> int:
        """Play these songs (at most PLAY_LIMIT) on the active device."""
        ids = track_ids[:PLAY_LIMIT]
        try:
            self._spotify().api.play_tracks(ids)
        except SpotifyException as e:
            if e.http_status == 404:
                raise AppError(Code.NO_PLAYBACK)
            raise AppError(Code.SPOTIFY_REFUSED, error=str(e.msg))
        return len(ids)

    def source_play(self, source: str, shuffle: bool) -> None:
        """Play a whole playlist / Liked Songs ("liked") from the top, or shuffled."""
        sp = self._spotify()
        context = f"spotify:user:{sp.user_id}:collection" if source == LIKED else f"spotify:playlist:{source}"
        try:
            sp.api.play_in_context(context)
            sp.session.shuffle(shuffle)  # after starting: there is an active device now
        except SpotifyException as e:
            if e.http_status == 404:
                raise AppError(Code.NO_PLAYBACK)
            raise AppError(Code.SPOTIFY_REFUSED, error=str(e.msg))

    def track_play(self, source: str, track_id: str, queue: list[str]) -> None:
        """Play a song of a playlist / Liked Songs ("liked"), the rest of it
        following. With `queue` (the songs shown, from this one on), those
        are played instead (at most PLAY_LIMIT)."""
        sp = self._spotify()
        try:
            if queue:
                sp.api.play_tracks(queue[:PLAY_LIMIT])
            elif source == LIKED:
                sp.api.play_in_context(f"spotify:user:{sp.user_id}:collection", track_id)
            else:
                sp.api.play_in_context(f"spotify:playlist:{source}", track_id)
        except SpotifyException as e:
            if e.http_status == 404:
                raise AppError(Code.NO_PLAYBACK)
            raise AppError(Code.SPOTIFY_REFUSED, error=str(e.msg))

    def tracks_add(self, track_ids: list[str], target: str, new_playlist_name: Optional[str]) -> TracksAdded:
        """Add songs to a playlist or Liked Songs ("liked"); with a name,
        to a new playlist instead."""
        added, name = self._spotify().tools.add_tracks(track_ids, target, new_playlist_name)
        return TracksAdded(added=added, target=name)

    def tracks_remove(self, source: str, track_ids: list[str]) -> int:
        """Remove songs from a playlist, or unlike them (source "liked")."""
        removed = self._spotify().tools.remove_tracks(source, track_ids)
        return removed

    def history_import(self, kind: ImportKind) -> Optional[HistoryImport]:
        """Pick Spotify's data export (the zip, or its unpacked folder) and
        add its plays to the listening history. None: nothing picked."""
        import webview

        db = self._spotify().db
        window = self._app.window
        if window is None:
            return None
        if kind == "zip":
            picked = window.create_file_dialog(webview.FileDialog.OPEN,
                                               file_types=("Spotify data (*.zip;*.json)", "All files (*.*)"))
        else:
            picked = window.create_file_dialog(webview.FileDialog.FOLDER)
        if not picked:
            return None
        path = picked[0] if isinstance(picked, (list, tuple)) else picked
        result = history.import_export(db, Path(path))
        if not result.files:
            raise AppError(Code.HISTORY_NOT_FOUND)
        log(Code.HISTORY_IMPORTED, "success", added=result.added, plays=result.plays)
        return HistoryImport(files=result.files, plays=result.plays, added=result.added, short=result.short,
                             unmatched=result.unmatched, first=_iso(result.first), last=_iso(result.last))

    def history_clear(self) -> None:
        """Forget the whole listening history."""
        self._spotify().db.clear_history()

    # ── playlist create / edit / delete ─────────────────────────────────────

    def playlist_details(self, playlist_id: str) -> PlaylistDetails:
        raw = self._spotify().api.playlist_details(playlist_id)
        return PlaylistDetails(name=raw.get("name") or "", description=html.unescape(raw.get("description") or ""),
                               public=bool(raw.get("public")))

    def playlist_create(self, details: PlaylistDetails) -> str:
        """Create an own playlist; returns its id."""
        sp = self._spotify()
        name = _playlist_name(details)
        playlist_id = sp.api.create_playlist(name, details.description.strip(), details.public)["id"]
        sp.sync.sync_playlist(playlist_id)
        log(Code.PLAYLIST_CREATED, "success", playlist=name)
        return playlist_id

    def playlist_update(self, playlist_id: str, details: PlaylistDetails) -> None:
        sp = self._spotify()
        name = _playlist_name(details)
        sp.api.update_playlist(playlist_id, name, details.description.strip(), details.public)
        sp.sync.sync_playlist(playlist_id)
        log(Code.PLAYLIST_UPDATED, "success", playlist=name)

    def playlist_delete(self, playlist_id: str) -> None:
        sp = self._spotify()
        playlist = sp.db.get_playlist(playlist_id)
        sp.api.delete_playlist(playlist_id)
        sp.db.delete_playlist(playlist_id)
        log(Code.PLAYLIST_DELETED, "success", playlist=playlist.name if playlist else playlist_id)

    # ── sorting on Spotify ──────────────────────────────────────────────────

    def _sort(self, playlist_id: str, choose) -> tuple[list[Optional[str]], int, int]:
        sp = self._spotify()
        stats = {e.track.id: e for e in sp.db.library(playlist_id)}
        songs = 0

        def fetch():
            nonlocal songs
            snapshot, raw = sp.api.playlist_order(playlist_id)
            items = [playlist_sort.item_from_api(entry) for entry in raw]
            for item in items:
                entry = stats.get(item.track_id or "")
                if entry:
                    item.last_played, item.plays = entry.last_played, entry.plays
            songs = len(items)
            return snapshot, items

        def reorder(move: playlist_sort.Move, snapshot: str) -> str:
            return sp.api.reorder_playlist(playlist_id, move.start, move.length, move.before, snapshot)

        def progress(done: int, total: int) -> None:
            self._sort_progress = SortProgress(playlist_id=playlist_id, done=done, total=total)

        self._sort_progress = SortProgress(playlist_id=playlist_id, done=0, total=0)
        try:
            before, moves = playlist_sort.run(fetch, reorder, choose, progress)
        except SpotifyException as e:
            raise AppError(Code.SPOTIFY_REFUSED, error=str(e.msg))
        finally:
            self._sort_progress = None
            sp.sync.sync_playlist(playlist_id)  # the cache takes the new order (also after a failure midway)
        return before, moves, songs

    def playlist_sort(self, playlist_id: str, criteria: list[SortCriterion]) -> SortResult:
        """Reorder the playlist on Spotify by `criteria` (most important first).
        Songs are moved, not re-added: their added dates stay. Undo: playlist_sort_undo."""
        if not criteria:
            raise AppError(Code.SORT_NO_CRITERIA)
        keys = [(c.key, c.descending) for c in criteria]
        before, moves, songs = self._sort(playlist_id, lambda items: playlist_sort.sorted_order(items, keys))
        if moves:
            self._sort_undo[playlist_id] = before
        log(Code.PLAYLIST_SORTED, "success", playlist=self._playlist_name(playlist_id), moves=moves)
        return SortResult(moves=moves, songs=songs)

    def playlist_sort_undo(self, playlist_id: str) -> SortResult:
        """Put the playlist back in its order before the last sort (this session)."""
        before = self._sort_undo.pop(playlist_id, None)
        if before is None:
            raise AppError(Code.SORT_NOTHING_TO_UNDO)
        _, moves, songs = self._sort(playlist_id, lambda items: playlist_sort.order_matching(items, before))
        log(Code.PLAYLIST_SORT_UNDONE, "success", playlist=self._playlist_name(playlist_id))
        return SortResult(moves=moves, songs=songs)

    def playlist_sort_undoable(self, playlist_id: str) -> bool:
        return playlist_id in self._sort_undo

    def sort_progress(self) -> Optional[SortProgress]:
        """The sort running now, if any (for a progress bar)."""
        return self._sort_progress

    def _playlist_name(self, playlist_id: str) -> str:
        playlist = self._spotify().db.get_playlist(playlist_id)
        return playlist.name if playlist else playlist_id

    def set_playlist_visible(self, playlist_id: str, visible: bool) -> None:
        self._spotify().db.set_playlist_visible(playlist_id, visible)

    def sync_now(self) -> bool:
        return self._spotify().sync_library()

    def playlist_bulk(self, playlist_id: str, target: str, add: bool) -> int:
        """Add every song of a playlist to `target` ("liked" for Liked Songs,
        or a playlist id), or remove them all from it; removing from the
        playlist itself empties it. Returns how many songs changed."""
        changed = self._spotify().tools.bulk(playlist_id, target, add)
        return changed

    # ── Liked Songs -> playlists by date ────────────────────────────────────

    def liked_options(self) -> LikedOptions:
        """Last used options (or the defaults: "{year} - {season}")."""
        saved = self._app.db.get_setting(LIKED_OPTIONS) if self._app.db else None
        if saved:
            try:
                return LikedOptions.model_validate_json(saved)
            except ValidationError:
                pass
        return LikedOptions(template=liked_playlists.DEFAULT_TEMPLATE, period="season", hemisphere="north",
                            public=False)

    def liked_preview(self, options: LikedOptions, reload: bool) -> LikedPreview:
        """Which playlists the options would make (reading Liked Songs from
        Spotify the first time, or when reload is set)."""
        tools = self._spotify().tools
        plans = tools.plan(_split_options(options), reload=reload)
        if self._app.db:
            self._app.db.set_setting(LIKED_OPTIONS, options.model_dump_json())
        return LikedPreview(
            total=len(tools.liked()),
            loaded_at=tools.liked_loaded_at() or "",
            groups=[LikedGroupPreview(name=p.group.name, count=len(p.group.track_ids),
                                      first_added=p.group.first_added, last_added=p.group.last_added,
                                      playlist_id=p.existing.id if p.existing else None, new_count=p.new_count)
                    for p in plans],
        )

    def liked_create(self, options: LikedOptions, names: list[str]) -> LikedResult:
        """Create the chosen playlists (or add the missing songs to existing ones)."""
        created, updated, added = self._spotify().tools.create(_split_options(options), names=names,
                                                               public=options.public)
        return LikedResult(created=created, updated=updated, added=added)

    # ── settings ────────────────────────────────────────────────────────────

    def settings(self) -> Settings:
        app = self._app
        client_id = credentials.read_client_id(app.db) if app.db else None
        return Settings(
            data_dir=str(app.data_dir) if app.data_dir else None,
            client_id=f"{client_id[:4]}…{client_id[-4:]}" if client_id else None,
            redirect_url=credentials.redirect_url(app.db),
            dashboard_url=credentials.DASHBOARD_URL,
            language=app.language(),
            config_path=str(app.config_path()) if app.config_path() else None,
            close_to_tray=app.close_to_tray(),
            version=__version__,
            auto_update=app.auto_update(),
            can_self_update=updater.can_install(),
            desktop_shortcut=app.desktop_shortcut(),
            autostart=app.autostart(),
            data_location=app.data_location(),
            data_locations=[SetupLocation(id=loc, path=str(credentials.location_dir(loc))) for loc in app.data_locations()],
            can_uninstall=app.can_uninstall(),
            block_keys=app.block_keys() if HotkeyManager.can_block_keys() else None,
            engine=app.engine(),
        )

    def set_block_keys(self, enabled: bool) -> None:
        """Windows: a hotkey's keys don't also reach the app in front."""
        self._app.set_block_keys(enabled)

    def uninstall(self, remove_data: bool) -> None:
        """Remove shortcuts and the app (and the data, if asked), then quit."""
        threading.Thread(target=self._app.uninstall, args=(remove_data,), daemon=True).start()

    def change_client_id(self, client_id: str) -> None:
        """Save a new Client ID and forget the login made with the old one.
        Takes effect on the next start."""
        db = self._app.db
        if db is None:
            raise AppError(Code.SETUP_REQUIRED)
        if not credentials.is_valid_client_id(client_id):
            raise AppError(Code.INVALID_CLIENT_ID)
        credentials.save_client_id(db, client_id)
        credentials.forget_login(db)
        activity.log(Code.CLIENT_ID_CHANGED, "warning")

    def check_updates(self) -> UpdateCheck:
        """Look for a newer release now (and download it, in a release build)."""
        try:
            release = self._app.check_updates(download=True)
        except (OSError, ValueError) as e:
            raise AppError(Code.UPDATE_FAILED, error=str(e))
        return UpdateCheck(latest=release.version if release else None, ready=self._app.update_ready,
                           page_url=release.page_url if release else updater.RELEASES_PAGE)

    def set_auto_update(self, enabled: bool) -> None:
        self._app.set_auto_update(enabled)

    def install_update(self) -> None:
        """Restart into the downloaded update."""
        try:
            self._app.install_update()
        except OSError as e:
            raise AppError(Code.UPDATE_FAILED, error=str(e))

    def switch_engine(self, engine: Engine) -> None:
        """Linux: download the other build, replace this app with it and restart."""
        try:
            self._app.switch_engine(engine)
        except (OSError, ValueError) as e:
            raise AppError(Code.UPDATE_FAILED, error=str(e))

    def dismiss_engine_suggestion(self) -> None:
        self._app.dismiss_engine_suggestion()

    def open_releases(self) -> None:
        webbrowser.open(updater.RELEASES_PAGE)

    def set_autostart(self, enabled: bool) -> None:
        """Start with Windows (or the Linux desktop session), in the tray."""
        self._app.set_autostart(enabled)

    def move_data(self, location: Location) -> None:
        """Move the data (database, config.yaml) to the per-user folder or
        next to the app, and reconnect from there."""
        self._app.move_data(location)

    def open_data_dir(self) -> None:
        _open_path(self._app.data_dir)

    def open_config_file(self) -> None:
        """Open config.yaml in the default editor (changes apply on save)."""
        _open_path(self._app.config_path())

    def window_drag(self) -> None:
        """Start moving the window (mouse-down on the custom title bar)."""
        self._app.drag_window()

    def window_resize(self, edge: ResizeEdge) -> None:
        """Start resizing from a window edge (mouse-down on a resize handle)."""
        self._app.resize_from(edge)

    def window_minimize(self) -> None:
        self._app.minimize_window()

    def window_toggle_maximize(self) -> bool:
        return self._app.toggle_maximize()

    def window_close(self) -> None:
        """Like the system close button: to the tray, or quit (per settings)."""
        threading.Thread(target=self._app.close_window, daemon=True).start()

    def hide_window(self) -> None:
        self._app.hide_window()

    def quit(self) -> None:
        threading.Thread(target=self._app.quit, daemon=True).start()


def _open_path(path) -> None:
    if not path:
        return
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


# ── bridge ──────────────────────────────────────────────────────────────────

def api_methods() -> dict[str, Callable]:
    """The public methods of Api, in definition order."""
    return {name: fn for name, fn in vars(Api).items() if callable(fn) and not name.startswith("_")}


_response = TypeAdapter(Message)


class Bridge:
    """The one object handed to pywebview. The frontend calls
    `call(method, args)` and always gets `{ok: true, value}` or
    `{ok: false, error: Message}`, so errors stay translatable."""

    # Safe to send twice: retried once when Spotify drops an idle connection.
    RETRY_ON_DROP = frozenset({"now_playing", "set_volume", "seek", "state", "events", "library_tracks",
                               "playlists", "library_info", "liked_preview", "playlist_details"})

    def __init__(self, api: Api) -> None:
        self._api = api
        self._offline = False  # the last call failed for lack of a connection
        self._methods: dict[str, tuple[Callable, TypeAdapter]] = {}
        for name, fn in api_methods().items():
            self._methods[name] = (
                validate_call(getattr(api, name)),
                TypeAdapter(get_type_hints(fn).get("return", Any)),
            )

    def call(self, method: str, args: list) -> dict:
        entry = self._methods.get(method)
        if entry is None:
            return {"ok": False, "error": _dump(message(Code.UNEXPECTED_ERROR, error=f"no method {method}"))}
        fn, result = entry
        try:
            try:
                value = fn(*(args or []))
            except requests.exceptions.ConnectionError:
                if method not in self.RETRY_ON_DROP:
                    raise
                value = fn(*(args or []))  # a stale pooled connection: one more try
            if self._offline:
                self._offline = False
                activity.log(Code.BACK_ONLINE, "info")
            return {"ok": True, "value": result.dump_python(value, mode="json")}
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            # Network down or Spotify unreachable: one warning, not one per poll.
            if not self._offline:
                self._offline = True
                activity.log(Code.OFFLINE, "warning")
            return {"ok": False, "error": _dump(message(Code.OFFLINE))}
        except AppError as e:
            return {"ok": False, "error": _dump(e.message)}
        except ValidationError as e:
            return {"ok": False, "error": _dump(message(Code.UNEXPECTED_ERROR, error=f"{method}: {e}"))}
        except Exception as e:
            # The same message goes to the activity log and back to the caller:
            # the UI shows one toast for both (same text, same toast id).
            error = f"{method}: {e or type(e).__name__}"
            activity.log(Code.UNEXPECTED_ERROR, "error", error=error)
            return {"ok": False, "error": _dump(message(Code.UNEXPECTED_ERROR, error=error))}


def _dump(msg: Message) -> dict:
    return _response.dump_python(msg, mode="json")

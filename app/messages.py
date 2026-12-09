"""User-facing messages as codes + parameters, never as finished sentences.

The GUI translates each code (app/gui/frontend/src/lib/i18n, key "msg_<code>");
the English templates below are only for the terminal (--cli) and log output.
Adding a code: add it to Code and ENGLISH, then run `python run.py --codegen`
(codegen fails if a code has no English text).
"""
from __future__ import annotations

from enum import Enum
from typing import Union

from pydantic import BaseModel, Field

# Parameter values stay atomic: lists (e.g. artists) are joined by whoever displays them.
Param = Union[str, int, list[str]]


class Code(str, Enum):
    # connection / library
    LOGGED_IN = "logged_in"
    CONNECT_FAILED = "connect_failed"
    SYNC_STARTED = "sync_started"
    SYNC_DONE = "sync_done"
    SYNC_FAILED = "sync_failed"
    DATABASE_RECREATED = "database_recreated"
    # playback
    NO_PLAYBACK = "no_playback"
    NOTHING_PLAYING = "nothing_playing"
    REPEAT_OFF = "repeat_off"
    REPEAT_CONTEXT = "repeat_context"
    REPEAT_TRACK = "repeat_track"
    SHUFFLE_ON = "shuffle_on"
    SHUFFLE_OFF = "shuffle_off"
    # liked songs / playlists
    LIKED = "liked"
    UNLIKED = "unliked"
    ALREADY_LIKED = "already_liked"
    ALREADY_UNLIKED = "already_unliked"
    ADDED_TO_PLAYLIST = "added_to_playlist"
    REMOVED_FROM_PLAYLIST = "removed_from_playlist"
    ALREADY_IN_PLAYLIST = "already_in_playlist"
    NOT_IN_PLAYLIST = "not_in_playlist"
    UNKNOWN_PLAYLIST = "unknown_playlist"
    SPOTIFY_REFUSED = "spotify_refused"
    SPOTIFY_NOT_FOUND = "spotify_not_found"
    SPOTIFY_STARTING = "spotify_starting"
    SPOTIFY_NO_DEVICE = "spotify_no_device"
    # hotkeys / shortcuts
    SHORTCUTS_LOADED = "shortcuts_loaded"
    SHORTCUTS_SAVED = "shortcuts_saved"
    HOTKEYS_PAUSED = "hotkeys_paused"
    HOTKEYS_RESUMED = "hotkeys_resumed"
    HOTKEYS_ARE_PAUSED = "hotkeys_are_paused"
    ACTION_FAILED = "action_failed"
    # shortcut validation
    UNKNOWN_ACTION = "unknown_action"
    MISSING_HOTKEY = "missing_hotkey"
    MISSING_PLAYLIST = "missing_playlist"
    DUPLICATE_HOTKEY = "duplicate_hotkey"
    SINGLE_HOTKEY_ONLY = "single_hotkey_only"
    CONFIG_INVALID = "config_invalid"
    CONFIG_ENTRY_INVALID = "config_entry_invalid"
    # setup / settings
    INVALID_CLIENT_ID = "invalid_client_id"
    CLIENT_ID_CHANGED = "client_id_changed"
    LOGGED_OUT = "logged_out"
    SETUP_REQUIRED = "setup_required"
    DATA_FOLDER = "data_folder"
    DATA_MOVED = "data_moved"
    TEMPLATE_EMPTY = "template_empty"
    TEMPLATE_INVALID = "template_invalid"
    TEMPLATE_UNKNOWN_TOKEN = "template_unknown_token"
    LIKED_PLAYLISTS_DONE = "liked_playlists_done"
    BULK_ADDED = "bulk_added"
    BULK_REMOVED = "bulk_removed"
    LIBRARY_BUSY = "library_busy"
    UPDATE_READY = "update_ready"
    PLAYBACK_PAUSED = "playback_paused"
    PLAYBACK_RESUMED = "playback_resumed"
    PLAYLIST_CREATED = "playlist_created"
    PLAYLIST_UPDATED = "playlist_updated"
    PLAYLIST_DELETED = "playlist_deleted"
    PLAYLIST_NAME_EMPTY = "playlist_name_empty"
    SKIPPED_NEXT = "skipped_next"
    SKIPPED_PREVIOUS = "skipped_previous"
    VOLUME = "volume"
    MUTED = "muted"
    VOLUME_UNSUPPORTED = "volume_unsupported"
    HISTORY_IMPORTED = "history_imported"
    HISTORY_NOT_FOUND = "history_not_found"
    UPDATE_FAILED = "update_failed"
    DATA_FOLDER_IN_USE = "data_folder_in_use"
    DATA_MOVE_BUSY = "data_move_busy"
    # app
    NOT_CONNECTED = "not_connected"
    HOTKEYS_NOT_RUNNING = "hotkeys_not_running"
    UNKNOWN_TRACK = "unknown_track"
    UNEXPECTED_ERROR = "unexpected_error"
    OFFLINE = "offline"
    BACK_ONLINE = "back_online"
    TRAY_UNAVAILABLE = "tray_unavailable"
    MAC_ACCESSIBILITY = "mac_accessibility"
    PLAYLIST_SORTED = "playlist_sorted"
    PLAYLIST_SORT_UNDONE = "playlist_sort_undone"
    SORT_NO_CRITERIA = "sort_no_criteria"
    SORT_NOTHING_TO_UNDO = "sort_nothing_to_undo"
    STILL_RUNNING = "still_running"
    NO_WINDOW_IN_CLI = "no_window_in_cli"
    BYE = "bye"
    QUIT_KEYS = "quit_keys"
    ALREADY_RUNNING = "already_running"


ENGLISH: dict[Code, str] = {
    Code.LOGGED_IN: "Logged in as {user}",
    Code.CONNECT_FAILED: "Could not connect to Spotify: {error}",
    Code.SYNC_STARTED: "Syncing library in background...",
    Code.SYNC_DONE: "Library synced: {updated} updated, {unchanged} unchanged, {removed} removed",
    Code.SYNC_FAILED: "Library sync failed: {error}",
    Code.DATABASE_RECREATED: "Data file was unreadable ({error}): started a new one, the old one is kept as {backup}",
    Code.NO_PLAYBACK: "No active playback: start Spotify on a device first",
    Code.NOTHING_PLAYING: "No song is playing",
    Code.REPEAT_OFF: "Repeat off",
    Code.REPEAT_CONTEXT: "Repeat on",
    Code.REPEAT_TRACK: "Repeat this song",
    Code.SHUFFLE_ON: "Shuffle on",
    Code.SHUFFLE_OFF: "Shuffle off",
    Code.LIKED: "{track} [{artists}] added to Liked Songs",
    Code.UNLIKED: "{track} [{artists}] removed from Liked Songs",
    Code.ALREADY_LIKED: "{track} [{artists}] is already liked",
    Code.ALREADY_UNLIKED: "{track} [{artists}] is not liked",
    Code.ADDED_TO_PLAYLIST: "{track} [{artists}] added to {playlist}",
    Code.REMOVED_FROM_PLAYLIST: "{track} [{artists}] removed from {playlist}",
    Code.ALREADY_IN_PLAYLIST: "{track} [{artists}] is already in {playlist}",
    Code.NOT_IN_PLAYLIST: "{track} [{artists}] is not in {playlist}",
    Code.UNKNOWN_PLAYLIST: "Unknown playlist id {playlist_id}",
    Code.SPOTIFY_REFUSED: "Spotify refused: {error}",
    Code.SPOTIFY_NOT_FOUND: "Spotify app not found: install it or open it yourself",
    Code.SPOTIFY_STARTING: "Opening Spotify...",
    Code.SPOTIFY_NO_DEVICE: "Spotify opened, but it did not show up yet: press play in Spotify",
    Code.SHORTCUTS_LOADED: "Shortcuts loaded ({count})",
    Code.SHORTCUTS_SAVED: "Shortcuts saved ({count})",
    Code.HOTKEYS_PAUSED: "Hotkeys paused",
    Code.HOTKEYS_RESUMED: "Hotkeys resumed",
    Code.HOTKEYS_ARE_PAUSED: "Hotkeys are paused",
    Code.ACTION_FAILED: "{action} failed: {error}",
    Code.UNKNOWN_ACTION: "Unknown action {action}",
    Code.MISSING_HOTKEY: "{action}: no hotkey",
    Code.MISSING_PLAYLIST: "{action} [{hotkey}]: choose a playlist",
    Code.DUPLICATE_HOTKEY: "{action}: hotkey {hotkey} used twice",
    Code.SINGLE_HOTKEY_ONLY: "{action}: only one hotkey allowed",
    Code.CONFIG_INVALID: "config.yaml could not be read (line {line}): {error}",
    Code.CONFIG_ENTRY_INVALID: "config.yaml: shortcut #{number} needs an action and a hotkey",
    Code.INVALID_CLIENT_ID: "A Client ID is 32 characters: digits 0-9 and letters a-f",
    Code.CLIENT_ID_CHANGED: "Client ID changed: restart SpotiShortcut to log in again",
    Code.LOGGED_OUT: "Logged out of Spotify",
    Code.SETUP_REQUIRED: "Finish setup first",
    Code.DATA_FOLDER: "Data folder: {path}",
    Code.DATA_MOVED: "Data moved to {path}",
    Code.TEMPLATE_EMPTY: "The playlist name can't be empty",
    Code.TEMPLATE_INVALID: "The playlist name has an unmatched brace",
    Code.TEMPLATE_UNKNOWN_TOKEN: "“{token}” isn't available here. Use: {allowed}",
    Code.LIKED_PLAYLISTS_DONE: "Liked Songs sorted: {created} playlists created, {updated} updated, {added} songs added",
    Code.BULK_ADDED: "Added {count} songs to {target}",
    Code.BULK_REMOVED: "Removed {count} songs from {target}",
    Code.HISTORY_IMPORTED: "Listening history: {added} new plays imported ({plays} found)",
    Code.HISTORY_NOT_FOUND: "No listening history found there. Pick the zip Spotify sent you, or its unpacked folder. Request \"Extended streaming history\" (or \"Account data\") on spotify.com/account/privacy: \"Technical log information\" has no plays.",
    Code.PLAYBACK_PAUSED: "Paused",
    Code.PLAYBACK_RESUMED: "Playing",
    Code.PLAYLIST_CREATED: "Playlist {playlist} created",
    Code.PLAYLIST_UPDATED: "Playlist {playlist} saved",
    Code.PLAYLIST_DELETED: "Playlist {playlist} deleted",
    Code.PLAYLIST_NAME_EMPTY: "Give the playlist a name",
    Code.SKIPPED_NEXT: "Next song",
    Code.SKIPPED_PREVIOUS: "Previous song",
    Code.VOLUME: "Volume {volume}%",
    Code.MUTED: "Muted",
    Code.VOLUME_UNSUPPORTED: "{device} doesn't let apps change its volume",
    Code.UPDATE_READY: "SpotiShortcut {version} is ready: restart to update",
    Code.UPDATE_FAILED: "Update failed: {error}",
    Code.LIBRARY_BUSY: "Another library change is still running: wait for it to finish",
    Code.DATA_FOLDER_IN_USE: "{path} already holds SpotiShortcut data: open or remove it first",
    Code.DATA_MOVE_BUSY: "Wait for the library sync to finish, then try again",
    Code.NOT_CONNECTED: "Not connected to Spotify yet",
    Code.HOTKEYS_NOT_RUNNING: "Hotkeys are not running yet",
    Code.UNKNOWN_TRACK: "Unknown song",
    Code.UNEXPECTED_ERROR: "Something went wrong: {error}",
    Code.OFFLINE: "Can't reach Spotify. Check your internet connection",
    Code.BACK_ONLINE: "Connected to Spotify again",
    Code.STILL_RUNNING: "SpotiShortcut is still running in the tray, so your hotkeys keep working. Right-click the tray icon to quit.",
    Code.TRAY_UNAVAILABLE: "Tray icon unavailable ({error}); closing the window will quit",
    Code.PLAYLIST_SORTED: "Sorted \"{playlist}\" on Spotify ({moves} moves)",
    Code.PLAYLIST_SORT_UNDONE: "Put \"{playlist}\" back in its previous order",
    Code.SORT_NO_CRITERIA: "Pick at least one thing to sort by",
    Code.SORT_NOTHING_TO_UNDO: "Nothing to undo for this playlist",
    Code.MAC_ACCESSIBILITY: "Hotkeys need permission: allow SpotiShortcut in System Settings > Privacy & Security > Accessibility, then restart it",
    Code.NO_WINDOW_IN_CLI: "No window in --cli mode",
    Code.BYE: "Bye!",
    Code.QUIT_KEYS: "Press Ctrl+\\ (or Ctrl+C) here to quit.",
    Code.ALREADY_RUNNING: "SpotiShortcut is already running. Look for its window or its tray icon (right-click it to quit).",
}


class Message(BaseModel):
    code: Code
    params: dict[str, Param] = Field(default_factory=dict)

    def english(self) -> str:
        flat = {k: ", ".join(v) if isinstance(v, list) else v for k, v in self.params.items()}
        try:
            return ENGLISH[self.code].format(**flat)
        except (KeyError, IndexError):
            return f"{self.code.value} {flat}"


def message(code: Code, **params: Param) -> Message:
    return Message(code=code, params=params)


class AppError(Exception):
    """An error the user should see, as a translatable message."""

    def __init__(self, code: Code, **params: Param) -> None:
        self.message = message(code, **params)
        super().__init__(self.message.english())

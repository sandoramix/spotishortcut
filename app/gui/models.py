"""Shapes the web UI receives and sends.

This file plus the type hints of app.gui.api.Api are the single source of
the frontend's TypeScript types: `python run.py --codegen` (also run by
`npm run dev/build`) writes app/gui/frontend/src/lib/api.gen.ts from them.
Field names cross the bridge unchanged (snake_case).
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel

from app.db import Shortcut, Track
from app.liked_playlists import Hemisphere, Period as LikedPeriod, Split as LikedSplit
from app.messages import Message
from app.shortcuts import ActionInfo

Status = Literal["setup", "connecting", "ready", "error", "logged_out"]
RepeatState = Literal["off", "context", "track"]
PlaybackCommand = Literal["play_pause", "next", "previous", "shuffle", "repeat"]
Location = Literal["user", "app"]
ViewMode = Literal["full", "compact"]
NotificationLevel = Literal["all", "problems", "off"]
Engine = Literal["webkit", "chromium"]
ResizeEdge = Literal["left", "right", "top", "bottom", "top_left", "top_right", "bottom_left", "bottom_right"]


class AppState(BaseModel):
    status: Status
    error: Optional[str]
    data_dir: Optional[str]
    user: Optional[str]
    paused: bool
    syncing: bool
    tray: bool
    language: Optional[str]
    view_mode: ViewMode
    on_top: bool
    opacity: float  # mini player only
    custom_titlebar: bool  # the UI draws the title bar (system one hidden)
    update_ready: Optional[str]  # a downloaded update (version) waits for a restart
    backdrop: bool  # the window is see-through: opacity fades only the UI background
    notifications: NotificationLevel  # which activity entries pop up as toasts
    ask_desktop_shortcut: bool  # first start: offer a Desktop icon
    suggest_engine: bool  # Linux with NVIDIA: offer the Chromium build


class SetupLocation(BaseModel):
    id: Location
    path: str


class SetupOptions(BaseModel):
    locations: list[SetupLocation]
    dashboard_url: str
    redirect_url: str


class NowPlayingPlaylist(BaseModel):
    id: str
    name: str
    image_url: Optional[str]
    contains: bool


class Device(BaseModel):
    id: str
    name: str
    type: str  # Computer, Smartphone, Speaker, ...


class NowPlaying(BaseModel):
    active: bool
    is_playing: bool = False
    progress_ms: int = 0
    shuffle: bool = False
    repeat: RepeatState = "off"
    device: Optional[str] = None
    volume: Optional[int] = None  # percent; None: the device doesn't allow changing it
    track: Optional[Track] = None
    liked: bool = False
    playlists: list[NowPlayingPlaylist] = []
    devices: list[Device] = []  # when nothing is active: where playback could start


class PlaylistRef(BaseModel):
    id: str
    name: str


class ShortcutsData(BaseModel):
    actions: list[ActionInfo]
    shortcuts: list[Shortcut]
    conflicts: list[str]
    playlists: list[PlaylistRef]
    config_path: str
    warnings: dict[str, Literal["typing", "reserved"]] = {}  # hotkey -> why it may be a poor choice


class LastShortcut(BaseModel):
    """The shortcut that ran most recently (to see a hotkey work)."""
    action: str
    hotkey: str
    playlist_id: Optional[str]
    time: float  # unix seconds


class SaveShortcutsResult(BaseModel):
    ok: bool
    errors: list[Message] = []
    conflicts: list[str] = []


class PlaylistSummary(BaseModel):
    id: str
    name: str
    image_url: Optional[str]
    visible: bool
    owner_id: str
    track_count: int


class Settings(BaseModel):
    data_dir: Optional[str]
    client_id: Optional[str]  # masked
    redirect_url: str
    dashboard_url: str
    language: Optional[str]
    config_path: Optional[str]
    close_to_tray: bool
    version: str  # "dev" when running from source
    auto_update: bool  # check (and download) updates in the background
    can_self_update: bool  # a release build in a writable folder
    desktop_shortcut: Optional[bool]  # Desktop icon present; None: not offered here
    autostart: Optional[bool]  # starts at login, minimized; None: not supported here
    data_location: Optional[Location]  # which standard folder holds the data (None: another one)
    data_locations: list[SetupLocation]  # the standard folders, for "move to"
    can_uninstall: bool  # an installed release build
    block_keys: Optional[bool]  # hotkey keys kept from the app in front; None: not supported here
    engine: Optional[Engine]  # Linux release: which build runs; None: no choice here


# ── Liked Songs -> playlists by date ────────────────────────────────────────

class LikedOptions(BaseModel):
    template: str  # playlist name; placeholders depend on the split (see liked_playlists)
    period: LikedPeriod  # date: any; release: year or decade
    hemisphere: Hemisphere
    public: bool
    split: LikedSplit = "date"
    min_songs: int = 1  # groups with fewer songs are left out
    liked_from: Optional[str] = None  # "YYYY-MM-DD": only songs liked from / until then
    liked_to: Optional[str] = None
    part_size: int = 100  # split "count": songs per playlist


class LikedGroupPreview(BaseModel):
    name: str
    count: int  # liked songs in this period
    first_added: str  # ISO timestamps of the oldest / newest like
    last_added: str
    playlist_id: Optional[str]  # an own playlist with this name exists: it gets filled up
    new_count: int  # songs it would gain


class LikedPreview(BaseModel):
    total: int  # liked songs
    loaded_at: str  # when Liked Songs were read from Spotify (ISO)
    groups: list[LikedGroupPreview]


class LikedResult(BaseModel):
    created: int
    updated: int
    added: int


class UpdateCheck(BaseModel):
    latest: Optional[str]  # newer version on GitHub, None: up to date
    ready: Optional[str]  # downloaded and verified, installs on restart
    page_url: str  # release page (to download by hand)


# ── library with listening history ──────────────────────────────────────────

ImportKind = Literal["zip", "folder"]


class LibraryTrack(BaseModel):
    track: Track
    added_at: Optional[str]     # ISO; None: unknown
    last_played: Optional[str]  # ISO; None: not in the listening history
    plays: int


class HistoryInfo(BaseModel):
    plays: int
    tracks: int
    first: Optional[str]  # ISO of the oldest / newest play
    last: Optional[str]
    recording_error: Optional[str]  # why "recently played" can't be read, if so


class LibraryInfo(BaseModel):
    liked_count: Optional[int]  # None: Liked Songs not read yet
    history: HistoryInfo


class HistoryImport(BaseModel):
    files: int
    plays: int   # plays of 30 s or more found
    added: int   # new to the history
    short: int   # shorter plays, skipped
    unmatched: int  # named songs (basic export) not in the library
    first: Optional[str]
    last: Optional[str]


class TracksAdded(BaseModel):
    added: int
    target: str  # playlist name


SortKey = Literal["title", "artist", "album", "release", "added", "last_played", "plays", "length", "shuffle"]


class SortCriterion(BaseModel):
    key: SortKey
    descending: bool


class SortProgress(BaseModel):
    playlist_id: str
    done: int   # moves made
    total: int  # moves needed (0 while reading the playlist)


class SortResult(BaseModel):
    moves: int  # 0: it was already in that order
    songs: int


class PlaylistDetails(BaseModel):
    name: str
    description: str
    public: bool

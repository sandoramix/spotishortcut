"""Shortcut actions, hotkey normalization, validation and config.yaml I/O.

Shortcuts live in config.yaml in the data folder, created from
config.example.yaml when missing. The GUI rewrites it on save; people may
also edit it by hand (HotkeyManager picks changes up). Action labels are
translated by the GUI from the action id.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, get_args

import yaml

from app.db import Shortcut
from app.messages import Code, Message, message
from app.paths import CONFIG_EXAMPLE
from app import keys
from app.utils import (ADD_TO_LIKED, ADD_TO_PLAYLIST, CLOSE, PAUSE, REM_FR_LIKED, REM_FR_PLAYLIST, SEEK_BACKWARD,
                       SEEK_FORWARD, SHOW_WINDOW, TGL_LOOP, TGL_SHUFFLE, NEXT_TRACK, PLAY_PAUSE, PREVIOUS_TRACK,
                       TOGGLE_LIKED, TOGGLE_PLAYLIST, VOLUME_DOWN, VOLUME_MUTE, VOLUME_UP)

__all__ = ["ACTIONS", "ACTIONS_BY_ID", "ActionId", "ActionInfo", "Shortcut", "conflicts", "load", "normalize_hotkey",
           "save", "validate"]


ActionId = Literal["addToPlaylist", "removeFromPlaylist", "togglePlaylist", "addToLiked", "removeFromLiked",
                   "toggleLiked", "toggleShuffle", "toggleLoop", "playPause", "nextTrack", "previousTrack",
                   "seekForward", "seekBackward", "volumeUp", "volumeDown", "volumeMute", "pause", "showWindow",
                   "close"]


@dataclass(frozen=True)
class ActionInfo:
    id: ActionId
    needs_playlist: bool = False


ACTIONS: list[ActionInfo] = [
    ActionInfo(TOGGLE_LIKED),
    ActionInfo(ADD_TO_LIKED),
    ActionInfo(REM_FR_LIKED),
    ActionInfo(TOGGLE_PLAYLIST, True),
    ActionInfo(ADD_TO_PLAYLIST, True),
    ActionInfo(REM_FR_PLAYLIST, True),
    ActionInfo(PLAY_PAUSE),
    ActionInfo(NEXT_TRACK),
    ActionInfo(PREVIOUS_TRACK),
    ActionInfo(SEEK_FORWARD),
    ActionInfo(SEEK_BACKWARD),
    ActionInfo(TGL_SHUFFLE),
    ActionInfo(TGL_LOOP),
    ActionInfo(VOLUME_UP),
    ActionInfo(VOLUME_DOWN),
    ActionInfo(VOLUME_MUTE),
    ActionInfo(PAUSE),
    ActionInfo(SHOW_WINDOW),
    ActionInfo(CLOSE),
]
ACTIONS_BY_ID = {a.id: a for a in ACTIONS}
assert set(ACTIONS_BY_ID) == set(get_args(ActionId)), "ActionId and ACTIONS out of step"


def normalize_hotkey(value: Any) -> str:
    """Canonical form used both when matching and when storing (any
    version's spelling: ctrl_l, alt_r, ... become ctrl, alt)."""
    return keys.normalize(str(value))


def validate(shortcuts: list[Shortcut]) -> list[Message]:
    """Problems that make the list unsavable. Empty when it's fine."""
    errors: list[Message] = []
    seen_simple: set[str] = set()
    seen_targeted: set[tuple[str, str]] = set()
    for s in shortcuts:
        action = ACTIONS_BY_ID.get(s.action)
        if action is None:
            errors.append(message(Code.UNKNOWN_ACTION, action=s.action))
        elif not s.hotkey:
            errors.append(message(Code.MISSING_HOTKEY, action=s.action))
        elif action.needs_playlist and not s.playlist_id:
            errors.append(message(Code.MISSING_PLAYLIST, action=s.action, hotkey=s.hotkey))
        elif action.needs_playlist and (s.action, s.hotkey) in seen_targeted:
            errors.append(message(Code.DUPLICATE_HOTKEY, action=s.action, hotkey=s.hotkey))
        elif not action.needs_playlist and s.action in seen_simple:
            errors.append(message(Code.SINGLE_HOTKEY_ONLY, action=s.action))
        seen_simple.add(s.action)
        seen_targeted.add((s.action, s.hotkey))
    return errors


def conflicts(shortcuts: list[Shortcut]) -> dict[str, list[Shortcut]]:
    """Hotkeys bound to more than one shortcut (allowed, all of them run)."""
    by_key: dict[str, list[Shortcut]] = {}
    for s in shortcuts:
        by_key.setdefault(s.hotkey, []).append(s)
    return {k: v for k, v in by_key.items() if len(v) > 1}



# ── config.yaml ─────────────────────────────────────────────────────────────

def _example_text() -> str:
    return CONFIG_EXAMPLE.read_text(encoding="utf-8")


def _header() -> str:
    """The example's leading comment block, kept on top of every saved file."""
    lines = []
    for line in _example_text().splitlines():
        if line.startswith("#") or not line.strip():
            lines.append(line)
        else:
            break
    return "\n".join(lines).rstrip() + "\n\n"


def ensure_config(path: Path) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_example_text(), encoding="utf-8")


def load(path: Path) -> tuple[list[Shortcut], list[Message]]:
    """Read config.yaml (creating it if missing). Entries that can't be used
    are skipped and reported; the rest still load."""
    ensure_config(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        return [], [message(Code.CONFIG_INVALID, line=(mark.line + 1) if mark else 0, error=str(getattr(e, "problem", e)))]
    entries = data.get("shortcuts") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return [], [message(Code.CONFIG_INVALID, line=0, error="expected a 'shortcuts:' list")]

    shortcuts: list[Shortcut] = []
    problems: list[Message] = []
    for number, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict) or not entry.get("action") or not entry.get("hotkey"):
            problems.append(message(Code.CONFIG_ENTRY_INVALID, number=number))
            continue
        playlist = entry.get("playlist")
        candidate = Shortcut(str(entry["action"]), normalize_hotkey(entry["hotkey"]),
                             str(playlist) if playlist else None)
        errors = validate([*shortcuts, candidate])
        if errors:
            problems.append(errors[-1])
            continue
        shortcuts.append(candidate)
    return shortcuts, problems


def save(path: Path, shortcuts: list[Shortcut]) -> None:
    """Rewrite config.yaml atomically (a reader never sees half a file)."""
    entries = []
    for s in shortcuts:
        entry: dict[str, str] = {"action": s.action, "hotkey": s.hotkey}
        if s.playlist_id:
            entry["playlist"] = s.playlist_id
        entries.append(entry)
    body = yaml.safe_dump({"shortcuts": entries}, sort_keys=False, allow_unicode=True, default_flow_style=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(_header() + body, encoding="utf-8")
    os.replace(tmp, path)
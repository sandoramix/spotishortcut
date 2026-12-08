"""Global hotkey listener.

Key handling is the same as the original main.py loop, so hotkeys recorded
by any version keep matching. Actions run on one worker thread: the OS
keyboard hook must return fast, and a Spotify request can take seconds.
"""
from __future__ import annotations

import queue
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from pynput import keyboard as pyk
from pynput.keyboard import Key

from app import shortcuts as sc
from pathlib import Path
from app.events import log
from app.messages import Code
from app.utils import (ADD_TO_LIKED, ADD_TO_PLAYLIST, PAUSE, REM_FR_LIKED, REM_FR_PLAYLIST, TGL_LOOP,
                       TGL_SHUFFLE, NEXT_TRACK, PLAY_PAUSE, PREVIOUS_TRACK, VOLUME_DOWN, VOLUME_MUTE, VOLUME_UP, forgeHotkey, formatKey, isSpecialKey, sortedHotkey)

VOLUME_STEP = 5  # percent per volume up/down press

# action id -> handler(playlist_id or None)
Handlers = dict[str, Callable[[Optional[str]], None]]


def spotify_handlers(spotify) -> Handlers:
    """Handlers for the Spotify actions. The app-level ones (close,
    showWindow) are added by whoever hosts the manager."""
    return {
        ADD_TO_PLAYLIST: lambda pid: spotify.add_current_to_playlist(pid),
        REM_FR_PLAYLIST: lambda pid: spotify.remove_current_from_playlist(pid),
        ADD_TO_LIKED: lambda _: spotify.add_current_to_liked(),
        REM_FR_LIKED: lambda _: spotify.remove_current_from_liked(),
        TGL_LOOP: lambda _: spotify.loop_toggle(),
        TGL_SHUFFLE: lambda _: spotify.shuffle_toggle(),
        PLAY_PAUSE: lambda _: spotify.play_pause(),
        NEXT_TRACK: lambda _: spotify.next_track(),
        PREVIOUS_TRACK: lambda _: spotify.previous_track(),
        VOLUME_UP: lambda _: spotify.volume_step(VOLUME_STEP),
        VOLUME_DOWN: lambda _: spotify.volume_step(-VOLUME_STEP),
        VOLUME_MUTE: lambda _: spotify.mute_toggle(),
    }


class HotkeyManager:
    WATCH_INTERVAL = 1.5  # seconds between config.yaml change checks

    def __init__(self, config_path: Path, handlers: Handlers) -> None:
        self.config_path = config_path
        self._mtime: Optional[float] = None
        self._stop = threading.Event()
        self._handlers = handlers
        self._bindings: dict[str, list[sc.Shortcut]] = {}
        self._shortcuts: list[sc.Shortcut] = []
        self._pressed: set = set()
        self._listener: Optional[pyk.Listener] = None
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hotkey-action")
        self._recording: Optional[queue.Queue[str]] = None
        self._lock = threading.Lock()
        self.paused = False

    # ── lifecycle ───────────────────────────────────────────────────────────

    def start(self) -> None:
        self.reload()
        self._listener = pyk.Listener(on_press=self._on_press, on_release=self._on_release)
        self._listener.start()
        if sys.platform == "darwin":
            # macOS delivers keys only to apps allowed under Privacy & Security
            # > Accessibility; without it the listener runs but hears nothing.
            self._listener.wait()
            if not getattr(self._listener, "IS_TRUSTED", True):
                log(Code.MAC_ACCESSIBILITY, "warning")
        threading.Thread(target=self._watch, name="config-watch", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
        if self._listener:
            self._listener.stop()
        self._worker.shutdown(wait=False, cancel_futures=True)

    def join(self) -> None:
        if self._listener:
            self._listener.join()

    # ── shortcuts ───────────────────────────────────────────────────────────

    @property
    def shortcuts(self) -> list[sc.Shortcut]:
        return list(self._shortcuts)

    def reload(self) -> None:
        """Read config.yaml (created if missing) and use it. Unusable
        entries are skipped and reported."""
        shortcuts, problems = sc.load(self.config_path)
        self._mtime = self._current_mtime()
        for problem in problems:
            log(problem.code, "warning", **problem.params)
        self._apply(shortcuts)
        log(Code.SHORTCUTS_LOADED, count=len(shortcuts))

    def replace(self, shortcuts: list[sc.Shortcut]) -> None:
        """Save a new shortcut list to config.yaml and use it right away."""
        sc.save(self.config_path, shortcuts)
        self._mtime = self._current_mtime()
        self._apply(shortcuts)

    def _current_mtime(self) -> Optional[float]:
        try:
            return self.config_path.stat().st_mtime
        except OSError:
            return None

    def _watch(self) -> None:
        """Pick up hand edits of config.yaml while running."""
        while not self._stop.wait(self.WATCH_INTERVAL):
            if self._current_mtime() != self._mtime:
                try:
                    self.reload()
                except Exception as e:  # keep watching whatever happens
                    log(Code.CONFIG_INVALID, "warning", line=0, error=str(e))

    def _apply(self, shortcuts: list[sc.Shortcut]) -> None:
        bindings: dict[str, list[sc.Shortcut]] = {}
        for s in shortcuts:
            bindings.setdefault(s.hotkey, []).append(s)
        with self._lock:
            self._shortcuts = shortcuts
            self._bindings = bindings

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        log(Code.HOTKEYS_PAUSED if paused else Code.HOTKEYS_RESUMED, "warning" if paused else "info")

    # ── recording (GUI key picker) ──────────────────────────────────────────

    def record(self, timeout: float = 15.0) -> Optional[str]:
        """Block until the user presses a key combination and return it in
        config format, without triggering any shortcut. None on timeout."""
        box: queue.Queue[str] = queue.Queue(maxsize=1)
        self._recording = box
        try:
            return box.get(timeout=timeout)
        except queue.Empty:
            return None
        finally:
            self._recording = None

    def cancel_record(self) -> None:
        box = self._recording
        if box is not None:
            try:
                box.put_nowait("")
            except queue.Full:
                pass

    # ── pynput callbacks (run on the OS hook thread: keep them fast) ────────

    def _canonical(self, key):
        return key if isSpecialKey(key) else self._listener.canonical(key)

    def _on_press(self, key) -> None:
        try:
            if any(modifier in self._pressed for modifier in (Key.shift, Key.ctrl, Key.alt)):
                self._pressed.add(key)
            else:
                self._pressed.add(self._canonical(key))
        except Exception:
            pass

    def _on_release(self, key) -> None:
        try:
            names = [
                name for name in (formatKey(k, self._listener.canonical(k)) for k in list(self._pressed))
                if name is not None
            ]
            self._pressed.discard(key)
            self._pressed.discard(self._canonical(key))
            if not names:
                return
            hotkey = sortedHotkey(forgeHotkey(names))
            self._pressed = set()
            self._dispatch(hotkey)
        except Exception:
            pass

    def _dispatch(self, hotkey: str) -> None:
        box = self._recording
        if box is not None:
            try:
                box.put_nowait(hotkey)
            except queue.Full:
                pass
            return

        with self._lock:
            bound = list(self._bindings.get(hotkey, ()))
        if not bound:
            return
        if any(s.action == PAUSE for s in bound):
            self.set_paused(not self.paused)
            return
        if self.paused:
            log(Code.HOTKEYS_ARE_PAUSED, "warning")
            return
        for s in bound:
            self._worker.submit(self._run, s)

    def _run(self, shortcut: sc.Shortcut) -> None:
        handler = self._handlers.get(shortcut.action)
        if handler is None:
            return
        try:
            handler(shortcut.playlist_id)
        except Exception as e:
            log(Code.ACTION_FAILED, "error", action=shortcut.action, error=str(e))

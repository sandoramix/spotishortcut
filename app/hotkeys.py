"""Global hotkey listener.

A shortcut fires when its last key goes down (not on release), so it feels
instant. Held keys repeat only for actions that make sense to repeat
(volume, seek). Shortcuts made of modifiers only (e.g. Ctrl+Shift) fire on
release, if no other key was pressed meanwhile.

Keys are named by app/keys.py from the physical key, so recording and
matching agree whatever modifiers are held. On Windows the low-level hook
is read directly: that also allows keeping a hotkey's key away from the app
in front ("block keys", optional) and checking with the OS which keys are
really still down (a modifier whose release was missed, e.g. around Win+L,
would otherwise break the next hotkey).

Actions run on one worker thread: the OS keyboard hook must return fast,
and a Spotify request can take seconds.
"""
from __future__ import annotations

import queue
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Optional

from pynput import keyboard as pyk

from app import events
from app import keys
from app import shortcuts as sc
from app.events import ActivityEvent, log
from app.messages import Code
from app.utils import (ADD_TO_LIKED, ADD_TO_PLAYLIST, NEXT_TRACK, PAUSE, PLAY_PAUSE, PREVIOUS_TRACK, REM_FR_LIKED,
                       REM_FR_PLAYLIST, SEEK_BACKWARD, SEEK_FORWARD, TGL_LOOP, TGL_SHUFFLE, TOGGLE_LIKED,
                       TOGGLE_PLAYLIST, VOLUME_DOWN, VOLUME_MUTE, VOLUME_UP)

VOLUME_STEP = 5      # percent per volume up/down press
SEEK_STEP_MS = 10_000
WINDOWS = sys.platform == "win32"

# action id -> handler(playlist_id or None)
Handlers = dict[str, Callable[[Optional[str]], None]]


def spotify_handlers(spotify) -> Handlers:
    """Handlers for the Spotify actions. The app-level ones (close,
    showWindow) are added by whoever hosts the manager."""
    return {
        ADD_TO_PLAYLIST: lambda pid: spotify.add_current_to_playlist(pid),
        REM_FR_PLAYLIST: lambda pid: spotify.remove_current_from_playlist(pid),
        TOGGLE_PLAYLIST: lambda pid: spotify.toggle_in_playlist(pid),
        ADD_TO_LIKED: lambda _: spotify.add_current_to_liked(),
        REM_FR_LIKED: lambda _: spotify.remove_current_from_liked(),
        TOGGLE_LIKED: lambda _: spotify.toggle_liked(),
        TGL_LOOP: lambda _: spotify.loop_toggle(),
        TGL_SHUFFLE: lambda _: spotify.shuffle_toggle(),
        PLAY_PAUSE: lambda _: spotify.play_pause(),
        NEXT_TRACK: lambda _: spotify.next_track(),
        PREVIOUS_TRACK: lambda _: spotify.previous_track(),
        SEEK_FORWARD: lambda _: spotify.seek_by(SEEK_STEP_MS),
        SEEK_BACKWARD: lambda _: spotify.seek_by(-SEEK_STEP_MS),
        VOLUME_UP: lambda _: spotify.volume_step(VOLUME_STEP),
        VOLUME_DOWN: lambda _: spotify.volume_step(-VOLUME_STEP),
        VOLUME_MUTE: lambda _: spotify.mute_toggle(),
    }


# Actions that repeat while their key is held, at most every REPEAT_EVERY s.
REPEATABLE = frozenset({VOLUME_UP, VOLUME_DOWN, SEEK_FORWARD, SEEK_BACKWARD})
REPEAT_EVERY = 0.15

# Windows low-level hook messages.
_WM_KEYDOWN, _WM_KEYUP, _WM_SYSKEYDOWN, _WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105


def _physically_down(vk: int) -> bool:
    import ctypes
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


class HotkeyManager:
    WATCH_INTERVAL = 1.5  # seconds between config.yaml change checks

    def __init__(self, config_path: Path, handlers: Handlers) -> None:
        self.config_path = config_path
        self._mtime: Optional[float] = None
        self._stop = threading.Event()
        self._handlers = handlers
        self._bindings: dict[str, list[sc.Shortcut]] = {}
        self._shortcuts: list[sc.Shortcut] = []
        self._listener: Optional[pyk.Listener] = None
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hotkey-action")
        self._recording: Optional[queue.Queue[str]] = None
        self._lock = threading.Lock()
        self.paused = False
        # Windows: keep a fired hotkey's key from reaching the app in front.
        self.block_keys = False
        # Called after a shortcut's action ran, with what it logged.
        self.on_action: Optional[Callable[[sc.Shortcut, list[ActivityEvent]], None]] = None
        # Key state (touched only on the hook thread).
        self._down: dict[str, Optional[int]] = {}  # name -> Windows vk (None elsewhere)
        self._swallowed: set[str] = set()          # keys whose release must be blocked too
        self._chord = False                        # a non-modifier key went down since all were up
        self._last_fire: dict[str, float] = {}

    # ── lifecycle ───────────────────────────────────────────────────────────

    def start(self) -> None:
        self.reload()
        if WINDOWS:
            # Every key event goes through the filter (it can block it);
            # returning False there skips pynput's own callbacks.
            self._listener = pyk.Listener(win32_event_filter=self._win_filter)
        else:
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

    @staticmethod
    def can_block_keys() -> bool:
        return WINDOWS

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

    def run_now(self, shortcut: sc.Shortcut) -> None:
        """Run a shortcut's action as if its keys were pressed (to try it)."""
        self._worker.submit(self._run, shortcut)

    # ── recording (GUI key picker) ──────────────────────────────────────────

    def record(self, timeout: float = 15.0) -> Optional[str]:
        """Block until the user presses a key combination and return it in
        config format, without triggering any shortcut. None on timeout or
        when cancelled (Esc, or cancel_record())."""
        box: queue.Queue[str] = queue.Queue(maxsize=1)
        self._recording = box
        try:
            return box.get(timeout=timeout) or None
        except queue.Empty:
            return None
        finally:
            self._recording = None

    def cancel_record(self) -> None:
        self._deliver("")

    def _deliver(self, hotkey: str) -> None:
        box = self._recording
        if box is not None:
            try:
                box.put_nowait(hotkey)
            except queue.Full:
                pass

    # ── key events (run on the OS hook thread: keep them fast) ──────────────

    def _win_filter(self, msg: int, data) -> bool:
        """Windows: every keyboard event. Blocks it if a hotkey wants that."""
        block = False
        try:
            vk = int(data.vkCode)
            if msg in (_WM_KEYDOWN, _WM_SYSKEYDOWN):
                block = self._key_down(keys.from_vk(vk), vk)
            elif msg in (_WM_KEYUP, _WM_SYSKEYUP):
                block = self._key_up(keys.from_vk(vk))
        except Exception:
            block = False
        if block and self._listener is not None:
            self._listener.suppress_event()  # raises: the event goes nowhere else
        return False  # handled here: skip pynput's callbacks

    def _on_press(self, key) -> None:
        try:
            self._key_down(keys.name_of(key), None)
        except Exception:
            pass

    def _on_release(self, key) -> None:
        try:
            self._key_up(keys.name_of(key))
        except Exception:
            pass

    def _forget_stale(self, current: str) -> None:
        """Windows: drop keys the OS says are no longer down (missed releases)."""
        for name, vk in list(self._down.items()):
            if name != current and vk is not None and not _physically_down(vk):
                del self._down[name]
                self._swallowed.discard(name)

    def _key_down(self, name: Optional[str], vk: Optional[int]) -> bool:
        """A key went down (or repeats while held). True: block it."""
        if not name:
            return False
        repeat = name in self._down
        self._down[name] = vk
        if WINDOWS and not repeat:
            self._forget_stale(name)
        if name in keys.MODIFIERS:
            return False
        self._chord = True
        hotkey = keys.combo(self._down)

        if self._recording is not None:
            if not repeat:
                only_esc = name == "esc" and len(self._down) == 1
                self._deliver("" if only_esc else hotkey)
            self._swallowed.add(name)
            return WINDOWS  # keep the keys of a recording away from other apps

        with self._lock:
            bound = list(self._bindings.get(hotkey, ()))
        if not bound:
            return name in self._swallowed
        block = WINDOWS and self.block_keys
        if block:
            self._swallowed.add(name)
        if repeat:
            again = [s for s in bound if s.action in REPEATABLE]
            now = time.monotonic()
            if again and not self.paused and now - self._last_fire.get(hotkey, 0) >= REPEAT_EVERY:
                self._last_fire[hotkey] = now
                for s in again:
                    self._worker.submit(self._run, s)
            return block
        self._last_fire[hotkey] = time.monotonic()
        self._dispatch(bound)
        return block

    def _key_up(self, name: Optional[str]) -> bool:
        """A key went up. True: block it (its press was blocked)."""
        if not name:
            return False
        held = dict(self._down)
        self._down.pop(name, None)
        block = name in self._swallowed
        self._swallowed.discard(name)
        if name in keys.MODIFIERS and name in held and not self._chord:
            # Modifiers only (e.g. Ctrl+Shift), released without another key.
            hotkey = keys.combo(held)
            self._chord = True  # once per press, not again for the other modifier
            if self._recording is not None:
                self._deliver(hotkey)
            else:
                with self._lock:
                    bound = list(self._bindings.get(hotkey, ()))
                if bound:
                    self._dispatch(bound)
        if not self._down:
            self._chord = False
        return block

    def _dispatch(self, bound: list[sc.Shortcut]) -> None:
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
        last = events.last_id()
        try:
            handler(shortcut.playlist_id)
        except Exception as e:
            log(Code.ACTION_FAILED, "error", action=shortcut.action, error=str(e))
        if self.on_action is not None:
            try:
                self.on_action(shortcut, events.since(last))
            except Exception:
                pass

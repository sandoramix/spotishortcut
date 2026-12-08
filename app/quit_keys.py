"""Quit from the terminal: Ctrl+\\ or Ctrl+C (also Ctrl+Break on Windows).

The way out when a bad config makes the window or the hotkeys unusable. Needed
because the GUI's main thread sits in the native event loop, where Python's
own Ctrl+C handling (KeyboardInterrupt) never gets a chance to run.
"""
from __future__ import annotations

import signal
import sys
import threading
from typing import Callable

_keep: list[object] = []  # native callbacks must outlive this module's functions


def watch(on_quit: Callable[[], None]) -> None:
    """Call on_quit (once) when a quit key is pressed in the terminal.
    Start it only once nothing else reads the terminal (setup prompts would
    lose keystrokes to it)."""
    fired = threading.Event()

    def quit_once() -> None:
        if not fired.is_set():
            fired.set()
            on_quit()

    if sys.platform == "win32":
        _watch_windows(quit_once)
    else:
        # Ctrl+\ is SIGQUIT, Ctrl+C is SIGINT. Handlers must be set explicitly:
        # an ignored SIGINT may be inherited from the launcher.
        for sig in (signal.SIGQUIT, signal.SIGINT):
            signal.signal(sig, lambda *_: threading.Thread(target=quit_once, daemon=True).start())


def _watch_windows(quit_once: Callable[[], None]) -> None:
    import ctypes

    # Ctrl+C / Ctrl+Break arrive as console control events, on a thread the
    # OS creates: handle them there (returning True = handled).
    handler_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)

    def on_ctrl(event: int) -> bool:
        if event in (0, 1):  # CTRL_C_EVENT, CTRL_BREAK_EVENT
            threading.Thread(target=quit_once, daemon=True).start()
            return True
        return False

    handler = handler_type(on_ctrl)
    _keep.append(handler)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, True)

    # Ctrl+\ is no signal on Windows, just the key code 0x1C: read keys.
    if sys.stdin is None or not sys.stdin.isatty():
        return
    import msvcrt

    def read_keys() -> None:
        while True:
            try:
                key = msvcrt.getwch()
            except Exception:
                return
            if key in ("\x1c", "\x03"):  # Ctrl+\, Ctrl+C (if it came as a key)
                quit_once()
                return

    threading.Thread(target=read_keys, daemon=True, name="quit-keys").start()

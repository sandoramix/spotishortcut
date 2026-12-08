"""One running SpotiShortcut per user: two would both react to every hotkey.

The lock (a named mutex on Windows, a locked file elsewhere) is dropped by the
system when the process ends, however it ends, so it can't be left behind.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

from app.paths import APP_NAME

_lock: Optional[int] = None  # mutex handle (Windows) or file descriptor


def acquire() -> bool:
    """False if another instance holds the lock."""
    global _lock
    if _lock is not None:
        return True
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        handle = kernel32.CreateMutexW(None, False, f"Local\\{APP_NAME}")
        error = ctypes.get_last_error()
        if error == 183 or (not handle and error == 5):  # already exists / owned by an elevated copy
            if handle:
                kernel32.CloseHandle(wintypes.HANDLE(handle))
            return False
        _lock = handle
        return True

    import fcntl

    folder = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
    try:
        fd = os.open(folder / f"{APP_NAME.lower()}-{os.getuid()}.lock", os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        return True  # no place for a lock: better to start than to refuse
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return False
    except OSError:
        pass  # filesystem without locks: same, start anyway
    _lock = fd
    return True


def release() -> None:
    """Before starting our own replacement (an update), which must not find us."""
    global _lock
    if _lock is None:
        return
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(_lock))
    else:
        os.close(_lock)
    _lock = None


def warn(text: str) -> None:
    """Tell the user in a dialog: a second start usually has no terminal."""
    print(text, file=sys.stderr) if sys.stderr else None
    try:
        if sys.platform == "win32":
            import ctypes

            # MB_ICONWARNING | MB_SETFOREGROUND
            ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x30 | 0x10000)
        elif sys.platform == "darwin":
            subprocess.run(["osascript", "-e", f'display alert "{APP_NAME}" message "{text}"'],
                           check=False, capture_output=True)
        else:
            import gi

            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk

            dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.OK,
                                       text=APP_NAME)
            dialog.format_secondary_text(text)
            dialog.set_title(APP_NAME)
            dialog.set_keep_above(True)
            dialog.run()
            dialog.destroy()
    except Exception:
        pass  # no desktop: the printed line has to do

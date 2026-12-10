"""Start SpotiShortcut at login, minimized to the tray.

Windows: a value under HKCU\\...\\CurrentVersion\\Run. Linux: a .desktop file
in ~/.config/autostart. macOS: a LaunchAgent in ~/Library/LaunchAgents. All
are per user and need no admin rights.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from app.paths import APP_DIR, APP_NAME, EXECUTABLE, FROZEN

MINIMIZED_FLAG = "--minimized"
MACOS = sys.platform == "darwin"
LAUNCH_AGENT_LABEL = "io.github.sandoramix.spotishortcut"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def supported() -> bool:
    return sys.platform == "win32" or sys.platform.startswith("linux") or MACOS


def command() -> list[str]:
    """How login should start this copy of the app (the binary, or main.py
    from source with the windowless pythonw on Windows)."""
    if FROZEN:
        return [str(EXECUTABLE), MINIMIZED_FLAG]
    python = Path(sys.executable)
    if sys.platform == "win32" and (python.parent / "pythonw.exe").exists():
        python = python.parent / "pythonw.exe"  # no console window at login
    return [str(python), str(APP_DIR / "main.py"), MINIMIZED_FLAG]


def _autostart_file() -> Path:
    if MACOS:
        return Path.home() / "Library" / "LaunchAgents" / f"{LAUNCH_AGENT_LABEL}.plist"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "autostart" / f"{APP_NAME.lower()}.desktop"


def is_enabled() -> bool:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
                winreg.QueryValueEx(key, APP_NAME)
            return True
        except OSError:
            return False
    return _autostart_file().is_file()


def set_enabled(enabled: bool) -> None:
    if sys.platform == "win32":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(command()))
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return
    path = _autostart_file()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if MACOS:
        import plistlib  # loaded by launchd at the next login
        with open(path, "wb") as f:
            plistlib.dump({"Label": LAUNCH_AGENT_LABEL, "ProgramArguments": command(), "RunAtLoad": True}, f)
        return
    exec_line = " ".join(f'"{part}"' for part in command())
    path.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        f"Exec={exec_line}\n"
        "X-GNOME-Autostart-enabled=true\n",
        encoding="utf-8",
    )


def refresh() -> None:
    """If enabled, point the entry at this copy (the app may have moved)."""
    try:
        if supported() and is_enabled():
            set_enabled(True)
    except OSError:
        pass

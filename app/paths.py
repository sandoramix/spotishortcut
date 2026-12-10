"""Where SpotiShortcut keeps its files.

The app ships no data files: it creates them on first run in the data
folder, the per-user config folder (default) or, for a portable setup, the
folder that holds the app:
  config.yaml       shortcuts (made from config.example.yaml, hand-editable)
  spotishortcut.db  settings, Spotify login, song cache
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

APP_NAME = "SpotiShortcut"
DB_NAME = "spotishortcut.db"
CONFIG_NAME = "config.yaml"

# True inside a PyInstaller build (single-file binary; on macOS a .app bundle).
FROZEN = bool(getattr(sys, "frozen", False))
MACOS = sys.platform == "darwin"


def _bundle() -> Optional[Path]:
    """macOS build: the SpotiShortcut.app the binary runs from
    (<bundle>/Contents/MacOS/SpotiShortcut)."""
    exe = Path(sys.executable).resolve()
    if FROZEN and MACOS and exe.parent.name == "MacOS" and exe.parents[1].name == "Contents":
        return exe.parents[2]
    return None


BUNDLE = _bundle()


def _appimage() -> Optional[Path]:
    """Linux AppImage: the .AppImage file itself (the binary runs from a
    temporary read-only mount of it). The variables are inherited by child
    processes, so they only count if we really run from that mount."""
    image, mount = os.environ.get("APPIMAGE"), os.environ.get("APPDIR")
    if FROZEN and image and mount and Path(mount).resolve() in Path(sys.executable).resolve().parents:
        return Path(image).resolve()
    return None


APPIMAGE = _appimage()
# The file the user starts: what shortcuts, autostart and updates point at.
EXECUTABLE = APPIMAGE or Path(sys.executable).resolve()

# Folder holding the binary (or the project root when run from source). On
# macOS, the folder holding the .app: nothing is ever written inside a bundle.
if BUNDLE is not None:
    APP_DIR = BUNDLE.parent
elif FROZEN:
    APP_DIR = EXECUTABLE.parent
else:
    APP_DIR = Path(__file__).resolve().parent.parent

# Read-only files bundled into the binary (the built web UI). A one-file
# binary unpacks them to a temp folder (sys._MEIPASS): never write there.
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
WEB_DIR = RESOURCE_DIR / "app" / "gui" / "frontend" / "dist"
ASSETS_DIR = RESOURCE_DIR / "app" / "gui" / "assets"
CONFIG_EXAMPLE = RESOURCE_DIR / "config.example.yaml"
# The Linux "qt" build (run.py --build --qt): Chromium engine instead of WebKitGTK.
QT_BUILD = FROZEN and (RESOURCE_DIR / "engine-qt").is_file()


def user_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_NAME.lower()


def db_file(data_dir: Path) -> Path:
    return data_dir / DB_NAME


def config_file(data_dir: Path) -> Path:
    return data_dir / CONFIG_NAME

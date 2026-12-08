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

APP_NAME = "SpotiShortcut"
DB_NAME = "spotishortcut.db"
CONFIG_NAME = "config.yaml"

# True inside a PyInstaller build (single-file binary).
FROZEN = bool(getattr(sys, "frozen", False))

# Folder holding the binary (or the project root when run from source).
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent

# Read-only files bundled into the binary (the built web UI). A one-file
# binary unpacks them to a temp folder (sys._MEIPASS): never write there.
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
WEB_DIR = RESOURCE_DIR / "app" / "gui" / "frontend" / "dist"
ASSETS_DIR = RESOURCE_DIR / "app" / "gui" / "assets"
CONFIG_EXAMPLE = RESOURCE_DIR / "config.example.yaml"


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

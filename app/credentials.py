"""Data folder discovery, Spotify app credentials and first-run setup.

Login uses PKCE, so the only thing a user must provide is the Client ID of
an app they registered on the Spotify dashboard: no client secret. It is
stored in the app's database, like everything else.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from spotipy import CacheHandler

from app.db import Database
from app.paths import APP_DIR, db_file, user_dir

DEFAULT_REDIRECT_URL = "http://127.0.0.1:9005"
DASHBOARD_URL = "https://developer.spotify.com/dashboard"

CLIENT_ID = "client_id"
REDIRECT_URL = "redirect_url"
LANGUAGE = "language"
SPOTIFY_TOKEN = "spotify_token"
LOGGED_OUT = "logged_out"  # "1": the user logged out, don't open the login page by itself

_CLIENT_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def is_valid_client_id(value: str) -> bool:
    return bool(_CLIENT_ID_RE.match(value.strip().lower()))


def location_dir(location: str) -> Path:
    """'user' -> per-user config folder, 'app' -> next to the app (portable)."""
    return APP_DIR if location == "app" else user_dir()


def find_data_dir() -> Optional[Path]:
    """The folder that already holds a database, portable one first."""
    return next((d for d in (APP_DIR, user_dir()) if db_file(d).is_file()), None)


def open_database(data_dir: Path) -> Database:
    """Open (creating if needed) the data folder's database."""
    data_dir.mkdir(parents=True, exist_ok=True)
    return Database(str(db_file(data_dir)))


def read_client_id(db: Database) -> Optional[str]:
    value = db.get_setting(CLIENT_ID) or ""
    return value if is_valid_client_id(value) else None


def save_client_id(db: Database, client_id: str) -> None:
    client_id = client_id.strip().lower()
    if not is_valid_client_id(client_id):
        raise ValueError("A Spotify Client ID is 32 hexadecimal characters.")
    db.set_setting(CLIENT_ID, client_id)


def redirect_url(db: Optional[Database] = None) -> str:
    return (db.get_setting(REDIRECT_URL) if db else None) or DEFAULT_REDIRECT_URL


class DatabaseTokenCache(CacheHandler):
    """Keeps spotipy's login token in the database instead of a loose file."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def get_cached_token(self):
        raw = self._db.get_setting(SPOTIFY_TOKEN)
        return json.loads(raw) if raw else None

    def save_token_to_cache(self, token_info) -> None:
        self._db.set_setting(SPOTIFY_TOKEN, json.dumps(token_info))


def forget_login(db: Database) -> None:
    db.set_setting(SPOTIFY_TOKEN, None)


# ── terminal setup (--cli) ──────────────────────────────────────────────────

SETUP_STEPS = [
    f"Open {DASHBOARD_URL} and log in.",
    "Click 'Create app'. Any name and description will do.",
    f"Set Redirect URI to exactly: {DEFAULT_REDIRECT_URL}",
    "Tick 'Web API', accept the terms and save.",
    "Open the app's Settings and copy its Client ID.",
]


def _prompt_location() -> Path:
    options = [
        ("your user folder (recommended)", user_dir()),
        ("next to the app (portable)", APP_DIR),
    ]
    print("Where should SpotiShortcut save its data?")
    for number, (label, path) in enumerate(options, start=1):
        print(f"  {number}. {label}\n     {path}")
    while True:
        answer = input("Choose 1 or 2 [1]: ").strip() or "1"
        if answer in ("1", "2"):
            return options[int(answer) - 1][1]
        print("Please type 1 or 2.")


def _prompt_client_id(db: Database) -> None:
    print("\nConnect SpotiShortcut to your Spotify account:")
    for number, step in enumerate(SETUP_STEPS, start=1):
        print(f"  {number}. {step}")
    print()
    while True:
        value = input("Paste your Client ID: ").strip()
        if is_valid_client_id(value):
            save_client_id(db, value)
            print("Saved.\n")
            return
        print("That doesn't look like a Client ID (32 characters, 0-9 and a-f). Try again.")


def setup_in_terminal() -> tuple[Path, Database]:
    """Find or create the data folder and make sure it holds a Client ID."""
    data_dir = find_data_dir()
    if data_dir is None:
        print("FIRST-TIME SETUP\n")
        data_dir = _prompt_location()
    db = open_database(data_dir)
    if not read_client_id(db):
        _prompt_client_id(db)
    return data_dir, db

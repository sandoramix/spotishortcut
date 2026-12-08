"""Database schema, kept up to date by numbered migrations.

The database records how far it got in SQLite's `PRAGMA user_version`.
MIGRATIONS[n] takes a database from version n to n + 1; each one runs in its
own transaction, together with the version bump, so a failure leaves the file
at the last good version. Never edit a released migration: append a new one.

Data kinds:
* user data (setting, hidden_playlist, play): can't be fetched again.
* cache (everything else): a copy of the Spotify library. A migration may
  empty it or clear playlist snapshots; the next sync fills it again.
"""
from __future__ import annotations

import sqlite3
from typing import Callable, Union

# v2.0.0 - v2.2.0. Before migrations existed the cache layout was tracked by
# setting 'cache_version' ("4" in every release): it stays "4" so an older
# SpotiShortcut opening this file keeps its cache instead of wiping tables.
_BASELINE = """
CREATE TABLE IF NOT EXISTS setting (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Playlists hidden from the GUI's Now Playing toggles. No foreign key:
-- the preference must survive the playlist cache being emptied.
CREATE TABLE IF NOT EXISTS hidden_playlist (
    playlist_id TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS artist (
    id   TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS album (
    id        TEXT PRIMARY KEY,
    name      TEXT NOT NULL,
    image_url TEXT
);

CREATE TABLE IF NOT EXISTS track (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    album_id    TEXT REFERENCES album(id) ON DELETE SET NULL,
    duration_ms INTEGER,
    popularity  INTEGER
);

-- Ordered: position 0 is the main artist.
CREATE TABLE IF NOT EXISTS track_artist (
    track_id  TEXT    NOT NULL REFERENCES track(id)  ON DELETE CASCADE,
    artist_id TEXT    NOT NULL REFERENCES artist(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,
    PRIMARY KEY (track_id, artist_id)
);
CREATE INDEX IF NOT EXISTS track_artist_by_artist ON track_artist(artist_id);

CREATE TABLE IF NOT EXISTS playlist (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    owner_id    TEXT NOT NULL,
    -- Spotify's version marker; NULL forces a resync of this playlist.
    snapshot_id TEXT,
    image_url   TEXT
);

CREATE TABLE IF NOT EXISTS playlist_track (
    playlist_id TEXT NOT NULL REFERENCES playlist(id) ON DELETE CASCADE,
    track_id    TEXT NOT NULL REFERENCES track(id)    ON DELETE CASCADE,
    PRIMARY KEY (playlist_id, track_id)
);
CREATE INDEX IF NOT EXISTS playlist_track_by_track ON playlist_track(track_id);

INSERT OR REPLACE INTO setting (key, value) VALUES ('cache_version', '4');
"""

_CACHE_TABLES = ("playlist_track", "playlist", "track_artist", "track", "album", "artist")


def _baseline(conn: sqlite3.Connection) -> None:
    # A file from a development build before v2.0.0 may hold another cache
    # layout: empty it (the sync refills it) before creating the released one.
    row = conn.execute(
        "SELECT value FROM setting WHERE key = 'cache_version'"
    ).fetchone() if _has_table(conn, "setting") else None
    if (row is None or row[0] != "4") and any(_has_table(conn, t) for t in _CACHE_TABLES):
        for table in _CACHE_TABLES:
            conn.execute(f'DROP TABLE IF EXISTS "{table}"')
    for statement in _statements(_BASELINE):
        conn.execute(statement)


# v2.3.0: listening history, added dates, Liked Songs.
_HISTORY = """
-- One row per play of 30 s or more: from Spotify's data export (imported)
-- and from "recently played" (recorded while the app runs). User data.
CREATE TABLE play (
    track_id  TEXT    NOT NULL,
    played_at INTEGER NOT NULL,  -- unix seconds, when the play ended
    ms_played INTEGER,           -- NULL: unknown (recorded plays)
    PRIMARY KEY (track_id, played_at)
) WITHOUT ROWID;

-- ISO timestamp; NULL for songs added before Spotify kept it.
ALTER TABLE playlist_track ADD COLUMN added_at TEXT;

CREATE TABLE liked_track (
    track_id TEXT PRIMARY KEY REFERENCES track(id) ON DELETE CASCADE,
    added_at TEXT NOT NULL  -- ISO timestamp
);

-- Small cache markers (e.g. what Liked Songs looked like when last read).
CREATE TABLE cache_state (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Read every playlist again so the added dates get filled in.
UPDATE playlist SET snapshot_id = NULL;
"""

_RELEASE_DATES = """
-- "2019-05-03", "2019-05" or "2019" (Spotify's precision); NULL: not read yet.
ALTER TABLE album ADD COLUMN release_date TEXT;

-- Read playlists and Liked Songs again so the release dates get filled in.
UPDATE playlist SET snapshot_id = NULL;
DELETE FROM cache_state WHERE key = 'liked_marker';
"""

Migration = Union[str, Callable[[sqlite3.Connection], None]]

MIGRATIONS: list[Migration] = [
    _baseline,  # 0 -> 1
    _HISTORY,   # 1 -> 2
    _RELEASE_DATES,  # 2 -> 3
]

LATEST = len(MIGRATIONS)


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def _statements(script: str) -> list[str]:
    """Split a script of simple statements (no ';' or '--' inside literals)."""
    lines = [line.split("--", 1)[0] for line in script.splitlines()]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def is_empty(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'").fetchone() is None


def migrate(conn: sqlite3.Connection) -> int:
    """Bring the schema to LATEST. Returns the version it started at.
    A file from a newer SpotiShortcut (version > LATEST) is left as is."""
    start = version(conn)
    conn.execute("PRAGMA foreign_keys = OFF")  # tables may be rebuilt mid-way
    try:
        for target in range(start + 1, LATEST + 1):
            step = MIGRATIONS[target - 1]
            conn.execute("BEGIN")
            try:
                if callable(step):
                    step(conn)
                else:
                    for statement in _statements(step):
                        conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {target}")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
    return start

"""Database schema: one file holds everything the app stores.

Two kinds of tables:

* user tables (settings, hidden playlists): created if missing,
  never dropped. Change them only by adding columns/tables.
* cache tables (Spotify library copy): dropped and rebuilt whenever
  CACHE_VERSION changes; the next sync refills them. Bump CACHE_VERSION
  whenever CACHE_SCHEMA changes.
"""
import sqlite3

USER_SCHEMA = """
CREATE TABLE IF NOT EXISTS setting (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Playlists the user hid from the GUI's Now Playing toggles. No foreign key:
-- the playlist cache may be rebuilt, the preference must survive it.
CREATE TABLE IF NOT EXISTS hidden_playlist (
    playlist_id TEXT PRIMARY KEY
);
"""

USER_TABLES = {"setting", "hidden_playlist"}

CACHE_VERSION = "4"

CACHE_SCHEMA = """
CREATE TABLE artist (
    id   TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE album (
    id        TEXT PRIMARY KEY,
    name      TEXT NOT NULL,
    image_url TEXT
);

CREATE TABLE track (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    album_id    TEXT REFERENCES album(id) ON DELETE SET NULL,
    duration_ms INTEGER,
    popularity  INTEGER
);

-- Ordered: position 0 is the main artist.
CREATE TABLE track_artist (
    track_id  TEXT    NOT NULL REFERENCES track(id)  ON DELETE CASCADE,
    artist_id TEXT    NOT NULL REFERENCES artist(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,
    PRIMARY KEY (track_id, artist_id)
);
CREATE INDEX track_artist_by_artist ON track_artist(artist_id);

CREATE TABLE playlist (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    owner_id    TEXT NOT NULL,
    -- Spotify's version marker; NULL forces a resync of this playlist.
    snapshot_id TEXT,
    image_url   TEXT
);

CREATE TABLE playlist_track (
    playlist_id TEXT NOT NULL REFERENCES playlist(id) ON DELETE CASCADE,
    track_id    TEXT NOT NULL REFERENCES track(id)    ON DELETE CASCADE,
    PRIMARY KEY (playlist_id, track_id)
);
CREATE INDEX playlist_track_by_track ON playlist_track(track_id);
"""


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(USER_SCHEMA)
    row = conn.execute("SELECT value FROM setting WHERE key = 'cache_version'").fetchone()
    if row and row[0] == CACHE_VERSION:
        return
    # Rebuild the cache: drop every table that isn't user data (also removes
    # tables from older layouts), then recreate.
    stale = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ) if r[0] not in USER_TABLES]
    drops = "".join(f'DROP TABLE IF EXISTS "{t}";\n' for t in stale)
    conn.execute("PRAGMA foreign_keys = OFF")  # drop order doesn't matter then
    try:
        conn.executescript(
            f"BEGIN;\n{drops}{CACHE_SCHEMA}\n"
            f"INSERT OR REPLACE INTO setting (key, value) VALUES ('cache_version', '{CACHE_VERSION}');\nCOMMIT;"
        )
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")

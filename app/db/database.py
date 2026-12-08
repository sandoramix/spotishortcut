from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterable, Iterator, Optional

from app.db.models import Album, Artist, Playlist, Track
from app.db.schema import ensure_schema
from app.events import log
from app.messages import Code

_PLAYLIST_COLS = "id, name, owner_id, snapshot_id, image_url"
# Same columns from alias p, plus the local "visible" preference.
_PLAYLIST_SELECT = (
    "p.id, p.name, p.owner_id, p.snapshot_id, p.image_url, "
    "p.id NOT IN (SELECT playlist_id FROM hidden_playlist)"
)


def _playlist(row: tuple) -> Playlist:
    *fields, visible = row
    return Playlist(*fields, visible=bool(visible))


class Database:
    """Settings, the Spotify login and the song cache (shortcuts: config.yaml).

    Thread-safe: the hotkey listener, the sync thread and the GUI all
    share one connection, serialized by a lock. Every query is parameterized.
    """

    def __init__(self, path: str) -> None:
        self._lock = threading.RLock()
        try:
            self._conn = self._open(path)
        except sqlite3.DatabaseError as e:
            # Destructive fallback: the file is corrupt, not a database, or
            # its schema can't be rebuilt. Nothing can be read from it anyway,
            # so start over (setup runs again, the next sync refills the cache).
            log(Code.DATABASE_RECREATED, "warning", error=str(e))
            for suffix in ("", "-wal", "-shm", "-journal"):
                try:
                    os.remove(path + suffix)
                except FileNotFoundError:
                    pass
            self._conn = self._open(path)

    @staticmethod
    def _open(path: str) -> sqlite3.Connection:
        # isolation_level=None: autocommit, transactions only where we ask.
        conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            ensure_schema(conn)
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("integrity check failed")
        except BaseException:
            conn.close()
            raise
        return conn

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ── plumbing ────────────────────────────────────────────────────────────

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

    def _all(self, sql: str, params: Iterable = ()) -> list[tuple]:
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchall()

    def _one(self, sql: str, params: Iterable = ()) -> Optional[tuple]:
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchone()

    @staticmethod
    def _upsert_tracks(conn: sqlite3.Connection, tracks: Iterable[Track]) -> None:
        tracks = list(tracks)
        albums = {t.album.id: t.album for t in tracks if t.album}
        artists = {a.id: a for t in tracks for a in t.artists}
        conn.executemany(
            "INSERT INTO album (id, name, image_url) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, image_url=excluded.image_url",
            [(a.id, a.name, a.image_url) for a in albums.values()],
        )
        conn.executemany(
            "INSERT INTO artist (id, name) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET name=excluded.name",
            [(a.id, a.name) for a in artists.values()],
        )
        conn.executemany(
            "INSERT INTO track (id, name, album_id, duration_ms, popularity) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, album_id=excluded.album_id, "
            "duration_ms=excluded.duration_ms, popularity=excluded.popularity",
            [(t.id, t.name, t.album.id if t.album else None, t.duration_ms, t.popularity) for t in tracks],
        )
        conn.executemany("DELETE FROM track_artist WHERE track_id = ?", [(t.id,) for t in tracks])
        conn.executemany(
            "INSERT OR IGNORE INTO track_artist (track_id, artist_id, position) VALUES (?, ?, ?)",
            [(t.id, a.id, pos) for t in tracks for pos, a in enumerate(t.artists)],
        )

    def _load_tracks(self, where: str, params: Iterable = ()) -> list[Track]:
        """Load full Track objects (album + ordered artists) for the track
        rows matched by `where` (a clause over alias t)."""
        params = tuple(params)
        with self._lock:
            rows = self._conn.execute(
                "SELECT t.id, t.name, t.duration_ms, t.popularity, al.id, al.name, al.image_url "
                f"FROM track t LEFT JOIN album al ON al.id = t.album_id WHERE {where}",
                params,
            ).fetchall()
            artist_rows = self._conn.execute(
                "SELECT ta.track_id, ar.id, ar.name FROM track_artist ta "
                "JOIN artist ar ON ar.id = ta.artist_id "
                f"WHERE ta.track_id IN (SELECT t.id FROM track t WHERE {where}) "
                "ORDER BY ta.track_id, ta.position",
                params,
            ).fetchall()
        artists: dict[str, list[Artist]] = {}
        for track_id, artist_id, name in artist_rows:
            artists.setdefault(track_id, []).append(Artist(artist_id, name))
        return [
            Track(
                id=tid, name=name, duration_ms=duration, popularity=popularity,
                album=Album(al_id, al_name, al_img) if al_id else None,
                artists=tuple(artists.get(tid, ())),
            )
            for tid, name, duration, popularity, al_id, al_name, al_img in rows
        ]

    # ── settings (key/value, never wiped) ───────────────────────────────────

    def get_setting(self, key: str) -> Optional[str]:
        row = self._one("SELECT value FROM setting WHERE key = ?", (key,))
        return row[0] if row else None

    def set_setting(self, key: str, value: Optional[str]) -> None:
        """Store a setting; None deletes it."""
        with self._transaction() as conn:
            if value is None:
                conn.execute("DELETE FROM setting WHERE key = ?", (key,))
            else:
                conn.execute("INSERT OR REPLACE INTO setting (key, value) VALUES (?, ?)", (key, value))

    # ── tracks ──────────────────────────────────────────────────────────────

    def get_track(self, track_id: str) -> Optional[Track]:
        found = self._load_tracks("t.id = ?", (track_id,))
        return found[0] if found else None

    def save_tracks(self, tracks: Iterable[Track]) -> None:
        with self._transaction() as conn:
            self._upsert_tracks(conn, tracks)

    def prune_orphans(self) -> None:
        """Delete tracks no playlist references, then albums/artists no
        track references."""
        with self._transaction() as conn:
            conn.execute("DELETE FROM track WHERE id NOT IN (SELECT track_id FROM playlist_track)")
            conn.execute("DELETE FROM album WHERE id NOT IN (SELECT album_id FROM track WHERE album_id IS NOT NULL)")
            conn.execute("DELETE FROM artist WHERE id NOT IN (SELECT artist_id FROM track_artist)")

    # ── playlists ───────────────────────────────────────────────────────────

    def get_playlist(self, playlist_id: str) -> Optional[Playlist]:
        row = self._one(f"SELECT {_PLAYLIST_SELECT} FROM playlist p WHERE p.id = ?", (playlist_id,))
        return _playlist(row) if row else None

    def list_playlists(self) -> list[Playlist]:
        return [_playlist(r) for r in self._all(f"SELECT {_PLAYLIST_SELECT} FROM playlist p ORDER BY p.name COLLATE NOCASE")]

    def playlist_track_ids(self, playlist_id: str) -> list[str]:
        return [r[0] for r in self._all("SELECT track_id FROM playlist_track WHERE playlist_id = ? ORDER BY rowid",
                                          (playlist_id,))]

    def playlist_tracks(self, playlist_id: str) -> list[Track]:
        return self._load_tracks(
            "t.id IN (SELECT track_id FROM playlist_track WHERE playlist_id = ?)", (playlist_id,)
        )

    def track_counts(self) -> dict[str, int]:
        return dict(self._all("SELECT playlist_id, COUNT(*) FROM playlist_track GROUP BY playlist_id"))

    def set_playlist_visible(self, playlist_id: str, visible: bool) -> None:
        with self._transaction() as conn:
            if visible:
                conn.execute("DELETE FROM hidden_playlist WHERE playlist_id = ?", (playlist_id,))
            else:
                conn.execute("INSERT OR IGNORE INTO hidden_playlist (playlist_id) VALUES (?)", (playlist_id,))

    def playlist_has_track(self, playlist_id: str, track_id: str) -> bool:
        return self._one(
            "SELECT 1 FROM playlist_track WHERE playlist_id = ? AND track_id = ?", (playlist_id, track_id)
        ) is not None

    def playlists_containing(self, track_id: str) -> list[Playlist]:
        return [_playlist(r) for r in self._all(
            f"SELECT {_PLAYLIST_SELECT} FROM playlist p JOIN playlist_track pt ON pt.playlist_id = p.id "
            "WHERE pt.track_id = ? ORDER BY p.name COLLATE NOCASE",
            (track_id,),
        )]

    def replace_playlist(self, playlist: Playlist, tracks: Iterable[Track]) -> None:
        """Store a playlist and make its track list exactly `tracks`."""
        tracks = list(tracks)
        with self._transaction() as conn:
            conn.execute(
                f"INSERT INTO playlist ({_PLAYLIST_COLS}) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET name=excluded.name, owner_id=excluded.owner_id, "
                "snapshot_id=excluded.snapshot_id, image_url=excluded.image_url",
                (playlist.id, playlist.name, playlist.owner_id, playlist.snapshot_id, playlist.image_url),
            )
            self._upsert_tracks(conn, tracks)
            conn.execute("DELETE FROM playlist_track WHERE playlist_id = ?", (playlist.id,))
            conn.executemany(
                "INSERT OR IGNORE INTO playlist_track (playlist_id, track_id) VALUES (?, ?)",
                [(playlist.id, t.id) for t in tracks],
            )

    def add_to_playlist(self, playlist_id: str, track: Track) -> None:
        """Record a local edit. The snapshot is cleared so the next sync
        re-reads this playlist instead of trusting our partial view."""
        with self._transaction() as conn:
            self._upsert_tracks(conn, [track])
            conn.execute(
                "INSERT OR IGNORE INTO playlist_track (playlist_id, track_id) VALUES (?, ?)",
                (playlist_id, track.id),
            )
            conn.execute("UPDATE playlist SET snapshot_id = NULL WHERE id = ?", (playlist_id,))

    def remove_from_playlist(self, playlist_id: str, track_id: str) -> None:
        with self._transaction() as conn:
            conn.execute(
                "DELETE FROM playlist_track WHERE playlist_id = ? AND track_id = ?", (playlist_id, track_id)
            )
            conn.execute("UPDATE playlist SET snapshot_id = NULL WHERE id = ?", (playlist_id,))

    def delete_playlists_except(self, keep_ids: Iterable[str]) -> int:
        """Drop playlists that are gone remotely (their links cascade)."""
        keep = set(keep_ids)
        with self._transaction() as conn:
            stale = [(r[0],) for r in conn.execute("SELECT id FROM playlist") if r[0] not in keep]
            conn.executemany("DELETE FROM playlist WHERE id = ?", stale)
            return len(stale)

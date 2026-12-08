from __future__ import annotations

import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, Iterator, Optional

from app.db.models import Album, Artist, Playlist, Track
from app.db import schema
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


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# Two records of one play (export and "recently played" stamp it a few
# seconds apart) count once.
PLAY_MATCH_SECONDS = 90


@dataclass(frozen=True)
class LibraryEntry:
    """A song of a playlist or of Liked Songs, with its listening stats."""
    track: Track
    added_at: Optional[str]     # ISO; None: unknown
    last_played: Optional[int]  # unix seconds; None: no play in the history
    plays: int


@dataclass(frozen=True)
class HistorySummary:
    plays: int
    tracks: int
    first: Optional[int]  # unix seconds
    last: Optional[int]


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
            # The file is corrupt, not a database, or can't be migrated: move
            # it aside (never delete: it may hold listening history) and start
            # over (setup runs again, the next sync refills the cache).
            aside = f"{path}.broken-{int(time.time())}"
            log(Code.DATABASE_RECREATED, "warning", error=str(e), backup=aside)
            for suffix in ("", "-wal", "-shm", "-journal"):
                try:
                    os.replace(path + suffix, aside + suffix)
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
            current = schema.version(conn)
            if current < schema.LATEST and not schema.is_empty(conn):
                # A copy of the file as it was, in case a migration goes wrong.
                with sqlite3.connect(f"{path}.bak-v{current}") as backup:
                    conn.backup(backup)
                backup.close()
            schema.migrate(conn)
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
            "INSERT INTO album (id, name, image_url, release_date) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, image_url=excluded.image_url, "
            "release_date=COALESCE(excluded.release_date, album.release_date)",
            [(a.id, a.name, a.image_url, a.release_date) for a in albums.values()],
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
            conn.execute("DELETE FROM track WHERE id NOT IN (SELECT track_id FROM playlist_track) "
                         "AND id NOT IN (SELECT track_id FROM liked_track)")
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

    def replace_playlist(self, playlist: Playlist, tracks: Iterable[Track],
                         added: Optional[dict[str, str]] = None) -> None:
        """Store a playlist and make its track list exactly `tracks`
        (`added`: track id -> ISO time it was added)."""
        tracks = list(tracks)
        added = added or {}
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
                "INSERT OR IGNORE INTO playlist_track (playlist_id, track_id, added_at) VALUES (?, ?, ?)",
                [(playlist.id, t.id, added.get(t.id)) for t in tracks],
            )

    def add_to_playlist(self, playlist_id: str, track: Track) -> None:
        """Record a local edit. The snapshot is cleared so the next sync
        re-reads this playlist instead of trusting our partial view."""
        with self._transaction() as conn:
            self._upsert_tracks(conn, [track])
            conn.execute(
                "INSERT OR IGNORE INTO playlist_track (playlist_id, track_id, added_at) VALUES (?, ?, ?)",
                (playlist_id, track.id, now_iso()),
            )
            conn.execute("UPDATE playlist SET snapshot_id = NULL WHERE id = ?", (playlist_id,))

    def remove_from_playlist(self, playlist_id: str, track_id: str) -> None:
        with self._transaction() as conn:
            conn.execute(
                "DELETE FROM playlist_track WHERE playlist_id = ? AND track_id = ?", (playlist_id, track_id)
            )
            conn.execute("UPDATE playlist SET snapshot_id = NULL WHERE id = ?", (playlist_id,))

    def delete_playlist(self, playlist_id: str) -> None:
        with self._transaction() as conn:
            conn.execute("DELETE FROM playlist WHERE id = ?", (playlist_id,))
            conn.execute("DELETE FROM hidden_playlist WHERE playlist_id = ?", (playlist_id,))

    def delete_playlists_except(self, keep_ids: Iterable[str]) -> int:
        """Drop playlists that are gone remotely (their links cascade)."""
        keep = set(keep_ids)
        with self._transaction() as conn:
            stale = [(r[0],) for r in conn.execute("SELECT id FROM playlist") if r[0] not in keep]
            conn.executemany("DELETE FROM playlist WHERE id = ?", stale)
            return len(stale)

    # ── Liked Songs ─────────────────────────────────────────────────────────

    def replace_liked(self, items: Iterable[tuple[str, Track]]) -> None:
        """Make Liked Songs exactly `items` ((ISO added_at, track))."""
        items = list(items)
        with self._transaction() as conn:
            self._upsert_tracks(conn, [t for _, t in items])
            conn.execute("DELETE FROM liked_track")
            conn.executemany("INSERT OR IGNORE INTO liked_track (track_id, added_at) VALUES (?, ?)",
                             [(t.id, added_at) for added_at, t in items])

    def liked(self) -> list[tuple[str, str]]:
        """(ISO added_at, track id), newest first."""
        return [(r[0], r[1]) for r in self._all("SELECT added_at, track_id FROM liked_track ORDER BY added_at DESC")]

    def liked_songs(self) -> list[tuple[str, str, str, str, Optional[int]]]:
        """(added_at, track id, main artist, release date, last played) of every liked song."""
        return [(r[0], r[1], r[2] or "", r[3] or "", r[4]) for r in self._all(
            "SELECT lt.added_at, lt.track_id, ar.name, al.release_date, "
            "(SELECT MAX(p.played_at) FROM play p WHERE p.track_id = lt.track_id) "
            "FROM liked_track lt LEFT JOIN track t ON t.id = lt.track_id "
            "LEFT JOIN track_artist ta ON ta.track_id = lt.track_id AND ta.position = 0 "
            "LEFT JOIN artist ar ON ar.id = ta.artist_id LEFT JOIN album al ON al.id = t.album_id")]

    def liked_count(self) -> int:
        return self._one("SELECT COUNT(*) FROM liked_track")[0]

    def set_liked_local(self, track: Track, liked: bool) -> None:
        """Record a like/unlike made from the app (the next sync confirms it)."""
        with self._transaction() as conn:
            if liked:
                self._upsert_tracks(conn, [track])
                conn.execute("INSERT OR IGNORE INTO liked_track (track_id, added_at) VALUES (?, ?)",
                             (track.id, now_iso()))
            else:
                conn.execute("DELETE FROM liked_track WHERE track_id = ?", (track.id,))

    def unlike_local(self, track_ids: Iterable[str]) -> None:
        with self._transaction() as conn:
            conn.executemany("DELETE FROM liked_track WHERE track_id = ?", [(t,) for t in track_ids])

    def get_cache_state(self, key: str) -> Optional[str]:
        row = self._one("SELECT value FROM cache_state WHERE key = ?", (key,))
        return row[0] if row else None

    def set_cache_state(self, key: str, value: str) -> None:
        with self._transaction() as conn:
            conn.execute("INSERT OR REPLACE INTO cache_state (key, value) VALUES (?, ?)", (key, value))

    # ── listening history ───────────────────────────────────────────────────

    def add_plays(self, plays: Iterable[tuple[str, int, Optional[int]]]) -> int:
        """Store plays ((track id, unix seconds, ms played or None)), skipping
        any already recorded within PLAY_MATCH_SECONDS. Returns how many were new."""
        added = 0
        with self._transaction() as conn:
            for track_id, played_at, ms_played in plays:
                if conn.execute(
                    "SELECT 1 FROM play WHERE track_id = ? AND played_at BETWEEN ? AND ?",
                    (track_id, played_at - PLAY_MATCH_SECONDS, played_at + PLAY_MATCH_SECONDS),
                ).fetchone():
                    continue
                conn.execute("INSERT INTO play (track_id, played_at, ms_played) VALUES (?, ?, ?)",
                             (track_id, played_at, ms_played))
                added += 1
        return added

    def history_summary(self) -> HistorySummary:
        plays, tracks, first, last = self._one(
            "SELECT COUNT(*), COUNT(DISTINCT track_id), MIN(played_at), MAX(played_at) FROM play")
        return HistorySummary(plays, tracks, first, last)

    def clear_history(self) -> None:
        with self._transaction() as conn:
            conn.execute("DELETE FROM play")

    def library(self, playlist_id: Optional[str]) -> list[LibraryEntry]:
        """The songs of a playlist (None: of Liked Songs) with when each was
        added, last played and how often."""
        if playlist_id is None:
            source, params = "SELECT track_id, added_at FROM liked_track", ()
        else:
            source, params = "SELECT track_id, added_at FROM playlist_track WHERE playlist_id = ?", (playlist_id,)
        tracks = {t.id: t for t in self._load_tracks(f"t.id IN (SELECT track_id FROM ({source}))", params)}
        rows = self._all(
            f"SELECT s.track_id, s.added_at, MAX(p.played_at), COUNT(p.played_at) FROM ({source}) s "
            "LEFT JOIN play p ON p.track_id = s.track_id GROUP BY s.track_id",
            params,
        )
        return [LibraryEntry(tracks[tid], added_at, last, count)
                for tid, added_at, last, count in rows if tid in tracks]

    def track_lookup(self) -> dict[tuple[str, str], str]:
        """(lowercase song name, lowercase main artist) -> track id, for
        history files that name songs instead of giving their id."""
        rows = self._all(
            "SELECT t.name, ar.name, t.id FROM track t JOIN track_artist ta ON ta.track_id = t.id AND ta.position = 0 "
            "JOIN artist ar ON ar.id = ta.artist_id")
        return {(name.lower(), artist.lower()): tid for name, artist, tid in rows}

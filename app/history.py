"""Listening history: when each song was last played, and how often.

Spotify's Web API gives only the last 50 plays, so the history comes from:
* the user's data export (spotify.com > Account > Privacy > Download your
  data), imported once: the "Extended streaming history" (every play, with
  song ids) or the basic "Account data" (one year, song names only: matched
  to songs of the user's library);
* "recently played", read every RECORD_INTERVAL while the app runs.
Only plays of MIN_PLAY_MS or more are kept, like Spotify's own stats. Nothing
else from the export (devices, IP addresses, ...) is read or stored.
"""
from __future__ import annotations

import json
import threading
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional

from app.db import Database
from app.spotify_api import SpotifyApi

MIN_PLAY_MS = 30_000
RECORD_INTERVAL = 20 * 60  # 50 plays cover ~2.5 h of listening: no gaps
MAX_FILE_BYTES = 512 * 1024 * 1024  # a history file is a few MB: skip anything absurd


@dataclass
class ImportResult:
    files: int = 0       # history files read
    plays: int = 0       # plays of 30 s or more found
    added: int = 0       # new to the history
    short: int = 0       # shorter plays, skipped
    unmatched: int = 0   # songs named (basic export) that aren't in the library
    first: Optional[int] = None  # unix seconds of the oldest / newest play
    last: Optional[int] = None


def _seconds(text: str) -> int:
    """ISO ('2021-03-01T12:34:56Z', with or without ms) or the basic export's
    '2021-03-01 12:34' (UTC) -> unix seconds."""
    text = text.strip().replace("Z", "+00:00")
    if "T" not in text:
        text = text.replace(" ", "T") + "+00:00"
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return int(moment.timestamp())


def _is_history_name(name: str) -> bool:
    """Streaming_History_Audio_*.json, StreamingHistory*.json, endsong_*.json: other
    files of an export (e.g. the 1 GB technical logs) are never opened."""
    name = name.lower()
    return name.endswith(".json") and any(k in name for k in ("streaminghistory", "streaming_history", "endsong"))


def _json_files(path: Path) -> Iterator[tuple[str, bytes]]:
    """(name, content) of every history .json in a zip, a folder (recursively) or a file."""
    if path.is_dir():
        for file in sorted(path.rglob("*.json")):
            if _is_history_name(file.name) and file.stat().st_size <= MAX_FILE_BYTES:
                yield file.name, file.read_bytes()
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:  # read in memory, never extracted
            for info in archive.infolist():
                if _is_history_name(Path(info.filename).name) and info.file_size <= MAX_FILE_BYTES:
                    yield Path(info.filename).name, archive.read(info)
    elif path.suffix.lower() == ".json":
        yield path.name, path.read_bytes()


def _entries(path: Path, result: ImportResult) -> Iterator[dict[str, Any]]:
    for name, content in _json_files(path):
        try:
            data = json.loads(content)
        except (ValueError, UnicodeDecodeError):
            continue
        if not (isinstance(data, list) and data and isinstance(data[0], dict)):
            continue
        first = data[0]
        if not ({"ts", "ms_played"} <= first.keys() or {"endTime", "msPlayed"} <= first.keys()):
            continue  # another file of the export (playlists, account, ...)
        result.files += 1
        yield from (e for e in data if isinstance(e, dict))


def read_export(path: Path, lookup: dict[tuple[str, str], str], result: ImportResult) -> list[tuple[str, int, int]]:
    """Plays (track id, unix seconds, ms played) from a data export."""
    plays = []
    for e in _entries(path, result):
        try:
            if "ts" in e:  # extended history
                uri = e.get("spotify_track_uri") or ""
                if not uri.startswith("spotify:track:"):
                    continue  # podcast, video, audiobook
                track_id, when, ms = uri.rsplit(":", 1)[1], _seconds(e["ts"]), int(e.get("ms_played") or 0)
            else:  # basic account data
                if not e.get("trackName"):
                    continue
                ms = int(e.get("msPlayed") or 0)
                if ms < MIN_PLAY_MS:
                    result.short += 1
                    continue
                track_id = lookup.get((e["trackName"].lower(), (e.get("artistName") or "").lower()))
                if not track_id:
                    result.unmatched += 1
                    continue
                when = _seconds(e["endTime"])
        except (KeyError, ValueError, TypeError):
            continue
        if ms < MIN_PLAY_MS:
            result.short += 1
            continue
        plays.append((track_id, when, ms))
    return plays


def import_export(db: Database, path: Path) -> ImportResult:
    result = ImportResult()
    plays = read_export(path, db.track_lookup(), result)
    result.plays = len(plays)
    if plays:
        result.first, result.last = min(p[1] for p in plays), max(p[1] for p in plays)
    result.added = db.add_plays(sorted(plays, key=lambda p: p[1]))
    return result


def recent_plays(items: Iterable[tuple[str, dict[str, Any]]]) -> list[tuple[str, int, None]]:
    return [(raw["id"], _seconds(played_at), None) for played_at, raw in items
            if raw.get("id") and raw.get("type", "track") == "track"]


class HistoryRecorder:
    """Reads "recently played" now and every RECORD_INTERVAL (background)."""

    def __init__(self, api: SpotifyApi, db: Database) -> None:
        self.api = api
        self.db = db
        self._stop = threading.Event()
        self.last_error: Optional[str] = None

    def record(self) -> int:
        added = self.db.add_plays(recent_plays(self.api.recently_played()))
        self.last_error = None
        return added

    def start(self) -> None:
        def loop() -> None:
            while not self._stop.is_set():
                try:
                    self.record()
                except Exception as e:  # offline, token without the scope yet, ...
                    self.last_error = str(e)
                self._stop.wait(RECORD_INTERVAL)

        threading.Thread(target=loop, name="history", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

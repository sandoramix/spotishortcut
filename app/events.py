"""App-wide activity log.

Every user-visible event goes through `log()`: it is printed (in English) for
the terminal and kept in a small buffer the GUI polls, as a translatable
message code + parameters.
"""
from __future__ import annotations

import itertools
import threading
import time
from collections import deque
from typing import Literal

from pydantic import BaseModel

from app.messages import Code, Message, Param

Level = Literal["info", "success", "warning", "error"]


class ActivityEvent(BaseModel):
    id: int
    time: float
    level: Level
    message: Message


_entries: deque[ActivityEvent] = deque(maxlen=200)
_ids = itertools.count(1)
_lock = threading.Lock()


def log(code: Code, level: Level = "info", **params: Param) -> None:
    msg = Message(code=code, params=params)
    with _lock:
        _entries.append(ActivityEvent(id=next(_ids), time=time.time(), level=level, message=msg))
    _echo(f"[{level.upper()}] {msg.english()}")


def _echo(line: str) -> None:
    """Print for the terminal. Never fails: a console that can't show some
    characters (song titles with emoji on a Windows code page) or no console
    at all must not break the action being logged."""
    try:
        print(line, flush=True)
    except (UnicodeError, OSError, ValueError):
        try:
            print(line.encode("ascii", "backslashreplace").decode("ascii"), flush=True)
        except (OSError, ValueError):
            pass


def last_id() -> int:
    """Id of the newest entry (0 if none): pass it to since() later."""
    with _lock:
        return _entries[-1].id if _entries else 0


def since(last_id: int) -> list[ActivityEvent]:
    """Entries newer than `last_id` (0 for all buffered ones)."""
    with _lock:
        return [e for e in _entries if e.id > last_id]

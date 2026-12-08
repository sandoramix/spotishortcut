"""Sort a playlist on Spotify itself, by chosen criteria.

Songs are moved with Spotify's reorder call, never removed and re-added, so
every song keeps its "added" date. The fewest moves are made: the longest
run of songs already in the right relative order stays put (a longest
increasing subsequence), the others are moved next to their new neighbour,
neighbouring ones together in one call.

The order is read fresh from Spotify first (the local cache may be behind),
and the order before sorting is kept so the sort can be undone.
"""
from __future__ import annotations

import random
from bisect import bisect_left
from dataclasses import dataclass
from typing import Any, Callable, Optional

# Criteria keys, as the UI sends them.
KEYS = ("title", "artist", "album", "release", "added", "last_played", "plays", "length", "shuffle")


@dataclass
class Item:
    """One position of a playlist."""
    uri: Optional[str]  # None: an unavailable song Spotify shows without data
    track_id: Optional[str]
    title: str
    artist: str
    album: str
    release: str  # "2019-05-03" / "2019"; "" unknown
    added: str    # ISO; "" unknown
    length: int   # ms
    last_played: Optional[int] = None  # unix seconds, from the listening history
    plays: int = 0


@dataclass
class Move:
    """Spotify's reorder: take `length` items from `start` and put them
    before position `before` (positions as they were before the move)."""
    start: int
    length: int
    before: int


def item_from_api(entry: dict[str, Any]) -> Item:
    track = entry.get("item") or entry.get("track") or {}
    album = track.get("album") or {}
    artists = track.get("artists") or []
    return Item(
        uri=track.get("uri"),
        track_id=track.get("id"),
        title=track.get("name") or "",
        artist=(artists[0].get("name") if artists else "") or "",
        album=album.get("name") or "",
        release=album.get("release_date") or "",
        added=entry.get("added_at") or "",
        length=int(track.get("duration_ms") or 0),
    )


def _value(item: Item, key: str) -> Any:
    """The sort value, or None when unknown (those always go last)."""
    if key in ("title", "artist", "album"):
        text = getattr(item, key).casefold().strip()
        return text or None
    if key == "release":
        return item.release or None
    if key == "added":
        return item.added or None
    if key == "last_played":
        return item.last_played or 0  # never played = played longest ago (as in the app's table)
    if key == "plays":
        return item.plays
    if key == "length":
        return item.length or None
    raise ValueError(f"unknown sort key: {key}")


def sorted_order(items: list[Item], criteria: list[tuple[str, bool]], seed: Optional[int] = None) -> list[int]:
    """Positions of `items` in their new order. `criteria`: (key, descending),
    most important first. Ties keep the current order; unknown values go last."""
    order = list(range(len(items)))
    if any(key == "shuffle" for key, _ in criteria):
        random.Random(seed).shuffle(order)
        return order
    # Least important first: Python's sort is stable, so earlier keys win.
    for key, descending in reversed(criteria):
        known = [i for i in order if _value(items[i], key) is not None]
        unknown = [i for i in order if _value(items[i], key) is None]
        known.sort(key=lambda i: _value(items[i], key), reverse=descending)
        order = known + unknown
    return order


def _longest_increasing(values: list[int]) -> set[int]:
    """Indexes (into `values`) of one longest strictly increasing subsequence."""
    tails: list[int] = []      # smallest tail value of a run of each length
    tail_at: list[int] = []    # index of that tail
    parent = [-1] * len(values)
    for i, v in enumerate(values):
        k = bisect_left(tails, v)
        if k == len(tails):
            tails.append(v)
            tail_at.append(i)
        else:
            tails[k] = v
            tail_at[k] = i
        parent[i] = tail_at[k - 1] if k else -1
    keep: set[int] = set()
    i = tail_at[-1] if tail_at else -1
    while i != -1:
        keep.add(i)
        i = parent[i]
    return keep


def plan_moves(target: list[int]) -> list[Move]:
    """Moves that turn the order 0..n-1 into `target` (a permutation)."""
    current = list(range(len(target)))
    rank = {item: r for r, item in enumerate(target)}
    placed = {current[i] for i in _longest_increasing([rank[x] for x in current])}
    moves: list[Move] = []
    r = 0
    while r < len(target):
        item = target[r]
        if item in placed:
            r += 1
            continue
        start = current.index(item)
        # Take along the following songs that also go right after it.
        length = 1
        while (r + length < len(target) and start + length < len(current)
               and target[r + length] not in placed and current[start + length] == target[r + length]):
            length += 1
        before = current.index(target[r - 1]) + 1 if r else 0
        moves.append(Move(start=start, length=length, before=before))
        block = current[start:start + length]
        del current[start:start + length]
        at = before if before <= start else before - length
        current[at:at] = block
        placed.update(block)
        r += length
    return moves


def apply_moves(order: list[Any], moves: list[Move]) -> list[Any]:
    """`order` after the moves, as Spotify would apply them (for checks)."""
    result = list(order)
    for m in moves:
        block = result[m.start:m.start + m.length]
        del result[m.start:m.start + m.length]
        at = m.before if m.before <= m.start else m.before - m.length
        result[at:at] = block
    return result


def order_matching(items: list[Item], uris: list[Optional[str]]) -> list[int]:
    """Positions of `items` arranged like the uri list `uris` (an earlier
    order, for undo). Repeated songs are matched in turn; songs not in
    `uris` keep their place after the others."""
    by_uri: dict[Optional[str], list[int]] = {}
    for i, item in enumerate(items):
        by_uri.setdefault(item.uri, []).append(i)
    order: list[int] = []
    for uri in uris:
        if by_uri.get(uri):
            order.append(by_uri[uri].pop(0))
    taken = set(order)
    return order + [i for i in range(len(items)) if i not in taken]


def run(fetch: Callable[[], tuple[str, list[Item]]],
        reorder: Callable[[Move, str], str],
        choose: Callable[[list[Item]], list[int]],
        on_progress: Optional[Callable[[int, int], None]] = None) -> tuple[list[Optional[str]], int]:
    """Read the playlist, pick the new order with `choose`, make the moves.
    Returns (the uris in the order before, number of moves made)."""
    snapshot, items = fetch()
    before = [item.uri for item in items]
    moves = plan_moves(choose(items))
    for done, move in enumerate(moves):
        snapshot = reorder(move, snapshot)
        if on_progress:
            on_progress(done + 1, len(moves))
    return before, len(moves)

"""Playlists made from Liked Songs, split by one property of each song.

Ways to split:
  date       when the song was liked: per week, month, season, quarter,
             half year, year or decade
  artist     the song's main artist
  release    when the song came out: per year or decade
  listening  how long ago it was last played (needs the listening history)
  count      fixed-size parts, in the order the songs were liked

A name template names the playlists, e.g. "{year} - {season}" ->
"2024 - Winter". Songs whose values render to the same name share a
playlist, so "{season}" alone collects every winter in one playlist.
Filters: a liked-date range, and a minimum number of songs per playlist
(smaller groups are left out).

Seasons are meteorological (northern hemisphere: Dec-Feb winter, Mar-May
spring, ...). December counts toward the next year's winter, so a winter is
one unbroken stretch: Dec 2023 - Feb 2024 is "2024 - Winter".
"""
from __future__ import annotations

import calendar
import string
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, Literal, Optional, Union

from app.messages import AppError, Code

Split = Literal["date", "artist", "release", "listening", "count"]
Period = Literal["week", "month", "season", "quarter", "half", "year", "decade"]
Hemisphere = Literal["north", "south"]

DEFAULT_TEMPLATE = "{year} - {season}"
MAX_NAME = 100
UNKNOWN_ARTIST = "Unknown artist"

SEASONS = {  # month -> season, northern hemisphere
    12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring", 5: "Spring",
    6: "Summer", 7: "Summer", 8: "Summer", 9: "Autumn", 10: "Autumn", 11: "Autumn",
}
SOUTH = {"Winter": "Summer", "Summer": "Winter", "Spring": "Autumn", "Autumn": "Spring"}

# Listening buckets, in order: (name, last played at most this many days ago).
LISTENED = (("Played lately", 90), ("Not played in 3+ months", 365), ("Not played in a year+", None))
NEVER_PLAYED = "Never played"
DAY = 86400

# Placeholders each period offers (for splits by date).
TOKENS: dict[str, tuple[str, ...]] = {
    "week": ("year", "week", "month", "month_name"),
    "month": ("year", "month", "month_name"),
    "season": ("year", "season"),
    "quarter": ("year", "quarter"),
    "half": ("year", "half"),
    "year": ("year",),
    "decade": ("decade",),
}


@dataclass
class LikedSong:
    added_at: str  # ISO
    track_id: str
    artist: str = ""                   # main artist
    release: str = ""                  # "2019-05-03" / "2019-05" / "2019"; "" unknown
    last_played: Optional[int] = None  # unix seconds


@dataclass
class SplitOptions:
    template: str = DEFAULT_TEMPLATE
    split: Split = "date"
    period: Period = "season"       # date: any; release: year or decade
    hemisphere: Hemisphere = "north"
    min_songs: int = 1              # smaller groups are left out
    liked_from: Optional[str] = None  # "YYYY-MM-DD", inclusive
    liked_to: Optional[str] = None
    part_size: int = 100            # count: songs per part


def parse_added_at(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def tokens_for(when: datetime, period: Period, hemisphere: Hemisphere = "north") -> dict[str, str]:
    """Placeholder values of a date, for the period's grouping."""
    values = {"year": str(when.year)}
    if period == "week":
        iso_year, week, _ = when.isocalendar()
        values.update(year=str(iso_year), week=f"W{week:02d}", month=f"{when.month:02d}",
                      month_name=calendar.month_name[when.month])
    elif period == "quarter":
        values["quarter"] = f"Q{(when.month - 1) // 3 + 1}"
    elif period == "half":
        values["half"] = "H1" if when.month <= 6 else "H2"
    elif period == "season":
        season = SEASONS[when.month]
        values["season"] = SOUTH[season] if hemisphere == "south" else season
        if when.month == 12:  # belongs to the winter (south: summer) that ends next year
            values["year"] = str(when.year + 1)
    elif period == "month":
        values["month"] = f"{when.month:02d}"
        values["month_name"] = calendar.month_name[when.month]
    elif period == "decade":
        values = {"decade": f"{when.year // 10 * 10}s"}
    return values


def allowed_tokens(options: SplitOptions) -> tuple[str, ...]:
    if options.split == "date":
        return TOKENS[options.period]
    if options.split == "release":
        return ("decade",) if options.period == "decade" else ("year", "decade")
    return {"artist": ("artist",), "listening": ("listened",), "count": ("part", "parts")}[options.split]


def check_template(template: str, period_or_options: Union[Period, SplitOptions]) -> None:
    """AppError unless the template renders a usable name for this split."""
    options = period_or_options if isinstance(period_or_options, SplitOptions) \
        else SplitOptions(template=template, period=period_or_options)
    if not template.strip():
        raise AppError(Code.TEMPLATE_EMPTY)
    try:
        fields = [f for _, f, _, _ in string.Formatter().parse(template) if f is not None]
    except ValueError:
        raise AppError(Code.TEMPLATE_INVALID)
    allowed = allowed_tokens(options)
    for name in fields:
        if name not in allowed:
            raise AppError(Code.TEMPLATE_UNKNOWN_TOKEN, token=f"{{{name}}}",
                           allowed=[f"{{{t}}}" for t in allowed])


def render(template: str, values: dict[str, str]) -> str:
    return template.format_map(values).strip()[:MAX_NAME]


@dataclass
class Group:
    name: str
    track_ids: list[str] = field(default_factory=list)  # oldest like first
    first_added: str = ""
    last_added: str = ""
    order: tuple = ()  # how groups are listed (smallest first)


def _listened(last_played: Optional[int], now: float) -> tuple[int, str]:
    if last_played is None:
        return len(LISTENED), NEVER_PLAYED
    days = (now - last_played) / DAY
    for i, (name, within) in enumerate(LISTENED):
        if within is None or days <= within:
            return i, name
    return len(LISTENED) - 1, LISTENED[-1][0]


def _values(song: LikedSong, options: SplitOptions, now: float) -> Optional[tuple[dict[str, str], tuple]]:
    """(placeholder values, group order key) of a song; None: it has no value here."""
    if options.split == "date":
        return tokens_for(parse_added_at(song.added_at), options.period, options.hemisphere), ()
    if options.split == "artist":
        return {"artist": song.artist or UNKNOWN_ARTIST}, ()
    if options.split == "release":
        if not song.release[:4].isdigit():
            return None  # unknown release date
        year = int(song.release[:4])
        decade = year // 10 * 10
        return {"year": str(year), "decade": f"{decade}s"}, (-(decade if options.period == "decade" else year),)
    if options.split == "listening":
        rank, name = _listened(song.last_played, now)
        return {"listened": name}, (rank,)
    raise ValueError(options.split)


def _in_range(song: LikedSong, options: SplitOptions) -> bool:
    day = song.added_at[:10]
    return (not options.liked_from or day >= options.liked_from) and (not options.liked_to or day <= options.liked_to)


def split_liked(songs: Iterable[LikedSong], options: SplitOptions, now: Optional[float] = None) -> list[Group]:
    """The playlists the options make, in display order."""
    check_template(options.template, options)
    now = time.time() if now is None else now
    chosen = sorted((s for s in songs if _in_range(s, options)), key=lambda s: (s.added_at, s.track_id))
    groups: dict[str, Group] = {}

    def put(name: str, song: LikedSong, order: tuple) -> None:
        group = groups.setdefault(name, Group(name, first_added=song.added_at, order=order))
        if song.track_id not in group.track_ids:
            group.track_ids.append(song.track_id)
        group.last_added = song.added_at

    if options.split == "count":
        size = max(1, options.part_size)
        by_id = {s.track_id: s for s in chosen}
        unique = list(by_id)  # oldest like first (dicts keep insertion order)
        parts = max(1, -(-len(unique) // size))
        for i, track_id in enumerate(unique):
            part = i // size + 1
            put(render(options.template, {"part": str(part), "parts": str(parts)}), by_id[track_id], (part,))
    else:
        for song in chosen:
            found = _values(song, options, now)
            if found is not None:
                put(render(options.template, found[0]), song, found[1])

    result = [g for g in groups.values() if len(g.track_ids) >= max(1, options.min_songs)]
    if options.split == "date":
        return sorted(result, key=lambda g: g.last_added, reverse=True)  # newest first
    if options.split == "artist":
        return sorted(result, key=lambda g: (-len(g.track_ids), g.name.casefold()))  # biggest first
    return sorted(result, key=lambda g: (g.order, g.name))


def group_liked(liked: Iterable[Union[tuple[str, str], LikedSong]], template: Union[str, SplitOptions],
                period: Optional[Period] = None, hemisphere: Hemisphere = "north") -> list[Group]:
    """liked: songs, or (added_at, track_id) pairs. The older call shape of split_liked."""
    songs = [s if isinstance(s, LikedSong) else LikedSong(added_at=s[0], track_id=s[1]) for s in liked]
    options = template if isinstance(template, SplitOptions) \
        else SplitOptions(template=template, period=period or "season", hemisphere=hemisphere)
    return split_liked(songs, options)

"""Playlists made from Liked Songs, grouped by when each song was liked.

A name template decides the grouping: every liked song goes to the playlist
named by the template for its date, e.g. "{year} - {season}" -> "2024 - Winter".
Songs whose dates render to the same name share a playlist, so "{season}"
alone collects every winter in one playlist.

Seasons are meteorological (northern hemisphere: Dec-Feb winter, Mar-May
spring, ...). December counts toward the next year's winter, so a winter is
one unbroken stretch: Dec 2023 - Feb 2024 is "2024 - Winter".
"""
from __future__ import annotations

import calendar
import string
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, Literal

from app.messages import AppError, Code

Period = Literal["month", "season", "quarter", "year"]
Hemisphere = Literal["north", "south"]

DEFAULT_TEMPLATE = "{year} - {season}"
MAX_NAME = 100

SEASONS = {  # month -> season, northern hemisphere
    12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring", 5: "Spring",
    6: "Summer", 7: "Summer", 8: "Summer", 9: "Autumn", 10: "Autumn", 11: "Autumn",
}
SOUTH = {"Winter": "Summer", "Summer": "Winter", "Spring": "Autumn", "Autumn": "Spring"}

# Placeholders each grouping offers ({year} always).
TOKENS: dict[str, tuple[str, ...]] = {
    "year": ("year",),
    "quarter": ("year", "quarter"),
    "season": ("year", "season"),
    "month": ("year", "month", "month_name"),
}


def parse_added_at(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def tokens_for(when: datetime, period: Period, hemisphere: Hemisphere = "north") -> dict[str, str]:
    values = {"year": str(when.year)}
    if period == "quarter":
        values["quarter"] = f"Q{(when.month - 1) // 3 + 1}"
    elif period == "season":
        season = SEASONS[when.month]
        values["season"] = SOUTH[season] if hemisphere == "south" else season
        if when.month == 12:  # belongs to the winter (south: summer) that ends next year
            values["year"] = str(when.year + 1)
    elif period == "month":
        values["month"] = f"{when.month:02d}"
        values["month_name"] = calendar.month_name[when.month]
    return values


def check_template(template: str, period: Period) -> None:
    """AppError unless the template renders a usable name for this grouping."""
    if not template.strip():
        raise AppError(Code.TEMPLATE_EMPTY)
    try:
        fields = [f for _, f, _, _ in string.Formatter().parse(template) if f is not None]
    except ValueError:
        raise AppError(Code.TEMPLATE_INVALID)
    for name in fields:
        if name not in TOKENS[period]:
            raise AppError(Code.TEMPLATE_UNKNOWN_TOKEN, token=f"{{{name}}}",
                           allowed=[f"{{{t}}}" for t in TOKENS[period]])


def render(template: str, values: dict[str, str]) -> str:
    return template.format_map(values).strip()[:MAX_NAME]


@dataclass
class Group:
    name: str
    track_ids: list[str] = field(default_factory=list)  # oldest like first
    first_added: str = ""
    last_added: str = ""


def group_liked(liked: Iterable[tuple[str, str]], template: str, period: Period,
                hemisphere: Hemisphere = "north") -> list[Group]:
    """liked: (added_at, track_id) pairs. Returns groups, newest first."""
    check_template(template, period)
    groups: dict[str, Group] = {}
    seen: set[tuple[str, str]] = set()
    for added_at, track_id in sorted(liked):
        name = render(template, tokens_for(parse_added_at(added_at), period, hemisphere))
        group = groups.setdefault(name, Group(name, first_added=added_at))
        if (name, track_id) not in seen:
            seen.add((name, track_id))
            group.track_ids.append(track_id)
        group.last_added = added_at
    return sorted(groups.values(), key=lambda g: g.last_added, reverse=True)

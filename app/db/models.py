"""Plain data models. Values stay atomic here (lists, ids, raw numbers):
formatting for display belongs to whoever shows them."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


def _first_image(obj: Optional[dict]) -> Optional[str]:
    images = (obj or {}).get("images") or []
    return images[0].get("url") if images else None


@dataclass(frozen=True)
class Artist:
    id: str
    name: str

    @classmethod
    def from_api(cls, obj: Optional[dict[str, Any]]) -> Optional["Artist"]:
        if not obj or not obj.get("id"):
            return None
        return cls(id=obj["id"], name=obj.get("name") or "")


@dataclass(frozen=True)
class Album:
    id: str
    name: str
    image_url: Optional[str] = None
    release_date: Optional[str] = None  # "2019-05-03" / "2019-05" / "2019"

    @classmethod
    def from_api(cls, obj: Optional[dict[str, Any]]) -> Optional["Album"]:
        if not obj or not obj.get("id"):
            return None
        return cls(id=obj["id"], name=obj.get("name") or "", image_url=_first_image(obj),
                   release_date=obj.get("release_date") or None)


@dataclass(frozen=True)
class Track:
    id: str
    name: str
    artists: tuple[Artist, ...] = ()
    album: Optional[Album] = None
    duration_ms: Optional[int] = None
    popularity: Optional[int] = None

    @classmethod
    def from_api(cls, obj: Optional[dict[str, Any]]) -> Optional["Track"]:
        """Build a Track from a Spotify track object.

        Returns None for things we can't store: missing items, local files
        (no id) and podcast episodes.
        """
        if not obj or not obj.get("id") or obj.get("type", "track") != "track":
            return None
        return cls(
            id=obj["id"],
            name=obj.get("name") or "",
            artists=tuple(a for a in map(Artist.from_api, obj.get("artists") or []) if a),
            album=Album.from_api(obj.get("album")),
            duration_ms=obj.get("duration_ms"),
            # Not every app/market gets popularity back anymore: keep it optional.
            popularity=obj.get("popularity"),
        )


@dataclass(frozen=True)
class Shortcut:
    action: str                       # an id from app.shortcuts.ACTIONS
    hotkey: str                       # canonical form, see app.shortcuts.normalize_hotkey
    playlist_id: Optional[str] = None  # for playlist actions only


@dataclass(frozen=True)
class Playlist:
    id: str
    name: str
    owner_id: str
    snapshot_id: Optional[str] = None
    image_url: Optional[str] = None
    visible: bool = True  # local preference, not from Spotify

    @classmethod
    def from_api(cls, obj: dict[str, Any]) -> "Playlist":
        return cls(
            id=obj["id"],
            name=obj.get("name") or "",
            owner_id=(obj.get("owner") or {}).get("id", ""),
            snapshot_id=obj.get("snapshot_id"),
            image_url=_first_image(obj),
        )

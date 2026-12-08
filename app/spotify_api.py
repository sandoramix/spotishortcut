"""Spotify Web API calls spotipy (2.25) still makes on removed paths.

In February 2026 Spotify replaced, for development-mode apps (the kind a
user creates for SpotiShortcut):
  POST /users/{id}/playlists        -> POST /me/playlists
  /playlists/{id}/tracks            -> /playlists/{id}/items
  PUT/DELETE /me/tracks, contains   -> PUT/DELETE /me/library, /me/library/contains
GET /me/tracks (liked songs, with added_at) is unchanged. Requests go through
spotipy's own session, so token refresh and 429 retries still apply.
"""
from __future__ import annotations

from typing import Any, Iterable, Iterator, Optional

from spotipy import Spotify

PLAYLIST_BATCH = 100  # max items per playlist add/remove request
LIBRARY_BATCH = 40  # max uris per library save/remove/contains request


def track_uri(track_id: str) -> str:
    return f"spotify:track:{track_id}"


def _chunks(items: list, size: int) -> Iterator[list]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _pages(session: Spotify, page: Optional[dict]) -> Iterator[dict[str, Any]]:
    while page:
        yield from page.get("items") or []
        page = session.next(page) if page.get("next") else None


class SpotifyApi:
    def __init__(self, session: Spotify) -> None:
        self.session = session

    # ── playlists ───────────────────────────────────────────────────────────

    def playlist_items(self, playlist_id: str) -> Iterator[dict[str, Any]]:
        """Raw track objects of a playlist (own or collaborative only)."""
        for item in _pages(self.session, self.session._get(f"playlists/{playlist_id}/items", limit=50)):
            track = item.get("item") or item.get("track")
            if track:
                yield track

    def add_to_playlist(self, playlist_id: str, track_ids: Iterable[str]) -> None:
        """Append tracks, in the given order."""
        for chunk in _chunks([track_uri(t) for t in track_ids], PLAYLIST_BATCH):
            self.session._post(f"playlists/{playlist_id}/items", payload={"uris": chunk})

    def remove_from_playlist(self, playlist_id: str, track_ids: Iterable[str]) -> None:
        """Remove every occurrence of the tracks."""
        for chunk in _chunks([{"uri": track_uri(t)} for t in track_ids], PLAYLIST_BATCH):
            self.session._delete(f"playlists/{playlist_id}/items", payload={"items": chunk})

    def create_playlist(self, name: str, description: str = "", public: bool = False) -> dict[str, Any]:
        return self.session._post("me/playlists", payload={"name": name, "description": description,
                                                            "public": public})

    # ── liked songs (library) ───────────────────────────────────────────────

    def liked_songs(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """(added_at ISO timestamp, raw track), newest first."""
        for item in _pages(self.session, self.session._get("me/tracks", limit=50)):
            track = item.get("track") or item.get("item")
            if track and item.get("added_at"):
                yield item["added_at"], track

    def liked_contains(self, track_ids: list[str]) -> list[bool]:
        result: list[bool] = []
        for chunk in _chunks([track_uri(t) for t in track_ids], LIBRARY_BATCH):
            result += [bool(x) for x in self.session._get("me/library/contains", uris=",".join(chunk))]
        return result

    def like(self, track_ids: Iterable[str]) -> None:
        for chunk in _chunks([track_uri(t) for t in track_ids], LIBRARY_BATCH):
            self.session._put("me/library", uris=",".join(chunk))

    def unlike(self, track_ids: Iterable[str]) -> None:
        for chunk in _chunks([track_uri(t) for t in track_ids], LIBRARY_BATCH):
            self.session._delete("me/library", uris=",".join(chunk))

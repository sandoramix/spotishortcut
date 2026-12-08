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

    def playlist_items(self, playlist_id: str) -> Iterator[tuple[Optional[str], dict[str, Any]]]:
        """(ISO added_at or None, raw track) of a playlist (own or collaborative only)."""
        for item in _pages(self.session, self.session._get(f"playlists/{playlist_id}/items", limit=50)):
            track = item.get("item") or item.get("track")
            if track:
                yield item.get("added_at"), track

    def add_to_playlist(self, playlist_id: str, track_ids: Iterable[str]) -> None:
        """Append tracks, in the given order."""
        for chunk in _chunks([track_uri(t) for t in track_ids], PLAYLIST_BATCH):
            self.session._post(f"playlists/{playlist_id}/items", payload={"uris": chunk})

    def remove_from_playlist(self, playlist_id: str, track_ids: Iterable[str]) -> None:
        """Remove every occurrence of the tracks."""
        for chunk in _chunks([{"uri": track_uri(t)} for t in track_ids], PLAYLIST_BATCH):
            self.session._delete(f"playlists/{playlist_id}/items", payload={"items": chunk})

    def playlist_order(self, playlist_id: str) -> tuple[str, list[dict[str, Any]]]:
        """(snapshot id, raw items in their current order), unavailable ones included."""
        snapshot = self.session._get(f"playlists/{playlist_id}", fields="snapshot_id")["snapshot_id"]
        items = list(_pages(self.session, self.session._get(f"playlists/{playlist_id}/items", limit=50)))
        return snapshot, items

    def reorder_playlist(self, playlist_id: str, start: int, length: int, before: int, snapshot_id: str) -> str:
        """Move `length` items from `start` to before `before`; returns the new snapshot id."""
        result = self.session._put(f"playlists/{playlist_id}/items", payload={
            "range_start": start, "range_length": length, "insert_before": before, "snapshot_id": snapshot_id})
        return (result or {}).get("snapshot_id") or snapshot_id

    def create_playlist(self, name: str, description: str = "", public: bool = False) -> dict[str, Any]:
        return self.session._post("me/playlists", payload={"name": name, "description": description,
                                                            "public": public})

    def playlist_details(self, playlist_id: str) -> dict[str, Any]:
        return self.session._get(f"playlists/{playlist_id}", fields="id,name,description,public")

    def update_playlist(self, playlist_id: str, name: str, description: str, public: bool) -> None:
        self.session._put(f"playlists/{playlist_id}", payload={"name": name, "description": description,
                                                                "public": public})

    def delete_playlist(self, playlist_id: str) -> None:
        """Remove an own playlist from the library (Spotify's "delete": it can
        be recovered from the account page for 90 days)."""
        self.session._delete("me/library", uris=f"spotify:playlist:{playlist_id}")

    # ── liked songs (library) ───────────────────────────────────────────────

    def liked_songs(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """(added_at ISO timestamp, raw track), newest first."""
        for item in _pages(self.session, self.session._get("me/tracks", limit=50)):
            track = item.get("track") or item.get("item")
            if track and item.get("added_at"):
                yield item["added_at"], track

    def liked_marker(self) -> str:
        """Changes whenever Liked Songs gain or lose a song (count + newest)."""
        page = self.session._get("me/tracks", limit=1)
        newest = (page.get("items") or [{}])[0]
        return f"{page.get('total')}|{newest.get('added_at')}|{(newest.get('track') or {}).get('id')}"

    # ── listening ───────────────────────────────────────────────────────────

    def recently_played(self) -> list[tuple[str, dict[str, Any]]]:
        """The last 50 plays: (ISO played_at, raw track), newest first."""
        page = self.session._get("me/player/recently-played", limit=50)
        return [(i["played_at"], i["track"]) for i in page.get("items") or [] if i.get("played_at") and i.get("track")]

    def play_in_context(self, context_uri: str, track_id: Optional[str] = None) -> None:
        """Play a playlist / Liked Songs, from the top or from one of its songs."""
        offset = {"uri": track_uri(track_id)} if track_id else None
        self.session.start_playback(context_uri=context_uri, offset=offset)

    def play_tracks(self, track_ids: list[str]) -> None:
        """Replace the queue with these songs and play them (active device)."""
        self.session.start_playback(uris=[track_uri(t) for t in track_ids])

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

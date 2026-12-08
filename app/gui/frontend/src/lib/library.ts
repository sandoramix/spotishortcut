// Songs of a playlist / Liked Songs with their listening stats: search,
// "not played in" filter, sorting and grouping. Pure functions: views only render.
import type { LibraryTrack, SortCriterion } from "./api.gen";
import { joinArtists } from "./format";

export const LIKED = "liked";

export type Unplayed = "any" | "3m" | "6m" | "1y" | "2y" | "never";
export type SortKey = "title" | "added" | "last_played" | "plays" | "length";
export type GroupBy = "none" | "last_played" | "added";

export const UNPLAYED: Unplayed[] = ["any", "3m", "6m", "1y", "2y", "never"];
export const GROUPS: GroupBy[] = ["none", "last_played", "added"];

const MONTHS: Record<Exclude<Unplayed, "any" | "never">, number> = { "3m": 3, "6m": 6, "1y": 12, "2y": 24 };

const time = (iso: string | null) => (iso ? Date.parse(iso) : null);

/** Songs not played since the cutoff (never-played ones included). */
export function notPlayedIn(entry: LibraryTrack, unplayed: Unplayed, now = Date.now()): boolean {
  if (unplayed === "any") return true;
  const last = time(entry.last_played);
  if (unplayed === "never") return last === null;
  const cutoff = new Date(now);
  cutoff.setMonth(cutoff.getMonth() - MONTHS[unplayed]);
  return last === null || last < cutoff.getTime();
}

export function matches(entry: LibraryTrack, search: string): boolean {
  if (!search) return true;
  const f = search.toLowerCase();
  const tr = entry.track;
  return tr.name.toLowerCase().includes(f) || joinArtists(tr).toLowerCase().includes(f)
    || (tr.album?.name.toLowerCase().includes(f) ?? false);
}

/** Missing values (never played, unknown date) sort last ascending, first descending:
 *  "last played, oldest first" starts with the songs never played. */
export function sortEntries(list: LibraryTrack[], key: SortKey, asc: boolean): LibraryTrack[] {
  const value = (e: LibraryTrack): number | string | null => {
    switch (key) {
      case "title": return e.track.name.toLowerCase();
      case "added": return time(e.added_at);
      case "last_played": return time(e.last_played);
      case "plays": return e.plays;
      case "length": return e.track.duration_ms;
    }
  };
  const dir = asc ? 1 : -1;
  return list.toSorted((a, b) => {
    const va = value(a), vb = value(b);
    if (va === vb) return a.track.name.localeCompare(b.track.name);
    if (va === null) return key === "last_played" ? -dir : 1;
    if (vb === null) return key === "last_played" ? dir : -1;
    return (va < vb ? -1 : 1) * dir;
  });
}

/** A rule of a Spotify-side sort (as api.playlist_sort takes it). */
export type SpotifySortKey = SortCriterion["key"];
export const SPOTIFY_SORT_KEYS: SpotifySortKey[] =
  ["title", "artist", "album", "release", "added", "last_played", "plays", "length", "shuffle"];

/** Preview of api.playlist_sort's order (same rules: stable, unknown values
 *  last, never played = oldest). The release date isn't known here: the
 *  preview keeps those songs' current order for it. */
export function spotifySortPreview(list: LibraryTrack[], criteria: SortCriterion[]): LibraryTrack[] {
  if (criteria.some((c) => c.key === "shuffle")) return [];
  const value = (e: LibraryTrack, key: SpotifySortKey): number | string | null => {
    switch (key) {
      case "title": return e.track.name.toLocaleLowerCase().trim() || null;
      case "artist": return e.track.artists[0]?.name.toLocaleLowerCase().trim() || null;
      case "album": return e.track.album?.name.toLocaleLowerCase().trim() || null;
      case "added": return e.added_at || null;
      case "last_played": return time(e.last_played) ?? 0;
      case "plays": return e.plays;
      case "length": return e.track.duration_ms || null;
      default: return null;
    }
  };
  let order = [...list];
  for (const { key, descending } of criteria.toReversed()) {
    const known = order.filter((e) => value(e, key) !== null);
    const unknown = order.filter((e) => value(e, key) === null);
    known.sort((a, b) => {
      const va = value(a, key)!, vb = value(b, key)!;
      return va === vb ? 0 : (va < vb ? -1 : 1) * (descending ? -1 : 1);
    });
    order = [...known, ...unknown];
  }
  return order;
}

export interface Group {
  key: string;          // year, or "" for no date
  entries: LibraryTrack[];
}

/** Grouped by the year of the last play / of being added, newest year first;
 *  songs without that date in a last group (key ""). Order inside is kept. */
export function groupEntries(list: LibraryTrack[], by: GroupBy): Group[] {
  if (by === "none") return [{ key: "all", entries: list }];
  const groups = new Map<string, LibraryTrack[]>();
  for (const e of list) {
    const iso = by === "added" ? e.added_at : e.last_played;
    const key = iso ? iso.slice(0, 4) : "";
    groups.set(key, [...(groups.get(key) ?? []), e]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => (a === "" ? 1 : b === "" ? -1 : b.localeCompare(a)))
    .map(([key, entries]) => ({ key, entries }));
}

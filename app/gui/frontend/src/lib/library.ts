// Songs of a playlist / Liked Songs with their listening stats: search,
// "not played in" filter, sorting and grouping. Pure functions: views only render.
import type { LibraryTrack } from "./api.gen";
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

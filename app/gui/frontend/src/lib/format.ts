// Display formatting. Data from Python stays atomic (lists, ms); text is built here.
import type { Track } from "./api.gen";
import { i18n, t } from "./i18n/index.svelte";

export const joinArtists = (track: Pick<Track, "artists">) =>
  new Intl.ListFormat(i18n.locale, { style: "short", type: "unit" }).format(track.artists.map((a) => a.name));

export function duration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "";
  const s = Math.floor(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** "<ctrl_l>+<f1>" -> ["ctrl_l", "f1"]. Same rules as app/utils.py getHotkey. */
export function hotkeyParts(hotkey: string | null | undefined): string[] {
  if (!hotkey) return [];
  const trimmed = hotkey.replace(/\s/g, "");
  const keys = [...trimmed.matchAll(/<([^>]+)>|([^+<>]+)/g)].map((m) => m[1] ?? m[2]);
  if (!keys.length) return [trimmed];
  // Stored sorted by name; shown the usual way: modifiers first.
  const rank = (k: string) => {
    const i = MODIFIER_ORDER.indexOf(k.replace(/_[lr]$/, ""));
    return i < 0 ? MODIFIER_ORDER.length : i;
  };
  return keys.map((k, i) => [k, i] as const).sort((a, b) => rank(a[0]) - rank(b[0]) || a[1] - b[1]).map(([k]) => k);
}

// Key caps, as printed on keyboards (not translated).
const KEY_NAMES: Record<string, string> = {
  ctrl: "Ctrl", ctrl_l: "Ctrl", alt: "Alt", alt_l: "Alt", alt_gr: "AltGr", shift: "Shift", shift_l: "Shift",
  cmd: "Win", cmd_l: "Win", space: "Space", enter: "Enter", esc: "Esc", tab: "Tab", backspace: "Backspace",
  delete: "Del", insert: "Ins", home: "Home", end: "End", page_up: "PgUp", page_down: "PgDn",
  up: "↑", down: "↓", left: "←", right: "→", caps_lock: "Caps", print_screen: "PrtSc",
  pause: "Pause", num_lock: "NumLock", scroll_lock: "ScrLk", menu: "Menu",
  media_volume_up: "Vol +", media_volume_down: "Vol −",
};
const RIGHT_KEYS: Record<string, string> = { ctrl_r: "Ctrl", alt_r: "Alt", shift_r: "Shift", cmd_r: "Win" };

const MODIFIER_ORDER = ["ctrl", "alt", "alt_gr", "shift", "cmd"];
const NUMPAD: Record<string, string> = {
  add: "+", subtract: "−", multiply: "×", divide: "÷", decimal: ".", separator: ",", enter: "Enter",
};

export function keyLabel(key: string): string {
  if (KEY_NAMES[key]) return KEY_NAMES[key];
  const num = /^num_(.+)$/.exec(key);
  if (num) return `Num ${NUMPAD[num[1]] ?? num[1]}`;
  if (RIGHT_KEYS[key]) return t("key_right", { key: RIGHT_KEYS[key] });
  if (key === "media_play_pause") return t("key_play_pause");
  if (key === "media_next") return t("key_next_track");
  if (key === "media_previous") return t("key_previous_track");
  if (key === "media_volume_mute") return t("key_mute");
  if (key.length === 1) return key.toUpperCase();
  const fn = /^f(\d+)$/.exec(key);
  return fn ? `F${fn[1]}` : key.replace(/_/g, " ");
}

export const hotkeyText = (hotkey: string) => hotkeyParts(hotkey).map(keyLabel).join(" + ");

export const CLIENT_ID_RE = /^[0-9a-fA-F]{32}$/;

/** "3 months ago", "last year", ... for an ISO time. */
export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return "";
  const days = Math.round((Date.parse(iso) - now) / 86_400_000);
  const rtf = new Intl.RelativeTimeFormat(i18n.locale, { numeric: "auto" });
  if (Math.abs(days) < 30) return rtf.format(days, "day");
  if (Math.abs(days) < 365) return rtf.format(Math.round(days / 30.44), "month");
  return rtf.format(Math.round(days / 365.25), "year");
}

/** Full date for tooltips. */
export const longDate = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleDateString(i18n.locale, { year: "numeric", month: "long", day: "numeric" }) : "";

/** The small version of a Spotify cover (album art or playlist mosaic): their
 *  URLs name the size. Other images (a playlist's own cover) are left as they are. */
export const smallImage = (url: string) =>
  url.replace("/ab67616d0000b273", "/ab67616d00004851").replace("mosaic.scdn.co/640/", "mosaic.scdn.co/60/");

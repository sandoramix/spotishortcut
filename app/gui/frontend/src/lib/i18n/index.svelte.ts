// Translations without a library: typed keys, typed {params}, reactive locale.
//
//   t("nav_now")                      -> "Now Playing"
//   t("sync_count", { count: 3 })     -> params are checked against the English text
//   tm(message)                       -> a backend Message (code + params)
//
// English (en.ts) is the reference: every other locale in ./locales is a
// Partial of it and falls back to English for missing keys. To add a
// language, create locales/<code>.ts (e.g. de.ts):
//
//   import type { Locale } from "../index.svelte";
//   export default { name: "Deutsch", messages: { nav_now: "Läuft gerade" } } satisfies Locale;
//
// It shows up in the language picker automatically.
import type { ActionId, Message } from "$lib/api.gen";
import { ApiError } from "$lib/bridge";
import { en } from "./en";

type Messages = typeof en;
export type Key = keyof Messages;
type ParamNames<S> = S extends `${string}{${infer P}}${infer Rest}` ? P | ParamNames<Rest> : never;
type Value = string | number | string[];
type Args<K extends Key> = [ParamNames<Messages[K]>] extends [never] ? [] : [params: Record<ParamNames<Messages[K]>, Value>];

export interface Locale {
  /** The language's own name, shown in the language picker. */
  name: string;
  messages: Partial<Record<Key, string>>;
}

const modules = import.meta.glob<Locale>("./locales/*.ts", { eager: true, import: "default" });
export const locales: Record<string, Locale> = {
  en: { name: "English", messages: en },
  ...Object.fromEntries(Object.entries(modules).map(([path, l]) => [path.slice(10, -3), l])),
};

/** Best supported match for a BCP 47 tag ("it-IT" -> "it"), else English. */
export function resolveLocale(tag: string | null | undefined): string {
  if (!tag) return "en";
  if (locales[tag]) return tag;
  const base = tag.split("-")[0];
  return locales[base] ? base : "en";
}

export const i18n = $state({ locale: resolveLocale(navigator.language) });

/** Follow a saved choice, or the system language when there is none. */
export function applyLanguage(saved: string | null | undefined) {
  i18n.locale = resolveLocale(saved ?? navigator.language);
  document.documentElement.lang = i18n.locale;
}

/** "one:{count} song|other:{count} songs" -> the form for params.count. */
function pluralForm(template: string, params: Record<string, Value>): string {
  if (!/^[a-z]+:/.test(template) || !template.includes("|")) return template;
  const forms = Object.fromEntries(template.split("|").map((f) => [f.slice(0, f.indexOf(":")), f.slice(f.indexOf(":") + 1)]));
  const count = Number(params.count ?? 0);
  return forms[count === 0 && forms.zero ? "zero" : new Intl.PluralRules(i18n.locale).select(count)] ?? forms.other ?? template;
}

function format(template: string, params: Record<string, Value> = {}): string {
  return pluralForm(template, params).replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = params[name];
    if (value === undefined) return whole;
    if (Array.isArray(value)) return new Intl.ListFormat(i18n.locale, { type: "conjunction" }).format(value);
    if (typeof value === "number") return new Intl.NumberFormat(i18n.locale).format(value);
    return value;
  });
}

export function t<K extends Key>(key: K, ...args: Args<K>): string {
  const template = locales[i18n.locale]?.messages[key] ?? en[key];
  return format(template, args[0] as Record<string, Value> | undefined);
}

const ACTION_KEYS = {
  addToPlaylist: "action_addToPlaylist",
  removeFromPlaylist: "action_removeFromPlaylist",
  addToLiked: "action_addToLiked",
  removeFromLiked: "action_removeFromLiked",
  toggleShuffle: "action_toggleShuffle",
  toggleLoop: "action_toggleLoop",
  playPause: "action_playPause",
  nextTrack: "action_nextTrack",
  previousTrack: "action_previousTrack",
  volumeUp: "action_volumeUp",
  volumeDown: "action_volumeDown",
  volumeMute: "action_volumeMute",
  toggleLiked: "action_toggleLiked",
  togglePlaylist: "action_togglePlaylist",
  seekForward: "action_seekForward",
  seekBackward: "action_seekBackward",
  pause: "action_pause",
  showWindow: "action_showWindow",
  close: "action_close",
} as const satisfies Record<ActionId, Key>;

/** Label of a shortcut action; unknown ids (from a newer version) show as-is. */
export function actionLabel(id: string): string {
  const key = ACTION_KEYS[id as ActionId];
  return key ? t(key) : id;
}

/** Translate a message from the backend. An `action` param is an action id. */
export function tm(message: Message): string {
  const template = (locales[i18n.locale]?.messages as Record<string, string | undefined>)[`msg_${message.code}`]
    ?? (en as Record<string, string>)[`msg_${message.code}`]
    ?? message.code;
  const params = { ...message.params };
  if (typeof params.action === "string") params.action = actionLabel(params.action);
  return format(template, params);
}

/** Text for anything thrown by a query or mutation. */
export function errorText(err: unknown): string {
  if (err instanceof ApiError) return tm(err.payload);
  if (err && typeof err === "object" && "message" in err) return String((err as { message: unknown }).message);
  return String(err);
}

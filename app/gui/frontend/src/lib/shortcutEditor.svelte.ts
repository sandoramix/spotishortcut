// One shortcut editor for the whole app (mounted once in Shell). Any screen
// can open it: to edit an existing shortcut, or to add one with fields preset
// (e.g. the Playlists view presets the action and the playlist).
import type { Shortcut } from "./api.gen";

export const shortcutEditor = $state<{
  open: boolean;
  /** Index in the shortcut list being edited; null adds a new one. */
  index: number | null;
  preset: Partial<Shortcut> | null;
}>({ open: false, index: null, preset: null });

export function editShortcut(index: number) {
  Object.assign(shortcutEditor, { open: true, index, preset: null });
}

export function newShortcut(preset: Partial<Shortcut> | null = null) {
  Object.assign(shortcutEditor, { open: true, index: null, preset });
}

// Pure UI state (not backend data): a Svelte rune is all it needs.
export type Tab = "now" | "shortcuts" | "playlists" | "settings";

export const ui = $state({ tab: "now" as Tab, maximized: false });

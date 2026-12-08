// Pure UI state (not backend data): a Svelte rune is all it needs.
export type Tab = "now" | "shortcuts" | "playlists" | "settings";

import { api } from "./api.gen";
import { keys, queryClient } from "./queries";

/** From the mini player: back to the full window, on the given tab. */
export async function openTab(tab: Tab) {
  ui.tab = tab;
  await api.set_view_mode("full");
  await queryClient.invalidateQueries({ queryKey: keys.state });
}

export const ui = $state({ tab: "now" as Tab, maximized: false });

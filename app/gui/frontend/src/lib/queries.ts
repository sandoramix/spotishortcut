// Backend data, managed by TanStack Query: one place for keys, polling and cache rules.
import { MutationCache, QueryClient, queryOptions } from "@tanstack/svelte-query";
import { toast } from "svelte-sonner";
import { api } from "./api.gen";
import { errorText } from "./i18n/index.svelte";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 1000 },
  },
  // Every failed action (toggle, save, ...) surfaces as a toast; components don't repeat it.
  // The same text replaces its toast (e.g. "can't reach Spotify" while scrolling the volume).
  mutationCache: new MutationCache({ onError: (err) => { const text = errorText(err); toast.error(text, { id: text }); } }),
});

export const keys = {
  state: ["state"],
  events: ["events"],
  setupOptions: ["setupOptions"],
  nowPlaying: ["nowPlaying"],
  shortcuts: ["shortcuts"],
  playlists: ["playlists"],
  /** Songs of a playlist or of Liked Songs ("liked"), with listening stats. */
  library: (source: string) => ["playlists", source, "tracks"],
  libraryInfo: ["playlists", "info"],
  settings: ["settings"],
} as const;

export const queries = {
  /** Connection status, hotkey pause, sync flag. Drives which screen shows. */
  state: () => queryOptions({ queryKey: keys.state, queryFn: api.state, refetchInterval: 1500 }),
  /** The backend's activity log (last 200 entries). Keeps polling while the
   *  window is covered (e.g. by a game), so hotkey changes show at once. */
  events: () => queryOptions({
    queryKey: keys.events, queryFn: () => api.events(0), refetchInterval: 1000, refetchIntervalInBackground: true,
  }),
  setupOptions: () => queryOptions({ queryKey: keys.setupOptions, queryFn: api.setup_options, staleTime: Infinity }),
  nowPlaying: () => queryOptions({ queryKey: keys.nowPlaying, queryFn: api.now_playing, refetchInterval: 3000 }),
  shortcuts: () => queryOptions({ queryKey: keys.shortcuts, queryFn: api.shortcuts }),
  playlists: () => queryOptions({ queryKey: keys.playlists, queryFn: api.playlists }),
  library: (source: string) =>
    queryOptions({ queryKey: keys.library(source), queryFn: () => api.library_tracks(source) }),
  libraryInfo: () => queryOptions({ queryKey: keys.libraryInfo, queryFn: api.library_info }),
  settings: () => queryOptions({ queryKey: keys.settings, queryFn: api.settings }),
};

/** After the backend changed something on its own (hotkey, sync), refetch what may show it. */
export function invalidateLibrary() {
  queryClient.invalidateQueries({ queryKey: keys.nowPlaying });
  queryClient.invalidateQueries({ queryKey: keys.playlists });
}

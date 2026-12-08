// Now Playing logic shared by the full view and the mini player: the polled
// playback state, a locally ticking progress, and optimistic like/playlist
// toggles. Call useNowPlaying() during component setup (it creates queries).
import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
import { api, type NowPlaying, type PlaybackCommand } from "./api.gen";
import { keys, queries } from "./queries";

export function useNowPlaying() {
  const client = useQueryClient();
  const query = createQuery(() => queries.nowPlaying());

  // Progress: interpolate locally between the 3 s polls.
  let now = $state(Date.now());
  $effect(() => {
    const timer = setInterval(() => (now = Date.now()), 500);
    return () => clearInterval(timer);
  });

  /** Apply a change to the cached data right away; roll back on failure. */
  async function optimistic(update: (d: NowPlaying) => NowPlaying) {
    await client.cancelQueries({ queryKey: keys.nowPlaying });
    const previous = client.getQueryData<NowPlaying>(keys.nowPlaying);
    if (previous) client.setQueryData(keys.nowPlaying, update(previous));
    return { previous };
  }
  const rollback = (_e: unknown, _v: unknown, ctx: { previous?: NowPlaying } | undefined) =>
    ctx?.previous && client.setQueryData(keys.nowPlaying, ctx.previous);
  const refetch = () => client.invalidateQueries({ queryKey: keys.nowPlaying });

  const togglePlaylist = createMutation(() => ({
    mutationFn: (v: { playlistId: string; present: boolean }) =>
      api.set_in_playlist(query.data!.track!.id, v.playlistId, v.present),
    onMutate: (v) =>
      optimistic((d) => ({
        ...d,
        playlists: d.playlists.map((p) => (p.id === v.playlistId ? { ...p, contains: v.present } : p)),
      })),
    onError: rollback,
    onSettled: () => {
      refetch();
      client.invalidateQueries({ queryKey: keys.playlists });
    },
  }));

  const toggleLiked = createMutation(() => ({
    mutationFn: (liked: boolean) => api.set_liked(query.data!.track!.id, liked),
    onMutate: (liked) => optimistic((d) => ({ ...d, liked })),
    onError: rollback,
    onSettled: refetch,
  }));

  const volume = createMutation(() => ({
    mutationFn: (percent: number) => api.set_volume(percent),
    onMutate: (percent) => optimistic((d) => ({ ...d, volume: percent })),
    onError: rollback,
  }));

  // Seek: the position moves at once (the poll keeps it, see Api.now_playing).
  const seek = createMutation(() => ({
    mutationFn: (ms: number) => api.seek(query.data!.track!.id, ms),
    onMutate: (ms) => optimistic((d) => ({ ...d, progress_ms: ms })),
    onError: rollback,
  }));

  const playback = createMutation(() => ({
    mutationFn: (command: PlaybackCommand) => api.playback(command),
    onSettled: () => setTimeout(refetch, 300), // give Spotify a moment to apply it
  }));

  return {
    get data() {
      return query.data;
    },
    get track() {
      return query.data?.track ?? null;
    },
    get elapsed() {
      const d = query.data;
      if (!d?.track) return 0;
      const extra = d.is_playing ? now - query.dataUpdatedAt : 0;
      return Math.min(d.track.duration_ms ?? 0, d.progress_ms + Math.max(0, extra));
    },
    /** Playlist whose toggle is being saved (its switch is disabled meanwhile). */
    get pendingPlaylist() {
      return togglePlaylist.isPending ? togglePlaylist.variables?.playlistId : null;
    },
    get likePending() {
      return toggleLiked.isPending;
    },
    setInPlaylist: (playlistId: string, present: boolean) => togglePlaylist.mutate({ playlistId, present }),
    setLiked: (liked: boolean) => toggleLiked.mutate(liked),
    command: (command: PlaybackCommand) => playback.mutate(command),
    setVolume: (percent: number) => volume.mutate(percent),
    seek: (ms: number) => seek.mutate(ms),
  };
}

export type NowPlayingController = ReturnType<typeof useNowPlaying>;

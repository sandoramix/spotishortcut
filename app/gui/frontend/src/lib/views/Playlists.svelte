<script lang="ts">
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import { toast } from "svelte-sonner";
  import EyeIcon from "@lucide/svelte/icons/eye";
  import EyeOffIcon from "@lucide/svelte/icons/eye-off";
  import HeartIcon from "@lucide/svelte/icons/heart";
  import KeyboardIcon from "@lucide/svelte/icons/keyboard";
  import ListChecksIcon from "@lucide/svelte/icons/list-checks";
  import RefreshIcon from "@lucide/svelte/icons/refresh-cw";
  import SearchIcon from "@lucide/svelte/icons/search";
  import TrashIcon from "@lucide/svelte/icons/trash-2";
  import ConfirmDialog from "$lib/components/ConfirmDialog.svelte";
  import Cover from "$lib/components/Cover.svelte";
  import LikedPlaylistsDialog from "$lib/components/LikedPlaylistsDialog.svelte";
  import PlaylistBulkDialog from "$lib/components/PlaylistBulkDialog.svelte";
  import PlaylistHotkeys from "$lib/components/PlaylistHotkeys.svelte";
  import { Button } from "$lib/components/ui/button";
  import { Input } from "$lib/components/ui/input";
  import { ScrollArea } from "$lib/components/ui/scroll-area";
  import * as Table from "$lib/components/ui/table";
  import * as Tooltip from "$lib/components/ui/tooltip";
  import { api, type PlaylistSummary, type Track } from "$lib/api.gen";
  import { duration, joinArtists } from "$lib/format";
  import { t } from "$lib/i18n/index.svelte";
  import { keys, queries } from "$lib/queries";
  import { cn } from "$lib/utils";

  const client = useQueryClient();
  const list = createQuery(() => queries.playlists());
  const shortcuts = createQuery(() => queries.shortcuts());
  /** Playlists some shortcut targets (marked in the list). */
  const withHotkey = $derived(new Set((shortcuts.data?.shortcuts ?? []).map((s) => s.playlist_id).filter(Boolean)));

  let selectedId = $state<string | null>(null);
  const selected = $derived(list.data?.find((p) => p.id === selectedId) ?? null);
  const tracks = createQuery(() => ({ ...queries.playlistTracks(selectedId ?? ""), enabled: !!selectedId }));

  let filter = $state("");
  const shown = $derived.by(() => {
    const f = filter.toLowerCase();
    return (tracks.data ?? [])
      .filter((tr) => !f || tr.name.toLowerCase().includes(f) || joinArtists(tr).toLowerCase().includes(f)
        || (tr.album?.name.toLowerCase().includes(f) ?? false))
      .toSorted((a, b) => a.name.localeCompare(b.name));
  });

  const sync = createMutation(() => ({
    mutationFn: api.sync_now,
    onSuccess: (started) => toast.info(started ? t("sync_started") : t("sync_already_running")),
  }));

  const setVisible = createMutation(() => ({
    mutationFn: (p: PlaylistSummary) => api.set_playlist_visible(p.id, !p.visible),
    onMutate: (p) => {
      const previous = client.getQueryData<PlaylistSummary[]>(keys.playlists);
      client.setQueryData<PlaylistSummary[]>(keys.playlists, (old) =>
        old?.map((x) => (x.id === p.id ? { ...x, visible: !p.visible } : x)));
      return { previous };
    },
    onError: (_e, _p, ctx) => client.setQueryData(keys.playlists, ctx?.previous),
    onSettled: () => client.invalidateQueries({ queryKey: keys.nowPlaying }),
  }));

  let toRemove = $state<Track | null>(null);
  let confirmOpen = $state(false);
  let likedOpen = $state(false);
  let bulkOpen = $state(false);
  const removeTrack = createMutation(() => ({
    mutationFn: (v: { playlistId: string; trackId: string }) => api.set_in_playlist(v.trackId, v.playlistId, false),
    onSettled: (_r, _e, v) => {
      client.invalidateQueries({ queryKey: keys.playlistTracks(v.playlistId) });
      client.invalidateQueries({ queryKey: keys.playlists });
      client.invalidateQueries({ queryKey: keys.nowPlaying });
    },
  }));
</script>

<div class="flex h-full">
  <div class="flex w-72 shrink-0 flex-col border-r bg-sidebar">
    <div class="flex items-center justify-between gap-2 p-4 pb-2">
      <h1 class="text-xl font-semibold tracking-tight">{t("nav_playlists")}</h1>
      <Button variant="ghost" size="sm" disabled={sync.isPending} onclick={() => sync.mutate()}>
        <RefreshIcon /> {t("playlists_sync")}
      </Button>
    </div>
    <p class="px-4 pb-2 text-xs text-muted-foreground">{t("playlists_subtitle")}</p>
    <div class="px-3 pb-3">
      <Button variant="secondary" size="sm" class="w-full" onclick={() => (likedOpen = true)}>
        <HeartIcon class="fill-current text-primary" /> {t("playlists_from_liked")}
      </Button>
    </div>
    <ScrollArea class="min-h-0 flex-1">
      <div class="space-y-0.5 px-2 pb-4">
        {#each list.data ?? [] as p (p.id)}
          <div
            role="button"
            tabindex="0"
            class={cn(
              "flex w-full cursor-pointer items-center gap-3 rounded-lg p-2 text-left transition-colors hover:bg-accent",
              p.id === selectedId && "bg-accent",
            )}
            onclick={() => { selectedId = p.id; filter = ""; }}
            onkeydown={(e) => e.key === "Enter" && (selectedId = p.id)}
          >
            <Cover src={p.image_url} class="size-9" />
            <div class="min-w-0 flex-1">
              <div class="truncate text-sm">{p.name}</div>
              <div class="flex items-center gap-1.5 text-xs text-muted-foreground">
                {t("playlists_song_count", { count: p.track_count })}
                {#if withHotkey.has(p.id)}<KeyboardIcon class="size-3 text-primary" aria-label={t("playlists_has_hotkey")} />{/if}
              </div>
            </div>
            <Tooltip.Root>
              <Tooltip.Trigger>
                {#snippet child({ props })}
                  <Button {...props} variant="ghost" size="icon-xs" class={cn(!p.visible && "opacity-40")}
                    aria-label={p.visible ? t("playlists_hide") : t("playlists_show")}
                    onclick={(e: MouseEvent) => { e.stopPropagation(); setVisible.mutate(p); }}>
                    {#if p.visible}<EyeIcon />{:else}<EyeOffIcon />{/if}
                  </Button>
                {/snippet}
              </Tooltip.Trigger>
              <Tooltip.Content>{p.visible ? t("playlists_shown") : t("playlists_hidden")}</Tooltip.Content>
            </Tooltip.Root>
          </div>
        {:else}
          <p class="p-2 text-sm text-muted-foreground">{t("playlists_none")}</p>
        {/each}
      </div>
    </ScrollArea>
  </div>

  <div class="min-w-0 flex-1 overflow-y-auto p-6">
    {#if !selected}
      <div class="grid h-full place-items-center text-sm text-muted-foreground">{t("playlists_pick")}</div>
    {:else}
      <div class="space-y-4">
        <div class="flex items-end gap-5">
          <Cover src={selected.image_url} class="size-28 rounded-xl shadow-xl" />
          <div class="min-w-0 flex-1">
            <h2 class="selectable truncate text-3xl font-semibold tracking-tight">{selected.name}</h2>
            <p class="text-sm text-muted-foreground">{t("playlists_song_count", { count: selected.track_count })}</p>
          </div>
          <Button variant="secondary" size="sm" class="shrink-0" onclick={() => (bulkOpen = true)}>
            <ListChecksIcon /> {t("playlists_bulk")}
          </Button>
        </div>
        <PlaylistHotkeys playlistId={selected.id} />
        <div class="relative w-72">
          <SearchIcon class="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input bind:value={filter} type="search" placeholder={t("playlists_filter_tracks")} class="pl-8" />
        </div>
        <Table.Root>
          <Table.Header>
            <Table.Row>
              <Table.Head>{t("tracks_col_title")}</Table.Head>
              <Table.Head>{t("tracks_col_album")}</Table.Head>
              <Table.Head class="text-right">{t("tracks_col_length")}</Table.Head>
              <Table.Head class="w-12"></Table.Head>
            </Table.Row>
          </Table.Header>
          <Table.Body>
            {#each shown as track (track.id)}
              <Table.Row class="group">
                <Table.Cell class="w-1/2 max-w-0">
                  <div class="flex items-center gap-3">
                    <Cover src={track.album?.image_url} class="size-9" />
                    <div class="min-w-0">
                      <div class="truncate">{track.name}</div>
                      <div class="truncate text-xs text-muted-foreground">{joinArtists(track)}</div>
                    </div>
                  </div>
                </Table.Cell>
                <Table.Cell class="max-w-0 truncate text-muted-foreground">{track.album?.name ?? ""}</Table.Cell>
                <Table.Cell class="text-right text-muted-foreground tabular-nums">{duration(track.duration_ms)}</Table.Cell>
                <Table.Cell>
                  <Button variant="ghost" size="icon-xs" aria-label={t("tracks_remove")}
                    class="text-destructive opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                    onclick={() => { toRemove = track; confirmOpen = true; }}>
                    <TrashIcon />
                  </Button>
                </Table.Cell>
              </Table.Row>
            {/each}
          </Table.Body>
        </Table.Root>
      </div>
    {/if}
  </div>
</div>

<LikedPlaylistsDialog bind:open={likedOpen} />
{#if selected}<PlaylistBulkDialog bind:open={bulkOpen} playlist={selected} />{/if}

<ConfirmDialog
  bind:open={confirmOpen}
  title={t("tracks_remove_title")}
  description={toRemove && selected
    ? t("tracks_remove_description", { track: toRemove.name, artists: toRemove.artists.map((a) => a.name), playlist: selected.name })
    : ""}
  confirmLabel={t("common_remove")}
  onConfirm={() => toRemove && selected && removeTrack.mutate({ playlistId: selected.id, trackId: toRemove.id })}
/>

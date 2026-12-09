<script lang="ts">
  import type { Snippet } from "svelte";
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import { toast } from "svelte-sonner";
  import ArrowDownIcon from "@lucide/svelte/icons/arrow-down";
  import ArrowUpIcon from "@lucide/svelte/icons/arrow-up";
  import EyeIcon from "@lucide/svelte/icons/eye";
  import EyeOffIcon from "@lucide/svelte/icons/eye-off";
  import HeartIcon from "@lucide/svelte/icons/heart";
  import HistoryIcon from "@lucide/svelte/icons/history";
  import KeyboardIcon from "@lucide/svelte/icons/keyboard";
  import ListChecksIcon from "@lucide/svelte/icons/list-checks";
  import ListPlusIcon from "@lucide/svelte/icons/list-plus";
  import PlayIcon from "@lucide/svelte/icons/play";
  import PencilIcon from "@lucide/svelte/icons/pencil";
  import PlusIcon from "@lucide/svelte/icons/plus";
  import ShuffleIcon from "@lucide/svelte/icons/shuffle";
  import ArrowUpDownIcon from "@lucide/svelte/icons/arrow-up-down";
  import PlaylistSortDialog from "$lib/components/PlaylistSortDialog.svelte";
  import PlaylistEditDialog from "$lib/components/PlaylistEditDialog.svelte";
  import RefreshIcon from "@lucide/svelte/icons/refresh-cw";
  import SearchIcon from "@lucide/svelte/icons/search";
  import TrashIcon from "@lucide/svelte/icons/trash-2";
  import XIcon from "@lucide/svelte/icons/x";
  import ConfirmDialog from "$lib/components/ConfirmDialog.svelte";
  import Cover from "$lib/components/Cover.svelte";
  import LikedPlaylistsDialog from "$lib/components/LikedPlaylistsDialog.svelte";
  import PlaylistBulkDialog from "$lib/components/PlaylistBulkDialog.svelte";
  import PlaylistHotkeys from "$lib/components/PlaylistHotkeys.svelte";
  import TracksAddDialog from "$lib/components/TracksAddDialog.svelte";
  import { Button } from "$lib/components/ui/button";
  import { Input } from "$lib/components/ui/input";
  import { ScrollArea } from "$lib/components/ui/scroll-area";
  import * as Select from "$lib/components/ui/select";
  import * as Tooltip from "$lib/components/ui/tooltip";
  import { api, type LibraryTrack, type PlaylistSummary } from "$lib/api.gen";
  import { ago, duration, joinArtists, longDate } from "$lib/format";
  import { t } from "$lib/i18n/index.svelte";
  import {
    GROUPS, LIKED, UNPLAYED, groupEntries, matches, notPlayedIn, sortEntries,
    type GroupBy, type SortKey, type Unplayed,
  } from "$lib/library";
  import { invalidateLibrary, keys, queries } from "$lib/queries";
  import { ui } from "$lib/ui.svelte";
  import { cn } from "$lib/utils";

  const client = useQueryClient();
  const list = createQuery(() => queries.playlists());
  const info = createQuery(() => queries.libraryInfo());
  const shortcuts = createQuery(() => queries.shortcuts());
  /** Playlists some shortcut targets (marked in the list). */
  const withHotkey = $derived(new Set((shortcuts.data?.shortcuts ?? []).map((s) => s.playlist_id).filter(Boolean)));

  let selectedId = $state<string | null>(null);
  const isLiked = $derived(selectedId === LIKED);
  const selected = $derived(list.data?.find((p) => p.id === selectedId) ?? null);
  const entries = createQuery(() => ({ ...queries.library(selectedId ?? ""), enabled: !!selectedId }));
  const hasHistory = $derived((info.data?.history.plays ?? 0) > 0);

  // View options (kept while switching playlists).
  let search = $state("");
  let unplayed = $state<Unplayed>("any");
  let groupBy = $state<GroupBy>("none");
  // Default: the playlist's own order (oldest added first; Liked Songs newest first).
  let sortKey = $state<SortKey>("added");
  let sortAsc = $state(true);
  const naturalOrder = $derived(sortKey === "added" && sortAsc === !isLiked);

  // Click to play: inside the playlist (Spotify continues with it) when the
  // list shows it as it is; otherwise the songs shown, from the clicked one on.
  const nowPlaying = createQuery(() => queries.nowPlaying());
  const playingId = $derived(nowPlaying.data?.track?.id ?? null);
  const playOne = createMutation(() => ({
    mutationFn: (trackId: string) => {
      const asIs = naturalOrder && !search && unplayed === "any";
      const ids = shown.map((x) => x.track.id);
      return api.track_play(selectedId!, trackId, asIs ? [] : ids.slice(ids.indexOf(trackId)));
    },
    onSuccess: () => setTimeout(() => client.invalidateQueries({ queryKey: keys.nowPlaying }), 400),
  }));
  // Play the whole playlist / Liked Songs.
  const playAll = createMutation(() => ({
    mutationFn: (shuffle: boolean) => api.source_play(isLiked ? LIKED : selectedId!, shuffle),
    onSuccess: () => setTimeout(() => client.invalidateQueries({ queryKey: keys.nowPlaying }), 400),
  }));

  function rowDblClick(ev: MouseEvent, trackId: string) {
    if ((ev.target as HTMLElement).closest("button, input")) return;
    playOne.mutate(trackId);
  }

  // Playlist create / edit / delete.
  let editOpen = $state(false);
  let sortOpen = $state(false);
  let editId = $state<string | null>(null);
  let deleteOpen = $state(false);
  const deletePlaylist = createMutation(() => ({
    mutationFn: (id: string) => api.playlist_delete(id),
    onSuccess: () => {
      selectedId = null;
      client.invalidateQueries({ queryKey: keys.playlists });
      invalidateLibrary();
    },
  }));

  const shown = $derived(sortEntries(
    (entries.data ?? []).filter((e) => matches(e, search) && notPlayedIn(e, unplayed)), sortKey, sortAsc));
  const groups = $derived(groupEntries(shown, groupBy));

  // Virtual scrolling: only the rows near the visible part exist, so a list of
  // thousands costs as much as a short one. Spacers stand in for the others.
  const SONG_HEIGHT = 49; // px, set on the rows below
  const GROUP_HEIGHT = 33;
  const MARGIN = 2000; // px drawn beyond each edge, so fast scrolling doesn't outrun it
  const rows = $derived(groups.flatMap((group) => [
    ...(groupBy === "none" ? [] : [{ key: `group:${group.key}`, group, entry: null }]),
    ...group.entries.map((entry) => ({ key: entry.track.id, group, entry })),
  ]));
  /** Top of every row, and the bottom of the last one. */
  const offsets = $derived.by(() => {
    const tops = [0];
    for (const row of rows) tops.push(tops[tops.length - 1] + (row.entry ? SONG_HEIGHT : GROUP_HEIGHT));
    return tops;
  });
  let view = $state({ from: 0, to: 800 }); // visible part, px from the first row
  const first = $derived.by(() => {
    const below = offsets.findIndex((top) => top > view.from - MARGIN);
    return below < 0 ? Math.max(0, rows.length - 1) : Math.max(0, below - 1);
  });
  const end = $derived.by(() => {
    const beyond = offsets.findIndex((top) => top >= view.to + MARGIN);
    return beyond < 0 ? rows.length : beyond;
  });
  /** On the table body: follow what part of it is on screen. */
  function virtual(body: HTMLElement) {
    const scroller = body.closest<HTMLElement>("[data-scroller]")!;
    const update = () => {
      const from = scroller.getBoundingClientRect().top - body.getBoundingClientRect().top;
      view = { from, to: from + scroller.clientHeight };
    };
    const resized = new ResizeObserver(update);
    resized.observe(scroller);
    resized.observe(body);
    scroller.addEventListener("scroll", update, { passive: true });
    return {
      destroy: () => {
        resized.disconnect();
        scroller.removeEventListener("scroll", update);
      },
    };
  }

  function sortBy(key: SortKey) {
    if (sortKey === key) sortAsc = !sortAsc;
    else {
      sortKey = key;
      sortAsc = key === "title" || key === "last_played" || (key === "added" && !isLiked); // last played: oldest (or never) first
    }
  }

  // Selection: ids of the chosen songs (only those still shown count).
  let chosen = $state(new Set<string>());
  const chosenShown = $derived(shown.filter((e) => chosen.has(e.track.id)).map((e) => e.track.id));
  const allChosen = (list: LibraryTrack[]) => list.length > 0 && list.every((e) => chosen.has(e.track.id));
  function toggle(ids: string[], on: boolean) {
    const next = new Set(chosen);
    for (const id of ids) on ? next.add(id) : next.delete(id);
    chosen = next;
  }
  function open(id: string) {
    selectedId = id;
    chosen = new Set();
  }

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

  const play = createMutation(() => ({
    mutationFn: (ids: string[]) => api.tracks_play(ids),
    onSuccess: (n, ids) => toast.success(n < ids.length ? t("tracks_playing_first", { count: n }) : t("tracks_playing", { count: n })),
  }));

  let toRemove = $state<string[]>([]);
  let confirmOpen = $state(false);
  let likedOpen = $state(false);
  let bulkOpen = $state(false);
  let addOpen = $state(false);
  const remove = createMutation(() => ({
    mutationFn: (v: { source: string; ids: string[] }) => api.tracks_remove(v.source, v.ids),
    onSuccess: (n, v) => {
      toast.success(v.source === LIKED ? t("tracks_unliked", { count: n }) : t("tracks_removed", { count: n }));
      toggle(v.ids, false);
    },
    onSettled: (_r, _e, v) => {
      client.invalidateQueries({ queryKey: keys.library(v.source) });
      client.invalidateQueries({ queryKey: keys.libraryInfo });
      invalidateLibrary();
    },
  }));
  function askRemove(ids: string[]) {
    toRemove = ids;
    confirmOpen = true;
  }
  const removeName = $derived(toRemove.length === 1
    ? (entries.data?.find((e) => e.track.id === toRemove[0])?.track.name ?? "") : "");

  const groupLabel = (key: string) =>
    key === "" ? (groupBy === "added" ? t("library_group_no_date") : t("library_group_never")) : key;
  const SORTS: { key: SortKey; label: `library_col_${SortKey}`; class: string }[] = [
    { key: "added", label: "library_col_added", class: "w-24" },
    { key: "last_played", label: "library_col_last_played", class: "w-24" },
    { key: "plays", label: "library_col_plays", class: "hidden w-14 text-right lg:table-cell" },
    { key: "length", label: "library_col_length", class: "hidden w-14 text-right xl:table-cell" },
  ];
</script>

{#snippet sortHeader(key: SortKey, label: string, cls: string)}
  <th class={cn("h-9 px-2 font-medium whitespace-nowrap", cls)}>
    <button class={cn("inline-flex items-center gap-1 hover:text-foreground", sortKey === key && "text-foreground")}
      onclick={() => sortBy(key)}>
      {label}
      {#if sortKey === key}{#if sortAsc}<ArrowUpIcon class="size-3" />{:else}<ArrowDownIcon class="size-3" />{/if}{/if}
    </button>
  </th>
{/snippet}

{#snippet listItem(id: string, name: string, count: number | null, cover: Snippet)}
  <div role="button" tabindex="0"
    class={cn("flex w-full cursor-pointer items-center gap-3 rounded-lg p-2 pr-10 text-left transition-colors hover:bg-accent",
      id === selectedId && "bg-accent")}
    onclick={() => open(id)} onkeydown={(e) => e.key === "Enter" && open(id)}>
    {@render cover()}
    <div class="min-w-0 flex-1">
      <div class="truncate text-sm">{name}</div>
      <div class="flex items-center gap-1.5 text-xs text-muted-foreground">
        {count === null ? "…" : t("playlists_song_count", { count })}
        {#if withHotkey.has(id)}<KeyboardIcon class="size-3 text-primary" aria-label={t("playlists_has_hotkey")} />{/if}
      </div>
    </div>
  </div>
{/snippet}

{#snippet likedCover(cls = "size-9")}
  <span class={cn("grid shrink-0 place-items-center rounded-md bg-linear-to-br from-indigo-500 to-primary text-white", cls)}>
    <HeartIcon class="size-1/2 fill-current" />
  </span>
{/snippet}

<div class="flex h-full">
  <div class="flex w-72 shrink-0 flex-col border-r bg-sidebar">
    <div class="flex items-center justify-between gap-2 p-4 pb-2">
      <h1 class="text-xl font-semibold tracking-tight">{t("nav_playlists")}</h1>
      <div class="flex items-center">
        <Button variant="ghost" size="icon-sm" aria-label={t("playlist_new_title")} title={t("playlist_new_title")}
          onclick={() => { editId = null; editOpen = true; }}>
          <PlusIcon />
        </Button>
        <Button variant="ghost" size="sm" disabled={sync.isPending} onclick={() => sync.mutate()}>
          <RefreshIcon /> {t("playlists_sync")}
        </Button>
      </div>
    </div>
    <p class="px-4 pb-2 text-xs text-muted-foreground">{t("playlists_subtitle")}</p>
    <div class="px-3 pb-3">
      <Button variant="secondary" size="sm" class="w-full" onclick={() => (likedOpen = true)}>
        <HeartIcon class="fill-current text-primary" /> {t("playlists_from_liked")}
      </Button>
    </div>
    <ScrollArea class="min-h-0 flex-1">
      <div class="space-y-0.5 px-2 pb-4">
        {#snippet likedSmall()}{@render likedCover()}{/snippet}
        {@render listItem(LIKED, t("bulk_liked"), info.data?.liked_count ?? null, likedSmall)}
        {#each list.data ?? [] as p (p.id)}
          <div class="group/item relative">
            {#snippet cover()}<Cover src={p.image_url} class="size-9" />{/snippet}
            {@render listItem(p.id, p.name, p.track_count, cover)}
            <Tooltip.Root>
              <Tooltip.Trigger>
                {#snippet child({ props })}
                  <Button {...props} variant="ghost" size="icon-xs"
                    class={cn("absolute top-1/2 right-2 -translate-y-1/2", !p.visible && "opacity-40")}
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

  <div class="relative flex min-w-0 flex-1 flex-col">
    {#if !selected && !isLiked}
      <div class="grid h-full place-items-center text-sm text-muted-foreground">{t("playlists_pick")}</div>
    {:else}
      <div data-scroller class="min-h-0 flex-1 space-y-4 overflow-y-auto p-6 pb-20 [overflow-anchor:none]">
        <div class="flex items-end gap-5">
          {#if isLiked}{@render likedCover("size-28 rounded-xl shadow-xl")}
          {:else}<Cover src={selected?.image_url} class="size-28 rounded-xl shadow-xl" large />{/if}
          <div class="min-w-0 flex-1">
            <h2 class="selectable truncate text-3xl font-semibold tracking-tight">{isLiked ? t("bulk_liked") : selected?.name}</h2>
            <p class="text-sm text-muted-foreground">
              {t("playlists_song_count", { count: entries.data?.length ?? (isLiked ? 0 : selected?.track_count ?? 0) })}
            </p>
          </div>
          {#if selected}
            <div class="flex shrink-0 items-center gap-1">
              <Button variant="ghost" size="icon-sm" aria-label={t("sort_open")} title={t("sort_open")}
                onclick={() => (sortOpen = true)}><ArrowUpDownIcon /></Button>
              <Button variant="ghost" size="icon-sm" aria-label={t("common_edit")} title={t("common_edit")}
                onclick={() => { editId = selected.id; editOpen = true; }}><PencilIcon /></Button>
              <Button variant="ghost" size="icon-sm" class="text-destructive" aria-label={t("common_delete")} title={t("common_delete")}
                onclick={() => (deleteOpen = true)}><TrashIcon /></Button>
              <Button variant="secondary" size="sm" onclick={() => (bulkOpen = true)}>
                <ListChecksIcon /> {t("playlists_bulk")}
              </Button>
            </div>
          {/if}
        </div>
        <div class="flex items-center gap-2">
          <Button size="icon-lg" class="rounded-full shadow-lg shadow-primary/20" disabled={playAll.isPending}
            aria-label={t("playlists_play")} title={t("playlists_play")} onclick={() => playAll.mutate(false)}>
            <PlayIcon class="fill-current" />
          </Button>
          <Button variant="ghost" size="icon" class="rounded-full text-muted-foreground hover:text-foreground"
            disabled={playAll.isPending} aria-label={t("playlists_shuffle_play")} title={t("playlists_shuffle_play")}
            onclick={() => playAll.mutate(true)}><ShuffleIcon /></Button>
        </div>
        {#if selected}<PlaylistHotkeys playlistId={selected.id} />{/if}

        <div class="flex flex-wrap items-center gap-2">
          <div class="relative w-60">
            <SearchIcon class="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input bind:value={search} type="search" placeholder={t("playlists_filter_tracks")} class="pl-8" />
          </div>
          <Select.Root type="single" bind:value={unplayed}>
            <Select.Trigger class="w-48" aria-label={t("library_unplayed_label")}>
              <HistoryIcon class="size-4 opacity-70" /> {t(`library_unplayed_${unplayed}`)}
            </Select.Trigger>
            <Select.Content>
              {#each UNPLAYED as u (u)}<Select.Item value={u} label={t(`library_unplayed_${u}`)} />{/each}
            </Select.Content>
          </Select.Root>
          <Select.Root type="single" bind:value={groupBy}>
            <Select.Trigger class="w-44" aria-label={t("library_group_label")}>{t(`library_group_${groupBy}`)}</Select.Trigger>
            <Select.Content>
              {#each GROUPS as g (g)}<Select.Item value={g} label={t(`library_group_${g}`)} />{/each}
            </Select.Content>
          </Select.Root>
        </div>

        {#if info.data && !hasHistory}
          <div class="flex items-center gap-3 rounded-lg border border-dashed p-3 text-sm text-muted-foreground">
            <HistoryIcon class="size-4 shrink-0" />
            <span class="flex-1">{t("library_no_history")}</span>
            <Button variant="ghost" size="sm" onclick={() => (ui.tab = "settings")}>{t("library_no_history_action")}</Button>
          </div>
        {/if}

        <table class="w-full table-fixed text-sm">
          <thead class="border-b text-left text-xs text-muted-foreground">
            <tr>
              <th class="w-8 px-2">
                <input type="checkbox" class="size-4 accent-primary" aria-label={t("library_select_all")}
                  checked={allChosen(shown)} onchange={(e) => toggle(shown.map((x) => x.track.id), e.currentTarget.checked)} />
              </th>
              {@render sortHeader("title", t("library_col_title"), "")}
              {#each SORTS as s (s.key)}{@render sortHeader(s.key, t(s.label), s.class)}{/each}
              <th class="w-10"></th>
            </tr>
          </thead>
          <tbody use:virtual>
            <tr aria-hidden="true"><td class="p-0" style:height="{offsets[first]}px"></td></tr>
            {#each rows.slice(first, end) as row (row.key)}
              {#if !row.entry}
                {@const g = row.group}
                <tr class="h-[33px] bg-muted/40">
                  <td class="px-2 py-1.5">
                    <input type="checkbox" class="size-4 accent-primary" aria-label={t("library_select_group")}
                      checked={allChosen(g.entries)} onchange={(e) => toggle(g.entries.map((x) => x.track.id), e.currentTarget.checked)} />
                  </td>
                  <td colspan="6" class="truncate px-2 py-1.5 font-medium">
                    {groupLabel(g.key)} <span class="font-normal text-muted-foreground">· {t("playlists_song_count", { count: g.entries.length })}</span>
                  </td>
                </tr>
              {:else}
                {@const e = row.entry}
                {@const on = chosen.has(e.track.id)}
                <tr class={cn("group h-[49px] border-b border-border/50 hover:bg-accent/40", on && "bg-primary/10 hover:bg-primary/15")}
                  ondblclick={(ev) => rowDblClick(ev, e.track.id)}>
                  <td class="px-2"><input type="checkbox" class="size-4 accent-primary" checked={on}
                    aria-label={e.track.name} onchange={(ev) => toggle([e.track.id], ev.currentTarget.checked)} /></td>
                  <td class="py-1.5 pr-2">
                    <div class="flex items-center gap-3">
                      <button class="group/cover relative size-9 shrink-0" aria-label={t("library_play_song", { track: e.track.name })}
                        title={t("library_play_song", { track: e.track.name })} onclick={() => playOne.mutate(e.track.id)}>
                        <Cover src={e.track.album?.image_url} class="size-9" />
                        <span class="absolute inset-0 grid place-items-center rounded-md bg-black/60 text-white opacity-0 transition-opacity group-hover:opacity-100">
                          <PlayIcon class="size-4 fill-current" />
                        </span>
                      </button>
                      <div class="min-w-0">
                        <div class={cn("truncate", e.track.id === playingId && "font-medium text-primary")}>{e.track.name}</div>
                        <div class="truncate text-xs text-muted-foreground">{joinArtists(e.track)}</div>
                      </div>
                    </div>
                  </td>
                  <td class="truncate px-2 text-muted-foreground" title={longDate(e.added_at)}>{ago(e.added_at)}</td>
                  <td class="truncate px-2 text-muted-foreground" title={longDate(e.last_played)}>
                    {e.last_played ? ago(e.last_played) : hasHistory ? t("library_never") : ""}
                  </td>
                  <td class="hidden px-2 text-right text-muted-foreground tabular-nums lg:table-cell">{hasHistory ? e.plays : ""}</td>
                  <td class="hidden px-2 text-right text-muted-foreground tabular-nums xl:table-cell">{duration(e.track.duration_ms)}</td>
                  <td class="px-1">
                    <Button variant="ghost" size="icon-xs" aria-label={isLiked ? t("tracks_unlike") : t("tracks_remove")}
                      class="text-destructive opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                      onclick={() => askRemove([e.track.id])}>
                      <TrashIcon />
                    </Button>
                  </td>
                </tr>
              {/if}
            {/each}
            <tr aria-hidden="true"><td class="p-0" style:height="{offsets[rows.length] - offsets[end]}px"></td></tr>
          </tbody>
        </table>
        {#if entries.data && !shown.length}
          <p class="py-6 text-center text-sm text-muted-foreground">{t("library_nothing_matches")}</p>
        {/if}
      </div>

      {#if chosenShown.length}
        <div class="absolute inset-x-6 bottom-4 flex items-center gap-2 rounded-xl border bg-popover/95 p-2 pl-4 shadow-2xl backdrop-blur">
          <span class="flex-1 text-sm font-medium">{t("library_selected", { count: chosenShown.length })}</span>
          <Button size="sm" disabled={play.isPending} onclick={() => play.mutate(chosenShown)}><PlayIcon /> {t("library_play")}</Button>
          <Button size="sm" variant="secondary" onclick={() => (addOpen = true)}><ListPlusIcon /> {t("library_add_to")}</Button>
          <Button size="sm" variant="destructive" disabled={remove.isPending} onclick={() => askRemove(chosenShown)}>
            <TrashIcon /> {isLiked ? t("library_unlike") : t("library_remove")}
          </Button>
          <Button size="icon-sm" variant="ghost" aria-label={t("library_clear_selection")} onclick={() => (chosen = new Set())}><XIcon /></Button>
        </div>
      {/if}
    {/if}
  </div>
</div>

<LikedPlaylistsDialog bind:open={likedOpen} />
<PlaylistEditDialog bind:open={editOpen} playlistId={editId} onCreated={(id) => open(id)} />
{#if selected}
  <PlaylistSortDialog bind:open={sortOpen} playlistId={selected.id} playlistName={selected.name} entries={entries.data ?? []} />
{/if}
<ConfirmDialog
  bind:open={deleteOpen}
  title={t("playlist_delete_title", { playlist: selected?.name ?? "" })}
  description={t("playlist_delete_description")}
  confirmLabel={t("common_delete")}
  onConfirm={() => selected && deletePlaylist.mutate(selected.id)}
/>
{#if selected}<PlaylistBulkDialog bind:open={bulkOpen} playlist={selected} />{/if}
{#if selectedId}
  <TracksAddDialog bind:open={addOpen} trackIds={chosenShown} source={selectedId} onDone={() => (chosen = new Set())} />
{/if}

<ConfirmDialog
  bind:open={confirmOpen}
  title={isLiked ? t("tracks_unlike_title", { count: toRemove.length }) : t("tracks_remove_title", { count: toRemove.length })}
  description={isLiked
    ? t("tracks_unlike_description", { count: toRemove.length, track: removeName })
    : t("tracks_remove_many_description", { count: toRemove.length, track: removeName, playlist: selected?.name ?? "" })}
  confirmLabel={isLiked ? t("library_unlike") : t("common_remove")}
  onConfirm={() => selectedId && remove.mutate({ source: selectedId, ids: toRemove })}
/>

<script lang="ts">
  // Sort a playlist on Spotify itself, by rules the user picks (most
  // important first). Songs are moved, not re-added: their "added" dates stay.
  // The last rules are remembered; the sort can be undone (this session).
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import { toast } from "svelte-sonner";
  import ArrowDownIcon from "@lucide/svelte/icons/arrow-down";
  import ArrowUpIcon from "@lucide/svelte/icons/arrow-up";
  import LoaderIcon from "@lucide/svelte/icons/loader-circle";
  import PlusIcon from "@lucide/svelte/icons/plus";
  import XIcon from "@lucide/svelte/icons/x";
  import Cover from "$lib/components/Cover.svelte";
  import { Button } from "$lib/components/ui/button";
  import * as Dialog from "$lib/components/ui/dialog";
  import { Progress } from "$lib/components/ui/progress";
  import * as Select from "$lib/components/ui/select";
  import { api, type LibraryTrack, type SortCriterion } from "$lib/api.gen";
  import { joinArtists } from "$lib/format";
  import { t } from "$lib/i18n/index.svelte";
  import { SPOTIFY_SORT_KEYS, spotifySortPreview, type SpotifySortKey } from "$lib/library";
  import { invalidateLibrary, keys } from "$lib/queries";
  import { cn } from "$lib/utils";

  let {
    open = $bindable(false),
    playlistId,
    playlistName,
    entries,
  }: { open?: boolean; playlistId: string; playlistName: string; entries: LibraryTrack[] } = $props();

  const STORE = "spotishortcut.sortRules";
  const MAX_RULES = 4;
  type PresetId = "artist_album" | "newest_added" | "least_recent" | "most_played" | "release" | "shuffle";
  const PRESETS: { id: PresetId; rules: SortCriterion[] }[] = [
    { id: "artist_album", rules: [{ key: "artist", descending: false }, { key: "album", descending: false }, { key: "title", descending: false }] },
    { id: "newest_added", rules: [{ key: "added", descending: true }] },
    { id: "least_recent", rules: [{ key: "last_played", descending: false }] },
    { id: "most_played", rules: [{ key: "plays", descending: true }, { key: "last_played", descending: true }] },
    { id: "release", rules: [{ key: "release", descending: false }, { key: "album", descending: false }] },
    { id: "shuffle", rules: [{ key: "shuffle", descending: false }] },
  ];

  function load(): SortCriterion[] {
    try {
      const saved = JSON.parse(localStorage.getItem(STORE) ?? "null");
      if (Array.isArray(saved) && saved.length && saved.every((r) => SPOTIFY_SORT_KEYS.includes(r?.key))) return saved;
    } catch { /* use the default */ }
    return PRESETS[0].rules;
  }
  let rules = $state<SortCriterion[]>(load());
  const shuffle = $derived(rules.some((r) => r.key === "shuffle"));
  const preview = $derived(spotifySortPreview(entries, rules).slice(0, 6));
  const usesRelease = $derived(rules.some((r) => r.key === "release"));

  const setKey = (i: number, key: SpotifySortKey) => (rules[i] = { ...rules[i], key });
  const flip = (i: number) => (rules[i] = { ...rules[i], descending: !rules[i].descending });
  const remove = (i: number) => (rules = rules.filter((_, j) => j !== i));
  const add = () => {
    const unused = SPOTIFY_SORT_KEYS.find((k) => k !== "shuffle" && !rules.some((r) => r.key === k)) ?? "title";
    rules = [...rules.filter((r) => r.key !== "shuffle"), { key: unused, descending: false }];
  };
  const preset = (p: SortCriterion[]) => (rules = p.map((r) => ({ ...r })));

  // Progress, while Spotify is being updated (one call per move).
  const client = useQueryClient();
  const sort = createMutation(() => ({
    mutationFn: () => api.playlist_sort(playlistId, $state.snapshot(rules)),
    onMutate: () => localStorage.setItem(STORE, JSON.stringify($state.snapshot(rules))),
    onSuccess: (result) => {
      open = false;
      if (result.moves) {
        toast.success(t("sort_done", { name: playlistName, moves: result.moves }), {
          duration: 10000,
          action: { label: t("sort_undo"), onClick: () => undo.mutate() },
        });
      } else toast.info(t("sort_already", { name: playlistName }));
    },
    onSettled: refresh,
  }));
  const undo = createMutation(() => ({
    mutationFn: () => api.playlist_sort_undo(playlistId),
    onSettled: refresh,
  }));
  function refresh() {
    invalidateLibrary();
    client.invalidateQueries({ queryKey: keys.library(playlistId) });
    client.invalidateQueries({ queryKey: keys.libraryInfo });
  }
  const progress = createQuery(() => ({
    queryKey: ["sortProgress"],
    queryFn: api.sort_progress,
    enabled: sort.isPending,
    refetchInterval: 400,
  }));
  const p = $derived(progress.data);
</script>

<Dialog.Root bind:open={() => open, (v) => { if (!sort.isPending) open = v; }}>
  <Dialog.Content class="max-w-md">
    <Dialog.Header>
      <Dialog.Title>{t("sort_title", { name: playlistName })}</Dialog.Title>
      <Dialog.Description>{t("sort_description")}</Dialog.Description>
    </Dialog.Header>

    <div class="flex flex-wrap gap-1.5">
      {#each PRESETS as pr (pr.id)}
        <button type="button" onclick={() => preset(pr.rules)} disabled={sort.isPending}
          class="rounded-full border px-2.5 py-0.5 text-xs text-muted-foreground transition-colors hover:border-primary/50 hover:text-foreground">
          {t(`sort_preset_${pr.id}`)}
        </button>
      {/each}
    </div>

    <ol class="space-y-1.5">
      {#each rules as rule, i (i)}
        <li class="flex items-center gap-2">
          <span class="w-12 shrink-0 text-xs text-muted-foreground">{i === 0 ? t("sort_by") : t("sort_then")}</span>
          <Select.Root type="single" value={rule.key} onValueChange={(v) => setKey(i, v as SpotifySortKey)} disabled={sort.isPending}>
            <Select.Trigger size="sm" class="min-w-0 flex-1">{t(`sort_key_${rule.key}`)}</Select.Trigger>
            <Select.Content>
              {#each SPOTIFY_SORT_KEYS as k (k)}
                {#if k !== "shuffle" || rules.length === 1}<Select.Item value={k} label={t(`sort_key_${k}`)} />{/if}
              {/each}
            </Select.Content>
          </Select.Root>
          {#if rule.key !== "shuffle"}
            <Button variant="outline" size="sm" class="w-28 justify-start" onclick={() => flip(i)} disabled={sort.isPending}>
              {#if rule.descending}<ArrowDownIcon />{:else}<ArrowUpIcon />{/if}
              {t(`sort_dir_${["title", "artist", "album"].includes(rule.key) ? "text" : "value"}_${rule.descending ? "desc" : "asc"}`)}
            </Button>
          {/if}
          <Button variant="ghost" size="icon-sm" aria-label={t("common_remove")} disabled={rules.length === 1 || sort.isPending}
            onclick={() => remove(i)}><XIcon /></Button>
        </li>
      {/each}
    </ol>
    {#if !shuffle && rules.length < MAX_RULES}
      <Button variant="ghost" size="sm" class="self-start text-muted-foreground" onclick={add} disabled={sort.isPending}>
        <PlusIcon /> {t("sort_add_rule")}
      </Button>
    {/if}

    <div class="rounded-lg border bg-muted/20 p-2">
      <p class="mb-1.5 px-1 text-[11px] tracking-wide text-muted-foreground uppercase">{t("sort_preview")}</p>
      {#if shuffle}
        <p class="px-1 py-2 text-xs text-muted-foreground">{t("sort_preview_shuffle")}</p>
      {:else}
        <ul class="space-y-1">
          {#each preview as e, i (e.track.id + i)}
            <li class="flex min-w-0 items-center gap-2 text-xs">
              <span class="w-4 text-right text-muted-foreground tabular-nums">{i + 1}</span>
              <Cover src={e.track.album?.image_url} class="size-6 rounded" />
              <span class="min-w-0 flex-1 truncate">{e.track.name}
                <span class="text-muted-foreground"> · {joinArtists(e.track)}</span></span>
            </li>
          {/each}
        </ul>
        {#if usesRelease}<p class="mt-1.5 px-1 text-[11px] text-muted-foreground">{t("sort_preview_release")}</p>{/if}
      {/if}
    </div>

    {#if sort.isPending}
      <div class="space-y-1">
        <Progress value={p && p.total ? (p.done / p.total) * 100 : null} />
        <p class="text-xs text-muted-foreground tabular-nums">
          {p && p.total ? t("sort_progress", { done: p.done, total: p.total }) : t("sort_reading")}
        </p>
      </div>
    {/if}

    <Dialog.Footer>
      <Button variant="ghost" onclick={() => (open = false)} disabled={sort.isPending}>{t("common_cancel")}</Button>
      <Button onclick={() => sort.mutate()} disabled={sort.isPending || !entries.length}
        class={cn(sort.isPending && "cursor-wait")}>
        {#if sort.isPending}<LoaderIcon class="animate-spin" />{/if}
        {t("sort_apply")}
      </Button>
    </Dialog.Footer>
  </Dialog.Content>
</Dialog.Root>

<script lang="ts">
  // Liked Songs -> playlists, split by when a song was liked, its artist, its
  // release date, how long ago it was played, or into fixed-size parts.
  // Options on top, a live preview below; nothing changes on Spotify until "Create".
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import { untrack } from "svelte";
  import CheckIcon from "@lucide/svelte/icons/check";
  import LoaderIcon from "@lucide/svelte/icons/loader-circle";
  import RefreshIcon from "@lucide/svelte/icons/refresh-cw";
  import { Button } from "$lib/components/ui/button";
  import * as Dialog from "$lib/components/ui/dialog";
  import { Input } from "$lib/components/ui/input";
  import { Label } from "$lib/components/ui/label";
  import { Switch } from "$lib/components/ui/switch";
  import { api, type Hemisphere, type LikedOptions, type LikedPeriod, type LikedSplit } from "$lib/api.gen";
  import * as Select from "$lib/components/ui/select";
  import { errorText, i18n, t } from "$lib/i18n/index.svelte";
  import { invalidateLibrary } from "$lib/queries";
  import { cn } from "$lib/utils";

  let { open = $bindable(false) }: { open?: boolean } = $props();

  const client = useQueryClient();
  const SPLITS: LikedSplit[] = ["date", "artist", "release", "listening", "count"];
  const PERIODS: LikedPeriod[] = ["week", "month", "season", "quarter", "half", "year", "decade"];
  const RELEASE_PERIODS: LikedPeriod[] = ["year", "decade"];
  // Placeholders per split (same as app/liked_playlists.py allowed_tokens).
  const DATE_TOKENS: Record<LikedPeriod, string[]> = {
    week: ["year", "week", "month", "month_name"],
    month: ["year", "month", "month_name"],
    season: ["year", "season"],
    quarter: ["year", "quarter"],
    half: ["year", "half"],
    year: ["year"],
    decade: ["decade"],
  };
  function tokens(o: LikedOptions): string[] {
    if (o.split === "date") return DATE_TOKENS[o.period];
    if (o.split === "release") return o.period === "decade" ? ["decade"] : ["year", "decade"];
    return { artist: ["artist"], listening: ["listened"], count: ["part", "parts"] }[o.split];
  }
  const DATE_EXAMPLES: Record<LikedPeriod, string> = {
    week: "{year} {week}",
    month: "{year}-{month} {month_name}",
    season: "{year} - {season}",
    quarter: "{year} {quarter}",
    half: "{year} {half}",
    year: "Liked in {year}",
    decade: "Liked in the {decade}",
  };
  function example(o: LikedOptions): string {
    if (o.split === "date") return DATE_EXAMPLES[o.period];
    if (o.split === "release") return o.period === "decade" ? "Released in the {decade}" : "Released in {year}";
    return { artist: "{artist}", listening: "Liked · {listened}", count: "Liked songs {part}/{parts}" }[o.split];
  }
  let filtersOpen = $state(false);

  // Options: loaded once (last used), then edited here. The preview follows
  // them with a short delay while typing.
  const saved = createQuery(() => ({ queryKey: ["likedOptions"], queryFn: api.liked_options, staleTime: Infinity }));
  let options = $state<LikedOptions | null>(null);
  $effect(() => {
    if (saved.data && !untrack(() => options)) options = { ...saved.data };
  });
  let settled = $state<LikedOptions | null>(null);
  $effect(() => {
    const current = options && { ...options };
    const timer = setTimeout(() => (settled = current), 350);
    return () => clearTimeout(timer);
  });

  const previewKey = $derived(["likedPreview", JSON.stringify(settled)]);
  const preview = createQuery(() => ({
    queryKey: previewKey,
    queryFn: () => api.liked_preview(settled!, false),
    enabled: open && !!settled,
    placeholderData: (previous) => previous,
    retry: false,
    staleTime: 60_000,
  }));
  const reload = createMutation(() => ({
    mutationFn: () => api.liked_preview(options!, true),
    onSuccess: (data) => {
      client.removeQueries({ queryKey: ["likedPreview"] });
      client.setQueryData(["likedPreview", JSON.stringify(options)], data);
      settled = options && { ...options };
    },
  }));

  // Every group with something to add starts ticked; untick to skip.
  let skipped = $state(new Set<string>());
  const groups = $derived(preview.data?.groups ?? []);
  const chosen = $derived(groups.filter((g) => g.new_count > 0 && !skipped.has(g.name)));
  const songsToAdd = $derived(chosen.reduce((n, g) => n + g.new_count, 0));
  function toggle(name: string) {
    const next = new Set(skipped);
    if (!next.delete(name)) next.add(name);
    skipped = next;
  }

  const create = createMutation(() => ({
    mutationFn: () => api.liked_create(settled!, chosen.map((g) => g.name)),
    onSuccess: () => {
      invalidateLibrary();
      client.removeQueries({ queryKey: ["likedPreview"] });
      open = false;
    },
  }));

  const monthYear = $derived(new Intl.DateTimeFormat(i18n.locale, { month: "short", year: "numeric" }));
  const range = (from: string, to: string) => {
    const [a, b] = [monthYear.format(new Date(from)), monthYear.format(new Date(to))];
    return a === b ? a : `${a} – ${b}`;
  };

  function insertToken(token: string) {
    if (options) options.template = `${options.template.trimEnd()} {${token}}`.trimStart();
  }
  /** Change options. A template still equal to the example follows the new split;
   *  a custom one is kept unless it uses placeholders the new split lacks. */
  function change(patch: Partial<LikedOptions>) {
    if (!options) return;
    const next = { ...options, ...patch };
    if (next.split === "release" && !RELEASE_PERIODS.includes(next.period)) next.period = "year";
    const fits = [...next.template.matchAll(/\{(\w+)\}/g)].every((m) => tokens(next).includes(m[1]));
    const keep = fits && next.template.trim() && next.template !== example(options);
    options = { ...next, template: keep ? next.template : example(next) };
  }
  const setPeriod = (period: LikedPeriod) => change({ period });
  const filtersActive = $derived(!!options && (options.min_songs > 1 || !!options.liked_from || !!options.liked_to));
  const HEMISPHERES: Hemisphere[] = ["north", "south"];
</script>

{#snippet segmented<T extends string>(values: T[], current: T, label: (v: T) => string, pick: (v: T) => void)}
  <div class="inline-flex rounded-lg border bg-muted/40 p-0.5">
    {#each values as v (v)}
      <button type="button" onclick={() => pick(v)}
        class={cn("rounded-md px-3 py-1 text-sm transition-colors",
          v === current ? "bg-background font-medium text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
        {label(v)}
      </button>
    {/each}
  </div>
{/snippet}

<Dialog.Root bind:open>
  <Dialog.Content class="max-h-[90vh] overflow-y-auto sm:max-w-xl">
    <Dialog.Header>
      <Dialog.Title>{t("liked_title")}</Dialog.Title>
      <Dialog.Description>{t("liked_description")}</Dialog.Description>
    </Dialog.Header>

    {#if options}
      <div class="space-y-4">
        <div class="space-y-1.5">
          <Label>{t("liked_split_by")}</Label>
          {@render segmented(SPLITS, options.split, (s) => t(`liked_split_${s}`), (split) => change({ split }))}
          <p class="text-xs text-muted-foreground">{t(`liked_split_${options.split}_hint`)}</p>
        </div>

        {#if options.split === "date" || options.split === "release" || options.split === "count"}
          <div class="flex flex-wrap items-center gap-2">
            {#if options.split === "count"}
              <Label for="liked-part-size" class="text-sm">{t("liked_part_size")}</Label>
              <Input id="liked-part-size" type="number" min="1" max="10000" class="w-24"
                value={options.part_size} oninput={(e) => change({ part_size: Math.max(1, Number(e.currentTarget.value) || 1) })} />
            {:else}
              <Label class="text-sm">{t("liked_group_by")}</Label>
              <Select.Root type="single" value={options.period} onValueChange={(v) => setPeriod(v as LikedPeriod)}>
                <Select.Trigger size="sm" class="w-36">{t(`liked_period_${options.period}`)}</Select.Trigger>
                <Select.Content>
                  {#each options.split === "release" ? RELEASE_PERIODS : PERIODS as p (p)}
                    <Select.Item value={p} label={t(`liked_period_${p}`)} />
                  {/each}
                </Select.Content>
              </Select.Root>
              {#if options.split === "date" && options.period === "season"}
                {@render segmented(HEMISPHERES, options.hemisphere, (h) => t(`liked_hemisphere_${h}`),
                  (h) => options && (options.hemisphere = h))}
              {/if}
            {/if}
          </div>
          {#if options.split === "date" && options.period === "season"}<p class="-mt-2 text-xs text-muted-foreground">{t("liked_season_hint")}</p>{/if}
        {/if}

        <div class="rounded-lg border">
          <button type="button" class="flex w-full items-center justify-between px-3 py-2 text-sm" onclick={() => (filtersOpen = !filtersOpen)}>
            <span class="font-medium">{t("liked_filters")}{#if filtersActive}<span class="ml-1.5 text-xs text-primary">●</span>{/if}</span>
            <span class="text-xs text-muted-foreground">{filtersOpen ? "▴" : "▾"}</span>
          </button>
          {#if filtersOpen}
            <div class="grid grid-cols-2 gap-3 border-t px-3 py-3 text-sm">
              <label class="space-y-1">
                <span class="block text-xs text-muted-foreground">{t("liked_from")}</span>
                <Input type="date" value={options.liked_from ?? ""} oninput={(e) => change({ liked_from: e.currentTarget.value || null })} />
              </label>
              <label class="space-y-1">
                <span class="block text-xs text-muted-foreground">{t("liked_to")}</span>
                <Input type="date" value={options.liked_to ?? ""} oninput={(e) => change({ liked_to: e.currentTarget.value || null })} />
              </label>
              <label class="col-span-2 flex items-center justify-between gap-3">
                <span>
                  <span class="block">{t("liked_min_songs")}</span>
                  <span class="block text-xs text-muted-foreground">{t("liked_min_songs_hint")}</span>
                </span>
                <Input type="number" min="1" max="1000" class="w-20" value={options.min_songs}
                  oninput={(e) => change({ min_songs: Math.max(1, Number(e.currentTarget.value) || 1) })} />
              </label>
            </div>
          {/if}
        </div>

        <div class="space-y-1.5">
          <Label for="liked-template">{t("liked_name")}</Label>
          <Input id="liked-template" bind:value={options.template} class="font-mono" spellcheck={false} />
          <div class="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
            {t("liked_tokens")}
            {#each tokens(options) as token (token)}
              <button type="button" class="rounded border bg-muted/50 px-1.5 py-0.5 font-mono hover:bg-accent hover:text-foreground"
                onclick={() => insertToken(token)}>{`{${token}}`}</button>
            {/each}
          </div>
        </div>

        <label class="flex cursor-pointer items-center justify-between gap-4 text-sm">
          <span>
            <span class="block font-medium">{t("liked_public")}</span>
            <span class="block text-xs text-muted-foreground">{t("liked_public_hint")}</span>
          </span>
          <Switch bind:checked={options.public} />
        </label>
      </div>
    {/if}

    <div class="flex flex-col gap-2 border-t pt-3">
      <div class="flex items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>
          {#if preview.data}{t("liked_total", { count: preview.data.total })}{/if}
        </span>
        <Button variant="ghost" size="xs" disabled={reload.isPending || !options} onclick={() => reload.mutate()}>
          <RefreshIcon class={cn(reload.isPending && "animate-spin")} /> {t("liked_reload")}
        </Button>
      </div>

      {#if preview.error}
        <p class="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">{errorText(preview.error)}</p>
      {:else if !preview.data}
        <div class="flex items-center gap-2 py-6 text-sm text-muted-foreground">
          <LoaderIcon class="size-4 animate-spin" /> {t("liked_loading")}
        </div>
      {:else}
        <ul class={cn("-mx-1 max-h-72 min-h-24 overflow-y-auto px-1", preview.isFetching && "opacity-60")}>
          {#each groups as g (g.name)}
            {@const done = g.new_count === 0}
            {@const on = !done && !skipped.has(g.name)}
            <li>
              <label class={cn("flex items-center gap-3 rounded-md px-2 py-1.5", done ? "opacity-60" : "cursor-pointer hover:bg-accent/60")}>
                <input type="checkbox" class="size-4 accent-primary" checked={on} disabled={done} onchange={() => toggle(g.name)} />
                <span class="min-w-0 flex-1">
                  <span class="block truncate text-sm font-medium">{g.name}</span>
                  <span class="block text-xs text-muted-foreground">
                    {options?.split === "date" ? range(g.first_added, g.last_added) : t("liked_song_count", { count: g.count })}
                  </span>
                </span>
                <span class="shrink-0 text-right text-xs">
                  {#if !g.playlist_id}
                    <span class="text-primary">{t("liked_new_playlist", { count: g.count })}</span>
                  {:else if done}
                    <span class="inline-flex items-center gap-1 text-muted-foreground"><CheckIcon class="size-3.5" /> {t("liked_up_to_date")}</span>
                  {:else}
                    <span>{t("liked_fill_up", { count: g.new_count })}</span>
                  {/if}
                </span>
              </label>
            </li>
          {/each}
        </ul>
      {/if}
    </div>

    <Dialog.Footer>
      <Button variant="ghost" onclick={() => (open = false)}>{t("common_cancel")}</Button>
      <Button disabled={!chosen.length || create.isPending || preview.isFetching} onclick={() => create.mutate()}>
        {#if create.isPending}<LoaderIcon class="animate-spin" />{/if}
        {t("liked_create", { count: songsToAdd })}
      </Button>
    </Dialog.Footer>
  </Dialog.Content>
</Dialog.Root>

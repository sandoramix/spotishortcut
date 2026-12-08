<script lang="ts">
  // Every song of one playlist: add them all to Liked Songs / another playlist,
  // or remove them all from there (or from this playlist itself: empty it).
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import HeartIcon from "@lucide/svelte/icons/heart";
  import LoaderIcon from "@lucide/svelte/icons/loader-circle";
  import Cover from "$lib/components/Cover.svelte";
  import { Button } from "$lib/components/ui/button";
  import * as Dialog from "$lib/components/ui/dialog";
  import { api, type PlaylistSummary } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { invalidateLibrary, keys, queries } from "$lib/queries";
  import { cn } from "$lib/utils";

  let { open = $bindable(false), playlist }: { open?: boolean; playlist: PlaylistSummary } = $props();

  const LIKED = "liked";
  const client = useQueryClient();
  const list = createQuery(() => queries.playlists());

  let add = $state(true);
  let target = $state<string>(LIKED);
  // Removing from the playlist itself is "empty it"; adding to itself is pointless.
  const others = $derived((list.data ?? []).filter((p) => p.id !== playlist.id).toSorted((a, b) => a.name.localeCompare(b.name)));
  $effect(() => {
    if (add && target === playlist.id) target = LIKED;
  });
  const targetName = $derived(
    target === LIKED ? t("bulk_liked") : (list.data?.find((p) => p.id === target)?.name ?? ""),
  );

  const apply = createMutation(() => ({
    mutationFn: () => api.playlist_bulk(playlist.id, target, add),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: keys.library(playlist.id) });
      if (target !== LIKED) client.invalidateQueries({ queryKey: keys.library(target) });
      client.invalidateQueries({ queryKey: keys.libraryInfo });
      invalidateLibrary();
      open = false;
    },
  }));
</script>

{#snippet option(id: string, name: string, image: string | null, Icon?: typeof HeartIcon)}
  <label class={cn("flex cursor-pointer items-center gap-3 rounded-md px-2 py-1.5 hover:bg-accent/60", target === id && "bg-accent")}>
    <input type="radio" name="bulk-target" class="size-4 accent-primary" checked={target === id} onchange={() => (target = id)} />
    {#if Icon}
      <span class="grid size-8 place-items-center rounded bg-primary/15 text-primary"><Icon class="size-4 fill-current" /></span>
    {:else}
      <Cover src={image} class="size-8" />
    {/if}
    <span class="truncate text-sm">{name}</span>
  </label>
{/snippet}

<Dialog.Root bind:open>
  <Dialog.Content class="flex max-h-[85vh] flex-col sm:max-w-md">
    <Dialog.Header>
      <Dialog.Title>{t("bulk_title", { name: playlist.name })}</Dialog.Title>
      <Dialog.Description>{t("bulk_description")}</Dialog.Description>
    </Dialog.Header>

    <div class="inline-flex self-start rounded-lg border bg-muted/40 p-0.5">
      {#each [true, false] as mode (mode)}
        <button type="button" onclick={() => (add = mode)}
          class={cn("rounded-md px-3 py-1 text-sm transition-colors",
            add === mode ? "bg-background font-medium text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
          {mode ? t("bulk_add") : t("bulk_remove")}
        </button>
      {/each}
    </div>

    <div class="-mx-1 min-h-0 flex-1 space-y-0.5 overflow-y-auto px-1">
      {@render option(LIKED, t("bulk_liked"), null, HeartIcon)}
      {#if !add}{@render option(playlist.id, t("bulk_this_playlist"), playlist.image_url)}{/if}
      {#each others as p (p.id)}{@render option(p.id, p.name, p.image_url)}{/each}
    </div>
    <p class="text-xs text-muted-foreground">{t("bulk_only_changes")}</p>

    <Dialog.Footer>
      <Button variant="ghost" onclick={() => (open = false)}>{t("common_cancel")}</Button>
      <Button variant={add ? "default" : "destructive"} disabled={apply.isPending || !playlist.track_count}
        onclick={() => apply.mutate()}>
        {#if apply.isPending}<LoaderIcon class="animate-spin" />{/if}
        {#if !add && target === playlist.id}{t("bulk_empty")}
        {:else if add}{t("bulk_apply_add", { target: targetName })}
        {:else}{t("bulk_apply_remove", { target: targetName })}{/if}
      </Button>
    </Dialog.Footer>
  </Dialog.Content>
</Dialog.Root>

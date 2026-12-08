<script lang="ts">
  // The chosen songs: add them to a new playlist, Liked Songs or a playlist.
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import { toast } from "svelte-sonner";
  import HeartIcon from "@lucide/svelte/icons/heart";
  import LoaderIcon from "@lucide/svelte/icons/loader-circle";
  import PlusIcon from "@lucide/svelte/icons/plus";
  import Cover from "$lib/components/Cover.svelte";
  import { Button } from "$lib/components/ui/button";
  import * as Dialog from "$lib/components/ui/dialog";
  import { Input } from "$lib/components/ui/input";
  import { api } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { LIKED } from "$lib/library";
  import { invalidateLibrary, keys, queries } from "$lib/queries";
  import { cn } from "$lib/utils";

  let {
    open = $bindable(false),
    trackIds,
    source,
    onDone,
  }: { open?: boolean; trackIds: string[]; source: string; onDone?: () => void } = $props();

  const NEW = "";
  const client = useQueryClient();
  const list = createQuery(() => queries.playlists());
  const others = $derived((list.data ?? []).filter((p) => p.id !== source).toSorted((a, b) => a.name.localeCompare(b.name)));

  let target = $state<string>(NEW);
  let name = $state("");
  $effect(() => {
    if (open) name = t("tracks_new_default");
  });

  const apply = createMutation(() => ({
    mutationFn: () => api.tracks_add(trackIds, target, target === NEW ? name.trim() : null),
    onSuccess: (r) => {
      toast.success(t("tracks_added", { count: r.added, target: r.target }));
      client.invalidateQueries({ queryKey: keys.library(target === NEW ? "" : target) });
      client.invalidateQueries({ queryKey: keys.libraryInfo });
      invalidateLibrary();
      open = false;
      onDone?.();
    },
  }));
</script>

{#snippet option(id: string, label: string, image: string | null, Icon?: typeof HeartIcon)}
  <label class={cn("flex cursor-pointer items-center gap-3 rounded-md px-2 py-1.5 hover:bg-accent/60", target === id && "bg-accent")}>
    <input type="radio" name="add-target" class="size-4 accent-primary" checked={target === id} onchange={() => (target = id)} />
    {#if Icon}
      <span class="grid size-8 place-items-center rounded bg-primary/15 text-primary"><Icon class="size-4" /></span>
    {:else}
      <Cover src={image} class="size-8" />
    {/if}
    <span class="truncate text-sm">{label}</span>
  </label>
{/snippet}

<Dialog.Root bind:open>
  <Dialog.Content class="flex max-h-[85vh] flex-col sm:max-w-md">
    <Dialog.Header>
      <Dialog.Title>{t("tracks_add_title", { count: trackIds.length })}</Dialog.Title>
      <Dialog.Description>{t("tracks_add_description")}</Dialog.Description>
    </Dialog.Header>

    <div class="-mx-1 min-h-0 flex-1 space-y-0.5 overflow-y-auto px-1">
      {@render option(NEW, t("tracks_new_playlist"), null, PlusIcon)}
      {#if target === NEW}
        <div class="pb-2 pl-9"><Input bind:value={name} maxlength={100} aria-label={t("tracks_new_playlist")} /></div>
      {/if}
      {#if source !== LIKED}{@render option(LIKED, t("bulk_liked"), null, HeartIcon)}{/if}
      {#each others as p (p.id)}{@render option(p.id, p.name, p.image_url)}{/each}
    </div>
    <p class="text-xs text-muted-foreground">{t("bulk_only_changes")}</p>

    <Dialog.Footer>
      <Button variant="ghost" onclick={() => (open = false)}>{t("common_cancel")}</Button>
      <Button disabled={apply.isPending || !trackIds.length || (target === NEW && !name.trim())} onclick={() => apply.mutate()}>
        {#if apply.isPending}<LoaderIcon class="animate-spin" />{/if}
        {t("tracks_add_apply", { count: trackIds.length })}
      </Button>
    </Dialog.Footer>
  </Dialog.Content>
</Dialog.Root>

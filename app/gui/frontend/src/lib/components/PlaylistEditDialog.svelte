<script lang="ts">
  // Create a playlist, or edit one's name / description / visibility.
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import LoaderIcon from "@lucide/svelte/icons/loader-circle";
  import { Button } from "$lib/components/ui/button";
  import * as Dialog from "$lib/components/ui/dialog";
  import { Input } from "$lib/components/ui/input";
  import { Switch } from "$lib/components/ui/switch";
  import { api, type PlaylistDetails } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { invalidateLibrary, keys } from "$lib/queries";

  let {
    open = $bindable(false),
    playlistId = null,
    onCreated,
  }: {
    open?: boolean;
    /** null: create a new playlist. */
    playlistId?: string | null;
    onCreated?: (id: string) => void;
  } = $props();

  const client = useQueryClient();
  const details = createQuery(() => ({
    queryKey: ["playlistDetails", playlistId],
    queryFn: () => api.playlist_details(playlistId!),
    enabled: open && !!playlistId,
    staleTime: 0,
  }));

  let form = $state<PlaylistDetails>({ name: "", description: "", public: false });
  // Fill the form when the dialog opens (and when the details arrive).
  $effect(() => {
    if (!open) return;
    if (!playlistId) form = { name: "", description: "", public: false };
    else if (details.data) form = { ...details.data };
  });

  const save = createMutation(() => ({
    mutationFn: () => (playlistId ? api.playlist_update(playlistId, form).then(() => playlistId!) : api.playlist_create(form)),
    onSuccess: (id) => {
      client.invalidateQueries({ queryKey: keys.playlists });
      client.invalidateQueries({ queryKey: ["playlistDetails", id] });
      invalidateLibrary();
      if (!playlistId) onCreated?.(id);
      open = false;
    },
  }));
  const loading = $derived(!!playlistId && details.isPending);
</script>

<Dialog.Root bind:open>
  <Dialog.Content class="sm:max-w-md">
    <Dialog.Header>
      <Dialog.Title>{playlistId ? t("playlist_edit_title") : t("playlist_new_title")}</Dialog.Title>
    </Dialog.Header>
    <form class="space-y-4" onsubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <label class="block space-y-1.5 text-sm">
        <span class="font-medium">{t("playlist_name")}</span>
        <Input bind:value={form.name} maxlength={100} disabled={loading} required />
      </label>
      <label class="block space-y-1.5 text-sm">
        <span class="font-medium">{t("playlist_description")}</span>
        <textarea bind:value={form.description} maxlength={300} rows={3} disabled={loading}
          class="w-full resize-none rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-50"
          placeholder={t("playlist_description_placeholder")}></textarea>
      </label>
      <label class="flex cursor-pointer items-center justify-between gap-4 text-sm">
        <span>
          <span class="block font-medium">{t("playlist_public")}</span>
          <span class="block text-xs text-muted-foreground">{t("playlist_public_hint")}</span>
        </span>
        <Switch checked={form.public} disabled={loading} onCheckedChange={(v) => (form.public = v)} />
      </label>
      <Dialog.Footer>
        <Button type="button" variant="ghost" onclick={() => (open = false)}>{t("common_cancel")}</Button>
        <Button type="submit" disabled={save.isPending || loading || !form.name.trim()}>
          {#if save.isPending}<LoaderIcon class="animate-spin" />{/if}
          {playlistId ? t("common_save") : t("playlist_create")}
        </Button>
      </Dialog.Footer>
    </form>
  </Dialog.Content>
</Dialog.Root>

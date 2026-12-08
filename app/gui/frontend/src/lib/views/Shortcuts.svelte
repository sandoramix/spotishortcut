<script lang="ts">
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import FileIcon from "@lucide/svelte/icons/file-code";
  import KeyboardIcon from "@lucide/svelte/icons/keyboard";
  import PencilIcon from "@lucide/svelte/icons/pencil";
  import PlusIcon from "@lucide/svelte/icons/plus";
  import TrashIcon from "@lucide/svelte/icons/trash-2";
  import ConfirmDialog from "$lib/components/ConfirmDialog.svelte";
  import HotkeyKeys from "$lib/components/HotkeyKeys.svelte";
  import { Badge } from "$lib/components/ui/badge";
  import { Button } from "$lib/components/ui/button";
  import * as Empty from "$lib/components/ui/empty";
  import * as Tooltip from "$lib/components/ui/tooltip";
  import { api } from "$lib/api.gen";
  import { hotkeyText } from "$lib/format";
  import { cn } from "$lib/utils";
  import { actionLabel, t } from "$lib/i18n/index.svelte";
  import { keys, queries } from "$lib/queries";
  import { editShortcut, newShortcut } from "$lib/shortcutEditor.svelte";

  const client = useQueryClient();
  const query = createQuery(() => queries.shortcuts());

  let deleteIndex = $state<number | null>(null);
  let confirmOpen = $state(false);

  const remove = createMutation(() => ({
    mutationFn: (index: number) => api.save_shortcuts(query.data!.shortcuts.filter((_, i) => i !== index)),
    onSettled: () => client.invalidateQueries({ queryKey: keys.shortcuts }),
  }));

  const playlistOf = (id: string | null) => query.data?.playlists.find((p) => p.id === id)?.name ?? id ?? "";
  const toDelete = $derived(deleteIndex === null ? null : query.data?.shortcuts[deleteIndex]);

  // Flash the shortcut that just ran, so you can see a hotkey work.
  let ran = $state<{ action: string; hotkey: string; playlist_id: string | null } | null>(null);
  $effect(() => {
    let seen = Date.now() / 1000;
    let clear: ReturnType<typeof setTimeout> | undefined;
    const poll = setInterval(async () => {
      const last = await api.last_shortcut().catch(() => null);
      if (!last || last.time <= seen) return;
      seen = last.time;
      ran = last;
      clearTimeout(clear);
      clear = setTimeout(() => (ran = null), 1500);
    }, 400);
    return () => { clearInterval(poll); clearTimeout(clear); };
  });
  const justRan = (s: { action: string; hotkey: string; playlist_id: string | null }) =>
    !!ran && ran.action === s.action && ran.hotkey === s.hotkey && (ran.playlist_id ?? null) === (s.playlist_id ?? null);
</script>

<div class="space-y-6 p-8">
  <div class="flex items-start justify-between gap-4">
    <div class="min-w-0">
      <h1 class="text-2xl font-semibold tracking-tight">{t("nav_shortcuts")}</h1>
      <p class="text-sm text-muted-foreground">{t("shortcuts_subtitle")}</p>
      {#if query.data}
        <p class="mt-1 truncate text-xs text-muted-foreground/80">
          {t("shortcuts_config_file")} <code class="selectable">{query.data.config_path}</code>
        </p>
      {/if}
    </div>
    <div class="flex shrink-0 gap-2">
      <Tooltip.Root>
        <Tooltip.Trigger>
          {#snippet child({ props })}
            <Button {...props} variant="ghost" size="sm" onclick={() => api.open_config_file()}><FileIcon /> {t("shortcuts_open_file")}</Button>
          {/snippet}
        </Tooltip.Trigger>
        <Tooltip.Content>{t("shortcuts_open_file_hint")}</Tooltip.Content>
      </Tooltip.Root>
      <Button size="sm" disabled={!query.data} onclick={() => newShortcut()}><PlusIcon /> {t("shortcuts_add")}</Button>
    </div>
  </div>

  {#if query.data}
    {@const data = query.data}
    {#if !data.shortcuts.length}
      <Empty.Root class="surface">
        <Empty.Header>
          <Empty.Media variant="icon"><KeyboardIcon /></Empty.Media>
          <Empty.Title>{t("shortcuts_empty")}</Empty.Title>
          <Empty.Description>{t("shortcuts_empty_hint")}</Empty.Description>
        </Empty.Header>
        <Empty.Content><Button onclick={() => newShortcut()}><PlusIcon /> {t("shortcuts_add")}</Button></Empty.Content>
      </Empty.Root>
    {:else}
      <ul class="surface divide-y overflow-hidden">
        {#each data.shortcuts as s, i (i)}
          {@const needsPlaylist = data.actions.find((a) => a.id === s.action)?.needs_playlist}
          <li class={cn("group flex items-center gap-4 px-4 py-3 transition-colors duration-300 hover:bg-accent/40", justRan(s) && "bg-primary/15")}>
            <div class="min-w-0 flex-1">
              <div class="truncate text-sm font-medium">{actionLabel(s.action)}</div>
              {#if needsPlaylist}
                <div class="truncate text-xs text-muted-foreground">{playlistOf(s.playlist_id)}</div>
              {/if}
            </div>
            {#if justRan(s)}
              <Badge variant="outline" class="border-primary/40 text-primary">{t("shortcuts_ran")}</Badge>
            {/if}
            {#if data.warnings[s.hotkey]}
              <Tooltip.Root>
                <Tooltip.Trigger><Badge variant="outline" class="border-warning/40 text-warning">{t("shortcuts_warn_badge")}</Badge></Tooltip.Trigger>
                <Tooltip.Content>{data.warnings[s.hotkey] === "typing" ? t("shortcuts_warn_typing") : t("shortcuts_warn_reserved")}</Tooltip.Content>
              </Tooltip.Root>
            {/if}
            {#if data.conflicts.includes(s.hotkey)}
              <Tooltip.Root>
                <Tooltip.Trigger><Badge variant="outline" class="border-warning/40 text-warning">{t("shortcuts_shared")}</Badge></Tooltip.Trigger>
                <Tooltip.Content>{t("shortcuts_shared_hint")}</Tooltip.Content>
              </Tooltip.Root>
            {/if}
            <HotkeyKeys hotkey={s.hotkey} />
            <div class="flex opacity-60 transition-opacity group-hover:opacity-100">
              <Button variant="ghost" size="icon-sm" aria-label={t("common_edit")} onclick={() => editShortcut(i)}><PencilIcon /></Button>
              <Button variant="ghost" size="icon-sm" aria-label={t("common_delete")} class="hover:text-destructive"
                onclick={() => { deleteIndex = i; confirmOpen = true; }}><TrashIcon /></Button>
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  {/if}
</div>

<ConfirmDialog
  bind:open={confirmOpen}
  title={t("shortcuts_delete_title")}
  description={toDelete ? `${actionLabel(toDelete.action)} (${hotkeyText(toDelete.hotkey)})` : ""}
  confirmLabel={t("common_delete")}
  onConfirm={() => deleteIndex !== null && remove.mutate(deleteIndex)}
/>

<script lang="ts">
  // Hotkeys that add the playing song to / remove it from one playlist:
  // shows the existing ones (click to edit) and adds new ones in one click.
  import { createQuery } from "@tanstack/svelte-query";
  import ListMinusIcon from "@lucide/svelte/icons/list-minus";
  import ListPlusIcon from "@lucide/svelte/icons/list-plus";
  import PlusIcon from "@lucide/svelte/icons/plus";
  import HotkeyKeys from "$lib/components/HotkeyKeys.svelte";
  import { Button } from "$lib/components/ui/button";
  import type { ActionId } from "$lib/api.gen";
  import { actionLabel, t } from "$lib/i18n/index.svelte";
  import { queries } from "$lib/queries";
  import { editShortcut, newShortcut } from "$lib/shortcutEditor.svelte";

  let { playlistId }: { playlistId: string } = $props();

  const shortcuts = createQuery(() => queries.shortcuts());
  const ROWS: { action: ActionId; icon: typeof ListPlusIcon }[] = [
    { action: "addToPlaylist", icon: ListPlusIcon },
    { action: "removeFromPlaylist", icon: ListMinusIcon },
  ];

  const bound = (action: ActionId) =>
    (shortcuts.data?.shortcuts ?? [])
      .map((s, index) => ({ ...s, index }))
      .filter((s) => s.action === action && s.playlist_id === playlistId);
</script>

<div class="surface divide-y">
  {#each ROWS as row (row.action)}
    <div class="flex items-center gap-3 px-4 py-2.5">
      <row.icon class="size-4 shrink-0 text-muted-foreground" />
      <span class="min-w-0 flex-1 truncate text-sm">{actionLabel(row.action)}</span>
      {#each bound(row.action) as s (s.index)}
        <button class="rounded-md p-0.5 transition-colors hover:bg-accent" title={t("common_edit")}
          onclick={() => editShortcut(s.index)}>
          <HotkeyKeys hotkey={s.hotkey} />
        </button>
      {/each}
      <Button variant="ghost" size="xs" disabled={!shortcuts.data}
        onclick={() => newShortcut({ action: row.action, playlist_id: playlistId })}>
        <PlusIcon /> {bound(row.action).length ? t("playlists_hotkey_another") : t("playlists_hotkey_set")}
      </Button>
    </div>
  {/each}
</div>

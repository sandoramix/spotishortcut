<script lang="ts">
  import { createMutation, useQueryClient } from "@tanstack/svelte-query";
  import KeyboardIcon from "@lucide/svelte/icons/keyboard";
  import ListMusicIcon from "@lucide/svelte/icons/list-music";
  import LoaderIcon from "@lucide/svelte/icons/loader-circle";
  import MinimizeIcon from "@lucide/svelte/icons/minimize-2";
  import MusicIcon from "@lucide/svelte/icons/music";
  import SettingsIcon from "@lucide/svelte/icons/settings-2";
  import DownloadIcon from "@lucide/svelte/icons/circle-arrow-down";
  import AppLogo from "$lib/components/AppLogo.svelte";
  import * as Avatar from "$lib/components/ui/avatar";
  import { Switch } from "$lib/components/ui/switch";
  import { api, type AppState } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { keys } from "$lib/queries";
  import { ui, type Tab } from "$lib/ui.svelte";
  import { cn } from "$lib/utils";

  let { info }: { info: AppState } = $props();

  const NAV: { tab: Tab; label: `nav_${Tab}`; icon: typeof MusicIcon }[] = [
    { tab: "now", label: "nav_now", icon: MusicIcon },
    { tab: "shortcuts", label: "nav_shortcuts", icon: KeyboardIcon },
    { tab: "playlists", label: "nav_playlists", icon: ListMusicIcon },
    { tab: "settings", label: "nav_settings", icon: SettingsIcon },
  ];

  const client = useQueryClient();
  const setPaused = createMutation(() => ({
    mutationFn: api.set_paused,
    onSettled: () => client.invalidateQueries({ queryKey: keys.state }),
  }));
  const install = createMutation(() => ({ mutationFn: api.install_update }));
  const compact = createMutation(() => ({
    mutationFn: () => api.set_view_mode("compact"),
    onSettled: () => client.invalidateQueries({ queryKey: keys.state }),
  }));
</script>

<aside class="flex w-56 shrink-0 flex-col border-r bg-sidebar backdrop-blur-xl">
  {#if info.custom_titlebar}
    <div class="h-2"></div> <!-- the title bar shows the name -->
  {:else}
    <div class="flex h-16 items-center gap-2.5 px-5">
      <AppLogo class="size-8" />
      <span class="text-lg font-semibold tracking-tight">SpotiShortcut</span>
    </div>
  {/if}

  <nav class="flex flex-col gap-1 px-3">
    {#each NAV as item (item.tab)}
      <button
        class={cn(
          "relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-muted-foreground transition-colors hover:bg-accent/60 hover:text-foreground",
          ui.tab === item.tab &&
            "bg-accent/70 font-medium text-foreground before:absolute before:inset-y-2 before:left-0 before:w-0.5 before:rounded-full before:bg-primary",
        )}
        onclick={() => (ui.tab = item.tab)}
      >
        <item.icon class={cn("size-4", ui.tab === item.tab && "text-primary")} />
        {t(item.label)}
      </button>
    {/each}
  </nav>

  <div class="mt-auto space-y-1 px-3 pb-3">
    {#if info.update_ready}
      <button
        class="flex w-full items-center gap-3 rounded-lg bg-primary/15 px-3 py-2 text-sm font-medium text-primary transition-colors hover:bg-primary/25"
        disabled={install.isPending}
        title={t("update_restart", { version: info.update_ready })}
        onclick={() => install.mutate()}
      >
        <DownloadIcon class="size-4" />
        {t("update_short", { version: info.update_ready })}
      </button>
    {/if}
    <button
      class="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
      onclick={() => compact.mutate()}
    >
      <MinimizeIcon class="size-4" />
      {t("mini_open")}
    </button>
  </div>

  <div class="space-y-4 border-t p-4">
    <label class="flex cursor-pointer items-center justify-between gap-2">
      <span class="text-sm">
        <span class="block font-medium">{t("hotkeys_title")}</span>
        <span class={cn("block text-xs", info.paused ? "text-warning" : "text-muted-foreground")}>
          {info.paused ? t("hotkeys_paused") : t("hotkeys_active")}
        </span>
      </span>
      <Switch checked={!info.paused} disabled={setPaused.isPending} onCheckedChange={(on) => setPaused.mutate(!on)} />
    </label>
    {#if info.syncing}
      <div class="flex items-center gap-2 text-xs text-muted-foreground">
        <LoaderIcon class="size-3.5 animate-spin" /> {t("sync_running")}
      </div>
    {/if}
    <div class="flex items-center gap-2">
      <Avatar.Root class="size-8">
        <Avatar.Fallback class="text-xs">{(info.user ?? "?").slice(0, 1).toUpperCase()}</Avatar.Fallback>
      </Avatar.Root>
      <span class="truncate text-sm">{info.user ?? ""}</span>
    </div>
  </div>
</aside>

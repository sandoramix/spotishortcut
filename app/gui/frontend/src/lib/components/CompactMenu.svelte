<script lang="ts">
  // Mini player menu: everything the full window's sidebar offers. Sections
  // open the full window on that tab; the rest works in place.
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import DownloadIcon from "@lucide/svelte/icons/circle-arrow-down";
  import KeyboardIcon from "@lucide/svelte/icons/keyboard";
  import ListMusicIcon from "@lucide/svelte/icons/list-music";
  import MenuIcon from "@lucide/svelte/icons/menu";
  import MusicIcon from "@lucide/svelte/icons/music";
  import PauseIcon from "@lucide/svelte/icons/pause";
  import PlayIcon from "@lucide/svelte/icons/play";
  import PowerIcon from "@lucide/svelte/icons/power";
  import SettingsIcon from "@lucide/svelte/icons/settings-2";
  import { api } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { keys, queries } from "$lib/queries";
  import { openTab, type Tab } from "$lib/ui.svelte";
  import { cn } from "$lib/utils";
  import { placeNear, portal } from "$lib/floating";

  /** small: inside the mini player toolbar (no custom title bar). */
  let { small = false }: { small?: boolean } = $props();

  const client = useQueryClient();
  const appState = createQuery(() => queries.state());
  const paused = $derived(appState.data?.paused ?? false);
  const setPaused = createMutation(() => ({
    mutationFn: api.set_paused,
    onSettled: () => client.invalidateQueries({ queryKey: keys.state }),
  }));

  let open = $state(false);
  let root = $state<HTMLElement>();
  let menu = $state<HTMLElement>();
  $effect(() => {
    if (!open) return;
    const close = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !root?.contains(e.target as Node) && !menu?.contains(e.target as Node)) open = false;
    };
    window.addEventListener("pointerdown", close, true);
    window.addEventListener("keydown", close);
    return () => {
      window.removeEventListener("pointerdown", close, true);
      window.removeEventListener("keydown", close);
    };
  });

  const SECTIONS: { tab: Tab; label: `nav_${Tab}`; icon: typeof MusicIcon }[] = [
    { tab: "now", label: "nav_now", icon: MusicIcon },
    { tab: "shortcuts", label: "nav_shortcuts", icon: KeyboardIcon },
    { tab: "playlists", label: "nav_playlists", icon: ListMusicIcon },
    { tab: "settings", label: "nav_settings", icon: SettingsIcon },
  ];

  function run(action: () => unknown) {
    open = false;
    action();
  }
</script>

{#snippet item(label: string, Icon: typeof MusicIcon, action: () => unknown, cls = "")}
  <button role="menuitem" class={cn("flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left text-xs hover:bg-accent", cls)}
    onclick={() => run(action)}>
    <Icon class="size-3.5 shrink-0" />
    <span class="truncate">{label}</span>
  </button>
{/snippet}

<div bind:this={root} class={cn("relative", !small && "h-full")}>
  <button
    class={cn("grid place-items-center text-muted-foreground transition-colors hover:bg-foreground/10 hover:text-foreground",
      small ? "size-6 rounded-md" : "h-full w-8", open && "bg-foreground/10 text-foreground")}
    aria-label={t("menu_label")} title={t("menu_label")} aria-haspopup="menu" aria-expanded={open}
    onclick={() => (open = !open)}>
    <MenuIcon class="size-3.5" />
  </button>
  {#if open}
    <div role="menu" use:portal bind:this={menu} style={placeNear(root, 192, small)}
      class="fixed z-50 overflow-y-auto rounded-lg border bg-popover p-1 text-popover-foreground shadow-xl">
      {#each SECTIONS as s (s.tab)}{@render item(t(s.label), s.icon, () => openTab(s.tab))}{/each}
      <div class="my-1 border-t"></div>
      {@render item(paused ? t("menu_resume_hotkeys") : t("menu_pause_hotkeys"), paused ? PlayIcon : PauseIcon,
        () => setPaused.mutate(!paused))}
      {#if appState.data?.update_ready}
        {@render item(t("update_short", { version: appState.data.update_ready }), DownloadIcon, () => api.install_update(),
          "text-primary")}
      {/if}
      {@render item(t("settings_quit"), PowerIcon, () => api.quit(), "text-destructive")}
    </div>
  {/if}
</div>

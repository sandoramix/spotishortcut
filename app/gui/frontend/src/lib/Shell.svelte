<script lang="ts">
  // Picks the screen from the backend status (needs the query client from App).
  import { createQuery } from "@tanstack/svelte-query";
  import LoaderIcon from "@lucide/svelte/icons/loader-circle";
  import ActivityWatcher from "$lib/components/ActivityWatcher.svelte";
  import DesktopShortcutPrompt from "$lib/components/DesktopShortcutPrompt.svelte";
  import EnginePrompt from "$lib/components/EnginePrompt.svelte";
  import AppSidebar from "$lib/components/AppSidebar.svelte";
  import ShortcutEditor from "$lib/components/ShortcutEditor.svelte";
  import ResizeHandles from "$lib/components/ResizeHandles.svelte";
  import TitleBar from "$lib/components/TitleBar.svelte";
  import { applyLanguage } from "$lib/i18n/index.svelte";
  import { queries } from "$lib/queries";
  import { ui } from "$lib/ui.svelte";
  import Connecting from "$lib/views/Connecting.svelte";
  import MiniPlayer from "$lib/views/MiniPlayer.svelte";
  import NowPlaying from "$lib/views/NowPlaying.svelte";
  import PlayerBar from "$lib/components/PlayerBar.svelte";
  import Playlists from "$lib/views/Playlists.svelte";
  import Settings from "$lib/views/Settings.svelte";
  import Setup from "$lib/views/Setup.svelte";
  import Shortcuts from "$lib/views/Shortcuts.svelte";

  const state = createQuery(() => queries.state());

  // The saved language lives in the backend; follow it whenever it changes.
  $effect(() => {
    if (state.data) applyLanguage(state.data.language);
  });
</script>

<ActivityWatcher />
<DesktopShortcutPrompt />
<EnginePrompt />

<div class="flex h-full flex-col">
{#if state.data?.custom_titlebar}
  {#if !ui.maximized}<ResizeHandles />{/if}
  <TitleBar compact={state.data.status === "ready" && state.data.view_mode === "compact"} />
{/if}
<div class="min-h-0 flex-1">
{#if !state.data}
  <div class="grid h-full place-items-center">
    <LoaderIcon class="size-8 animate-spin text-primary" />
  </div>
{:else if state.data.status === "setup"}
  <Setup language={state.data.language} />
{:else if state.data.status !== "ready"}
  <Connecting status={state.data.status} error={state.data.error} />
{:else if state.data.view_mode === "compact"}
  <MiniPlayer info={state.data} />
{:else}
  <ShortcutEditor />
  <div class="flex h-full">
    <AppSidebar info={state.data} />
    <div class="flex min-w-0 flex-1 flex-col">
    <main class="min-h-0 flex-1 overflow-y-auto">
      {#if ui.tab === "now"}
        <NowPlaying />
      {:else if ui.tab === "shortcuts"}
        <Shortcuts />
      {:else if ui.tab === "playlists"}
        <Playlists />
      {:else}
        <Settings tray={state.data.tray} />
      {/if}
    </main>
    {#if ui.tab !== "now"}<PlayerBar />{/if}
    </div>
  </div>
{/if}
</div>
</div>

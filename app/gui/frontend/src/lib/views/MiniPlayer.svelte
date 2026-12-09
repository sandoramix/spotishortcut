<script lang="ts">
  // Compact window: song, controls and like. Making the window taller (or the
  // playlists button) reveals the playlist toggles. Opacity is adjustable.
  import { untrack } from "svelte";
  import { createMutation, useQueryClient } from "@tanstack/svelte-query";
  import BlendIcon from "@lucide/svelte/icons/blend";
  import HeartIcon from "@lucide/svelte/icons/heart";
  import ListMusicIcon from "@lucide/svelte/icons/list-music";
  import MaximizeIcon from "@lucide/svelte/icons/maximize-2";
  import PinIcon from "@lucide/svelte/icons/pin";
  import Volume2Icon from "@lucide/svelte/icons/volume-2";
  import VolumeControl from "$lib/components/VolumeControl.svelte";
  import SeekBar from "$lib/components/SeekBar.svelte";
  import Slider from "$lib/components/Slider.svelte";
  import CompactMenu from "$lib/components/CompactMenu.svelte";
  import SearchIcon from "@lucide/svelte/icons/search";
  import Cover from "$lib/components/Cover.svelte";
  import NothingPlaying from "$lib/components/NothingPlaying.svelte";
  import PlaybackControls from "$lib/components/PlaybackControls.svelte";
  import PlaylistToggles from "$lib/components/PlaylistToggles.svelte";
  import { Button } from "$lib/components/ui/button";
  import * as Tooltip from "$lib/components/ui/tooltip";
  import { api, type AppState } from "$lib/api.gen";
  import { duration, joinArtists, smallImage } from "$lib/format";
  import { t } from "$lib/i18n/index.svelte";
  import { useNowPlaying } from "$lib/nowPlaying.svelte";
  import { keys } from "$lib/queries";
  import { cn } from "$lib/utils";

  let { info }: { info: AppState } = $props();

  const np = useNowPlaying();
  const client = useQueryClient();
  let filter = $state("");
  let showOpacity = $state(false);
  let showVolume = $state(false);
  const minOpacity = $derived(info.backdrop ? 0 : 0.2);

  // Playlists show when the window is tall enough; the button grows/shrinks it.
  const PLAYLISTS_HEIGHT = 240;
  let height = $state(window.innerHeight);
  const playlistsShown = $derived(height >= 300);

  const refreshState = () => client.invalidateQueries({ queryKey: keys.state });
  const expand = createMutation(() => ({ mutationFn: () => api.set_view_mode("full"), onSettled: refreshState }));
  const pin = createMutation(() => ({ mutationFn: api.set_on_top, onSettled: refreshState }));

  // Opacity: applied live while dragging, at most every 50 ms.
  let opacity = $state(untrack(() => info.opacity)); // the slider owns it after load
  let timer: ReturnType<typeof setTimeout> | undefined;
  const setOpacity = (value: number) => {
    opacity = value;
    clearTimeout(timer);
    timer = setTimeout(() => api.set_opacity(opacity), 50);
  };
  // See-through window: the slider fades only the background, the controls stay solid.
  $effect(() => {
    if (!info.backdrop) return;
    document.documentElement.style.setProperty("--bg-alpha", String(opacity));
    return () => document.documentElement.style.removeProperty("--bg-alpha");
  });
</script>

<svelte:window bind:innerHeight={height} />

{#snippet tool(label: string, onclick: () => void, Icon: typeof PinIcon, active = false)}
  <Tooltip.Root>
    <Tooltip.Trigger>
      {#snippet child({ props })}
        <Button {...props} variant="ghost" size="icon-xs" aria-label={label} {onclick}
          class={cn("text-muted-foreground hover:text-foreground", active && "text-primary hover:text-primary")}>
          <Icon />
        </Button>
      {/snippet}
    </Tooltip.Trigger>
    <Tooltip.Content>{label}</Tooltip.Content>
  </Tooltip.Root>
{/snippet}

<div class="flex h-full flex-col">
  {#if np.data && !np.track}
    <div class="flex flex-1 flex-col justify-center"><NothingPlaying data={np.data} compact /></div>
  {:else if np.data && np.track}
    {@const d = np.data}
    {@const track = np.track}
    <section class={cn("relative overflow-hidden px-3 pt-3 pb-2", playlistsShown ? "shrink-0" : "flex flex-1 flex-col justify-center")}>
      <!-- album art as a soft colored backdrop -->
      {#if track.album?.image_url}
        <img src={smallImage(track.album.image_url)} alt="" class="pointer-events-none absolute inset-0 -z-10 size-full scale-150 object-cover blur-2xl"
          style:opacity={0.25 * (info.backdrop ? opacity : 1)} />
      {/if}
      <div class="flex items-center gap-3">
        <Cover src={track.album?.image_url} class="size-12 rounded-lg shadow-lg" />
        <div class="min-w-0 flex-1">
          <p class="selectable truncate text-sm font-semibold">{track.name}</p>
          <p class="selectable truncate text-xs text-muted-foreground">{joinArtists(track)}</p>
        </div>
        <Button variant="ghost" size="icon-sm" aria-label={d.liked ? t("now_liked") : t("now_like")}
          class={cn("text-muted-foreground", d.liked && "text-primary")} disabled={np.likePending} onclick={() => np.setLiked(!d.liked)}>
          <HeartIcon class={cn("size-4.5", d.liked && "fill-current")} />
        </Button>
        <!-- no title bar of our own (Linux): the menu sits here, the toolbar below is full -->
        {#if !info.custom_titlebar}<div class="-ml-2 shrink-0"><CompactMenu small /></div>{/if}
      </div>

      <SeekBar elapsed={np.elapsed} total={track.duration_ms ?? 0} onSeek={np.seek} class="mt-2 text-[10px]" />

      <div class="mt-1.5 flex flex-wrap items-center justify-between">
        <PlaybackControls data={d} onCommand={np.command} compact />
        <div class="ml-auto flex items-center">
          {@render tool(t("volume_label"), () => (showVolume = !showVolume), Volume2Icon, showVolume)}
          {@render tool(t("mini_opacity"), () => (showOpacity = !showOpacity), BlendIcon, showOpacity)}
          {@render tool(t("mini_playlists"), () => api.grow_window(playlistsShown ? -PLAYLISTS_HEIGHT : PLAYLISTS_HEIGHT),
            ListMusicIcon, playlistsShown)}
          {@render tool(info.on_top ? t("mini_unpin") : t("mini_pin"), () => pin.mutate(!info.on_top), PinIcon, info.on_top)}
          {@render tool(t("mini_expand"), () => expand.mutate(), MaximizeIcon)}
        </div>
      </div>

      {#if showVolume || showOpacity}
        <!-- one row: both sliders side by side, so the player keeps its height -->
        <div class="mt-1 flex h-6 items-center gap-3 text-[10px] text-muted-foreground">
          {#if showVolume}
            <div class="flex min-w-0 flex-1 items-center gap-1.5">
              <VolumeControl volume={d.volume ?? null} onChange={np.setVolume} compact class="flex-1" />
              <span class="w-7 text-right tabular-nums">{d.volume ?? "–"}{d.volume != null ? "%" : ""}</span>
            </div>
          {/if}
          {#if showOpacity}
            <div class="flex min-w-0 flex-1 items-center gap-1.5">
              <span class="grid size-6 shrink-0 place-items-center"><BlendIcon class="size-3" /></span>
              <Slider value={opacity} max={1} step={0.05} wheel label={t("mini_opacity")} class="min-w-0 flex-1"
                onInput={(v) => setOpacity(Math.max(minOpacity, v))} onCommit={(v) => setOpacity(Math.max(minOpacity, v))} />
              <span class="w-7 text-right tabular-nums">{Math.round(opacity * 100)}%</span>
            </div>
          {/if}
        </div>
      {/if}
    </section>

    {#if playlistsShown}
      <section class="flex min-h-0 flex-1 flex-col gap-2 border-t px-3 pt-2 pb-3">
        <div class="relative shrink-0">
          <SearchIcon class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <input bind:value={filter} type="search" placeholder={t("playlists_filter")}
            class="h-7 w-full rounded-md border bg-input/30 pr-2 pl-7 text-xs outline-none placeholder:text-muted-foreground focus:border-ring" />
        </div>
        <div class="-mr-2 min-h-0 flex-1 overflow-x-hidden overflow-y-auto pr-1">
          <PlaylistToggles playlists={d.playlists} {filter} pending={np.pendingPlaylist} onToggle={np.setInPlaylist} dense />
        </div>
      </section>
    {/if}
  {/if}
</div>

<script lang="ts">
  // Bottom bar of the full window on every tab but Now Playing: the playing
  // song, playback, volume, like, and its playlists (as a popup).
  import HeartIcon from "@lucide/svelte/icons/heart";
  import ListPlusIcon from "@lucide/svelte/icons/list-plus";
  import SearchIcon from "@lucide/svelte/icons/search";
  import Cover from "$lib/components/Cover.svelte";
  import PlaybackControls from "$lib/components/PlaybackControls.svelte";
  import PlaylistToggles from "$lib/components/PlaylistToggles.svelte";
  import SeekBar from "$lib/components/SeekBar.svelte";
  import VolumeControl from "$lib/components/VolumeControl.svelte";
  import { Button } from "$lib/components/ui/button";
  import { Input } from "$lib/components/ui/input";
  import { placeNear, portal } from "$lib/floating";
  import { duration, joinArtists } from "$lib/format";
  import { t } from "$lib/i18n/index.svelte";
  import { useNowPlaying } from "$lib/nowPlaying.svelte";
  import { ui } from "$lib/ui.svelte";
  import { cn } from "$lib/utils";

  const np = useNowPlaying();
  const inCount = $derived((np.data?.playlists ?? []).filter((p) => p.contains).length);

  let open = $state(false);
  let filter = $state("");
  let anchor = $state<HTMLElement>();
  let popup = $state<HTMLElement>();
  $effect(() => {
    if (!open) return;
    const close = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape"
        : !anchor?.contains(e.target as Node) && !popup?.contains(e.target as Node)) open = false;
    };
    window.addEventListener("pointerdown", close, true);
    window.addEventListener("keydown", close);
    return () => {
      window.removeEventListener("pointerdown", close, true);
      window.removeEventListener("keydown", close);
    };
  });
</script>

{#if np.data && np.track}
  {@const d = np.data}
  {@const track = np.track}
  <div class="relative flex h-[4.5rem] shrink-0 items-center gap-4 border-t bg-sidebar/95 px-4 backdrop-blur-xl">
    <!-- position along the top edge: a hairline that grows into a seek bar on hover -->
    <SeekBar elapsed={np.elapsed} total={track.duration_ms ?? 0} onSeek={np.seek} bare thin
      class="absolute inset-x-0 -top-1.5 z-10" />

    <button class="flex min-w-0 flex-1 items-center gap-3 text-left" title={t("nav_now")} onclick={() => (ui.tab = "now")}>
      <Cover src={track.album?.image_url} class="size-11 rounded-md" />
      <span class="min-w-0">
        <span class="block truncate text-sm font-medium">{track.name}</span>
        <span class="block truncate text-xs text-muted-foreground">{joinArtists(track)}</span>
      </span>
    </button>

    <div class="flex shrink-0 flex-col items-center">
      <PlaybackControls data={d} onCommand={np.command} compact />
      <span class="text-[10px] text-muted-foreground tabular-nums">{duration(np.elapsed)} / {duration(track.duration_ms)}</span>
    </div>

    <div class="flex min-w-0 flex-1 items-center justify-end gap-1">
      <Button variant="ghost" size="icon-sm" aria-label={d.liked ? t("now_liked") : t("now_like")} title={d.liked ? t("now_liked") : t("now_like")}
        class={cn("text-muted-foreground", d.liked && "text-primary hover:text-primary")} disabled={np.likePending}
        onclick={() => np.setLiked(!d.liked)}>
        <HeartIcon class={cn(d.liked && "fill-current")} />
      </Button>
      <span bind:this={anchor}>
        <Button variant="ghost" size="sm" class={cn("text-muted-foreground", open && "bg-accent text-foreground")}
          aria-expanded={open} onclick={() => (open = !open)} title={t("mini_playlists")}>
          <ListPlusIcon /> <span class="tabular-nums">{inCount}</span>
        </Button>
      </span>
      <VolumeControl volume={d.volume ?? null} onChange={np.setVolume} compact class="w-28" />
    </div>
  </div>

  {#if open}
    <div use:portal bind:this={popup} style={placeNear(anchor, 320, true)}
      class="fixed z-50 flex flex-col gap-2 rounded-xl border bg-popover p-3 text-popover-foreground shadow-2xl">
      <div class="flex items-baseline justify-between">
        <span class="text-sm font-medium">{t("now_playlists_title")}</span>
        <span class="text-xs text-muted-foreground">{t("now_playlists_count", { count: inCount, total: d.playlists.length })}</span>
      </div>
      <div class="relative">
        <SearchIcon class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
        <Input bind:value={filter} type="search" placeholder={t("playlists_filter")} class="h-8 pl-8 text-sm" />
      </div>
      <div class="min-h-0 overflow-x-hidden overflow-y-auto">
        <PlaylistToggles playlists={d.playlists} {filter} pending={np.pendingPlaylist} onToggle={np.setInPlaylist} dense />
      </div>
    </div>
  {/if}
{/if}

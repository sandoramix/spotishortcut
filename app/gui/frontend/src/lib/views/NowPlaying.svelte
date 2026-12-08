<script lang="ts">
  import HeartIcon from "@lucide/svelte/icons/heart";
  import SearchIcon from "@lucide/svelte/icons/search";
  import Cover from "$lib/components/Cover.svelte";
  import NothingPlaying from "$lib/components/NothingPlaying.svelte";
  import PlaybackControls from "$lib/components/PlaybackControls.svelte";
  import VolumeControl from "$lib/components/VolumeControl.svelte";
  import PlaylistToggles from "$lib/components/PlaylistToggles.svelte";
  import { Button } from "$lib/components/ui/button";
  import { Input } from "$lib/components/ui/input";
  import { duration, joinArtists } from "$lib/format";
  import { t } from "$lib/i18n/index.svelte";
  import { useNowPlaying } from "$lib/nowPlaying.svelte";
  import { cn } from "$lib/utils";

  const np = useNowPlaying();
  let filter = $state("");
  const inCount = $derived((np.data?.playlists ?? []).filter((p) => p.contains).length);
</script>

<div class={cn("relative", np.data && !np.track ? "h-full" : "min-h-full")}>
  {#if np.data && !np.track}
    <div class="grid h-full place-items-center p-8">
      <div class="surface w-full max-w-md"><NothingPlaying data={np.data} /></div>
    </div>
  {:else if np.data && np.track}
    {@const d = np.data}
    {@const track = np.track}
    <!-- album art as an ambient glow behind the header -->
    {#if track.album?.image_url}
      <div class="pointer-events-none absolute inset-x-0 top-0 h-80 overflow-hidden">
        <img src={track.album.image_url} alt="" class="size-full scale-125 object-cover opacity-30 blur-3xl" />
        <div class="absolute inset-0 bg-gradient-to-b from-transparent to-background"></div>
      </div>
    {/if}

    <div class="relative space-y-8 p-8">
      <section class="flex items-end gap-6">
        <Cover src={track.album?.image_url} class="size-44 rounded-2xl shadow-2xl shadow-black/50" />
        <div class="min-w-0 flex-1 space-y-2">
          <p class="text-[11px] font-medium tracking-[0.18em] text-muted-foreground uppercase">
            {t("now_playing")} {#if d.device}<span class="tracking-normal normal-case">· {d.device}</span>{/if}
          </p>
          <h1 class="selectable line-clamp-2 text-3xl leading-tight font-semibold tracking-tight">{track.name}</h1>
          <p class="selectable truncate text-base text-foreground/80">{joinArtists(track)}</p>
          <p class="selectable truncate text-sm text-muted-foreground">{track.album?.name ?? ""}</p>
        </div>
      </section>

      <section class="surface space-y-3 p-4">
        <div class="flex items-center gap-3 text-xs text-muted-foreground tabular-nums">
          <span class="w-10 text-right">{duration(np.elapsed)}</span>
          <div class="h-1.5 flex-1 overflow-hidden rounded-full bg-foreground/10">
            <div class="h-full rounded-full bg-primary transition-[width] duration-500 ease-linear"
              style:width="{(np.elapsed / (track.duration_ms || 1)) * 100}%"></div>
          </div>
          <span class="w-10">{duration(track.duration_ms)}</span>
        </div>
        <div class="flex items-center justify-between">
          <VolumeControl volume={d.volume ?? null} onChange={np.setVolume} class="w-28" />
          <PlaybackControls data={d} onCommand={np.command} />
          <div class="flex w-28 justify-end">
            <Button variant="ghost" class={cn("gap-2", d.liked ? "text-primary hover:text-primary" : "text-muted-foreground")}
              disabled={np.likePending} onclick={() => np.setLiked(!d.liked)}>
              <HeartIcon class={cn("size-5", d.liked && "fill-current")} />
              {d.liked ? t("now_liked") : t("now_like")}
            </Button>
          </div>
        </div>
      </section>

      <section class="space-y-3">
        <div class="flex items-end justify-between gap-4">
          <div>
            <h2 class="text-lg font-semibold tracking-tight">{t("now_playlists_title")}</h2>
            <p class="text-xs text-muted-foreground">{t("now_playlists_count", { count: inCount, total: d.playlists.length })}</p>
          </div>
          <div class="relative w-56">
            <SearchIcon class="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input bind:value={filter} type="search" placeholder={t("playlists_filter")} class="pl-8" />
          </div>
        </div>
        <PlaylistToggles playlists={d.playlists} {filter} pending={np.pendingPlaylist} onToggle={np.setInPlaylist}
          class="grid-cols-1 md:grid-cols-2 2xl:grid-cols-3" />
      </section>
    </div>
  {/if}
</div>

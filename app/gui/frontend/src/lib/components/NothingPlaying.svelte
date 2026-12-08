<script lang="ts">
  // Shown when no song plays: start Spotify, or resume on a device that's online.
  import { createMutation, useQueryClient } from "@tanstack/svelte-query";
  import ExternalLinkIcon from "@lucide/svelte/icons/external-link";
  import LaptopIcon from "@lucide/svelte/icons/laptop";
  import MusicIcon from "@lucide/svelte/icons/music";
  import PlayIcon from "@lucide/svelte/icons/play";
  import SmartphoneIcon from "@lucide/svelte/icons/smartphone";
  import SpeakerIcon from "@lucide/svelte/icons/speaker";
  import { Button } from "$lib/components/ui/button";
  import { api, type NowPlaying } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { keys } from "$lib/queries";
  import { cn } from "$lib/utils";

  let { data, compact = false }: { data: NowPlaying; compact?: boolean } = $props();

  const client = useQueryClient();
  const refetch = () => setTimeout(() => client.invalidateQueries({ queryKey: keys.nowPlaying }), 800);
  const open = createMutation(() => ({ mutationFn: api.open_spotify, onSettled: refetch }));
  const playOn = createMutation(() => ({ mutationFn: api.play_on_device, onSettled: refetch }));

  const ICONS: Record<string, typeof LaptopIcon> = { Computer: LaptopIcon, Smartphone: SmartphoneIcon };
</script>

<div class={cn("flex flex-col items-center text-center", compact ? "gap-2 p-3" : "gap-4 p-10")}>
  {#if !compact}
    <div class="grid size-14 place-items-center rounded-2xl bg-muted text-muted-foreground"><MusicIcon class="size-7" /></div>
  {/if}
  <div class="space-y-1">
    <p class={cn("font-semibold", compact ? "text-sm" : "text-lg")}>{data.active ? t("now_not_a_song") : t("now_nothing")}</p>
    <p class="text-xs text-muted-foreground">
      {data.active ? t("now_not_a_song_hint") : data.devices.length ? t("now_pick_device") : t("now_open_spotify_hint")}
    </p>
  </div>
  {#if !data.active}
    <div class={cn("flex flex-wrap justify-center", compact ? "gap-1.5" : "gap-2")}>
      {#each data.devices as d (d.id)}
        {@const Icon = ICONS[d.type] ?? SpeakerIcon}
        <Button variant="secondary" size={compact ? "xs" : "sm"} disabled={playOn.isPending} onclick={() => playOn.mutate(d.id)}>
          <Icon /> {d.name} <PlayIcon class="fill-current opacity-60" />
        </Button>
      {/each}
      <Button size={compact ? "xs" : "sm"} variant={data.devices.length ? "ghost" : "default"} disabled={open.isPending}
        onclick={() => open.mutate()}>
        <ExternalLinkIcon /> {t("now_open_spotify")}
      </Button>
    </div>
  {/if}
</div>

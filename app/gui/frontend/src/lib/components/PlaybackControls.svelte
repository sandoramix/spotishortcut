<script lang="ts">
  // Shuffle / previous / play-pause / next / repeat, for the full view and the mini player.
  import PauseIcon from "@lucide/svelte/icons/pause";
  import PlayIcon from "@lucide/svelte/icons/play";
  import Repeat1Icon from "@lucide/svelte/icons/repeat-1";
  import RepeatIcon from "@lucide/svelte/icons/repeat";
  import ShuffleIcon from "@lucide/svelte/icons/shuffle";
  import SkipBackIcon from "@lucide/svelte/icons/skip-back";
  import SkipForwardIcon from "@lucide/svelte/icons/skip-forward";
  import { Button } from "$lib/components/ui/button";
  import * as Tooltip from "$lib/components/ui/tooltip";
  import type { NowPlaying, PlaybackCommand } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { cn } from "$lib/utils";

  let { data, onCommand, compact = false }: {
    data: NowPlaying;
    onCommand: (command: PlaybackCommand) => void;
    compact?: boolean;
  } = $props();

  const repeatLabel = $derived(
    data.repeat === "track" ? t("playback_repeat_track") : data.repeat === "context" ? t("playback_repeat_on") : t("playback_repeat_off"),
  );
</script>

{#snippet control(command: PlaybackCommand, label: string, active: boolean, Icon: typeof PlayIcon)}
  <Tooltip.Root>
    <Tooltip.Trigger>
      {#snippet child({ props })}
        <Button {...props} variant="ghost" size={compact ? "icon-sm" : "icon-lg"} aria-label={label}
          class={cn("rounded-full text-muted-foreground hover:text-foreground", active && "text-primary hover:text-primary")}
          onclick={() => onCommand(command)}>
          <Icon class={compact ? "size-4" : "size-5"} />
        </Button>
      {/snippet}
    </Tooltip.Trigger>
    <Tooltip.Content>{label}</Tooltip.Content>
  </Tooltip.Root>
{/snippet}

<div class={cn("flex items-center", compact ? "gap-0.5" : "gap-1.5")}>
  {@render control("shuffle", t("playback_shuffle"), data.shuffle, ShuffleIcon)}
  {@render control("previous", t("playback_previous"), false, SkipBackIcon)}
  <Button aria-label={t("playback_play_pause")} onclick={() => onCommand("play_pause")}
    class={cn("rounded-full shadow-lg shadow-primary/20 transition-transform hover:scale-105", compact ? "size-8" : "size-12")}>
    {#if data.is_playing}
      <PauseIcon class={cn("fill-current", compact ? "size-4" : "size-6")} />
    {:else}
      <PlayIcon class={cn("fill-current", compact ? "size-4" : "size-6")} />
    {/if}
  </Button>
  {@render control("next", t("playback_next"), false, SkipForwardIcon)}
  {@render control("repeat", repeatLabel, data.repeat !== "off", data.repeat === "track" ? Repeat1Icon : RepeatIcon)}
</div>

<script lang="ts">
  // Speaker button (mute / unmute) and a volume slider for the active device.
  // Dragging updates the slider at once and sends at most a few changes per second.
  import Volume1Icon from "@lucide/svelte/icons/volume-1";
  import Volume2Icon from "@lucide/svelte/icons/volume-2";
  import VolumeXIcon from "@lucide/svelte/icons/volume-x";
  import { Button } from "$lib/components/ui/button";
  import { t } from "$lib/i18n/index.svelte";
  import { cn } from "$lib/utils";

  let { volume, onChange, compact = false, class: className }: {
    volume: number | null;
    onChange: (percent: number) => void;
    compact?: boolean;
    class?: string;
  } = $props();

  const SEND_EVERY_MS = 150;
  let dragging = $state<number | null>(null); // value while the user moves the slider
  let unmuted = 50; // volume to go back to after mute
  const shown = $derived(dragging ?? volume ?? 0);
  const disabled = $derived(volume === null);

  let timer: ReturnType<typeof setTimeout> | null = null;
  let pending: number | null = null;
  function send(value: number) {
    pending = value;
    if (timer) return;
    onChange(value);
    pending = null;
    timer = setTimeout(() => {
      timer = null;
      if (pending !== null) send(pending);
    }, SEND_EVERY_MS);
  }

  function toggleMute() {
    if (shown > 0) {
      unmuted = shown;
      onChange(0);
    } else onChange(unmuted || 50);
  }
</script>

<div class={cn("flex items-center gap-1", className)} title={disabled ? t("volume_unsupported") : undefined}>
  <Button variant="ghost" size={compact ? "icon-xs" : "icon-sm"} {disabled} onclick={toggleMute}
    aria-label={shown > 0 ? t("volume_mute") : t("volume_unmute")}
    class="shrink-0 rounded-full text-muted-foreground hover:text-foreground">
    {#if shown === 0}<VolumeXIcon />{:else if shown < 50}<Volume1Icon />{:else}<Volume2Icon />{/if}
  </Button>
  <input type="range" min="0" max="100" step="1" value={shown} {disabled}
    class={cn("min-w-0 flex-1 accent-primary disabled:opacity-40", compact ? "h-1" : "h-1.5")}
    aria-label={t("volume_label")}
    oninput={(e) => { dragging = Number(e.currentTarget.value); send(dragging); }}
    onchange={(e) => { send(Number(e.currentTarget.value)); setTimeout(() => (dragging = null), 1500); }} />
</div>

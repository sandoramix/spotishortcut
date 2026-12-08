<script lang="ts">
  // Speaker button (mute / unmute) and volume slider for the active device.
  // The slider shows the new value at once; Spotify gets at most one change
  // per SEND_EVERY_MS while dragging, and always the final one.
  import Volume1Icon from "@lucide/svelte/icons/volume-1";
  import Volume2Icon from "@lucide/svelte/icons/volume-2";
  import VolumeXIcon from "@lucide/svelte/icons/volume-x";
  import Slider from "$lib/components/Slider.svelte";
  import { Button } from "$lib/components/ui/button";
  import { t } from "$lib/i18n/index.svelte";
  import { cn } from "$lib/utils";

  let { volume, onChange, compact = false, class: className }: {
    volume: number | null;
    onChange: (percent: number) => void;
    compact?: boolean;
    class?: string;
  } = $props();

  const SEND_EVERY_MS = 100;
  const HOLD_MS = 2500; // keep showing our value while Spotify's report catches up

  let local = $state<number | null>(null);
  let localAt = 0;
  let unmuted = 50; // volume to go back to after mute
  const shown = $derived(local ?? volume ?? 0);
  const disabled = $derived(volume === null);

  // Forget the local value once it is old (the polled one is current again).
  $effect(() => {
    if (local === null) return;
    const timer = setTimeout(() => {
      if (Date.now() - localAt >= HOLD_MS) local = null;
    }, HOLD_MS);
    return () => clearTimeout(timer);
  });

  let lastSent = 0;
  let trailing: ReturnType<typeof setTimeout> | null = null;
  function set(value: number, now = false) {
    const v = Math.round(value);
    local = v;
    localAt = Date.now();
    if (trailing) clearTimeout(trailing);
    const wait = SEND_EVERY_MS - (Date.now() - lastSent);
    if (now || wait <= 0) {
      lastSent = Date.now();
      onChange(v);
    } else {
      trailing = setTimeout(() => {
        lastSent = Date.now();
        onChange(v);
      }, wait);
    }
  }

  function toggleMute() {
    if (shown > 0) {
      unmuted = shown;
      set(0, true);
    } else set(unmuted || 50, true);
  }
</script>

<div class={cn("flex items-center gap-1.5", className)} title={disabled ? t("volume_unsupported") : undefined}>
  <Button variant="ghost" size={compact ? "icon-xs" : "icon-sm"} {disabled} onclick={toggleMute}
    aria-label={shown > 0 ? t("volume_mute") : t("volume_unmute")}
    class="shrink-0 rounded-full text-muted-foreground hover:text-foreground">
    {#if shown === 0}<VolumeXIcon />{:else if shown < 50}<Volume1Icon />{:else}<Volume2Icon />{/if}
  </Button>
  <Slider value={shown} max={100} step={5} wheel {disabled} label={t("volume_label")} class="min-w-0 flex-1"
    format={(v) => `${Math.round(v)}%`} onInput={(v) => set(v)} onCommit={(v) => set(v, true)} />
</div>

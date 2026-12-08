<script lang="ts">
  // Song position: drag or click to jump. Times beside it unless `bare`.
  import Slider from "$lib/components/Slider.svelte";
  import { duration } from "$lib/format";
  import { t } from "$lib/i18n/index.svelte";
  import { cn } from "$lib/utils";

  let { elapsed, total, onSeek, bare = false, thin = false, class: className }: {
    elapsed: number;
    total: number;
    onSeek: (ms: number) => void;
    /** No time labels (the parent shows them). */
    bare?: boolean;
    /** Hairline until hovered. */
    thin?: boolean;
    class?: string;
  } = $props();

  let dragging = $state<number | null>(null);
  const shown = $derived(dragging ?? elapsed);
</script>

{#snippet bar()}
  <Slider value={shown} max={total || 1} step={5000} {thin} disabled={!total} label={t("seek_label")}
    class="min-w-0 flex-1" format={(v) => duration(v)}
    onInput={(v) => (dragging = v)}
    onCommit={(v) => { onSeek(Math.round(v)); setTimeout(() => (dragging = null), 400); }} />
{/snippet}

{#if bare}
  <div class={cn("flex", className)}>{@render bar()}</div>
{:else}
  <div class={cn("flex items-center gap-2 text-muted-foreground tabular-nums", className)}>
    <span class="w-10 text-right">{duration(shown)}</span>
    {@render bar()}
    <span class="w-10">{duration(total)}</span>
  </div>
{/if}

<script lang="ts">
  // A horizontal slider for seek and volume. The whole (taller than drawn) bar
  // is grabbable; the value follows the pointer at once (onInput while dragging,
  // onCommit on release). Arrow keys and, optionally, the mouse wheel step it.
  import { cn } from "$lib/utils";

  let {
    value,
    max,
    onInput,
    onCommit,
    label,
    step,
    wheel = false,
    disabled = false,
    format,
    thin = false,
    class: className,
  }: {
    value: number;
    max: number;
    onInput?: (value: number) => void;
    onCommit: (value: number) => void;
    label: string;
    /** Arrow key / wheel step. */
    step: number;
    /** Change the value with the mouse wheel. */
    wheel?: boolean;
    disabled?: boolean;
    /** Text for the bubble over the pointer (e.g. a time). */
    format?: (value: number) => string;
    /** Drawn as a hairline until hovered (e.g. along an edge). */
    thin?: boolean;
    class?: string;
  } = $props();

  let track = $state<HTMLElement>();
  // `dragging`: the value shown while the button is held, and briefly after
  // release until the parent catches up. `pressed`: the button is held now.
  let dragging = $state<number | null>(null);
  let pressed = $state(false);
  let release: ReturnType<typeof setTimeout> | undefined;
  let hover = $state<number | null>(null); // pointer position as a value, for the bubble

  const shown = $derived(dragging ?? Math.min(value, max));
  const ratio = (v: number) => (max > 0 ? Math.min(1, Math.max(0, v / max)) : 0);
  const clamp = (v: number) => Math.min(max, Math.max(0, v));

  function at(e: PointerEvent): number {
    const r = track!.getBoundingClientRect();
    return clamp(((e.clientX - r.left) / r.width) * max);
  }

  function down(e: PointerEvent) {
    if (disabled || e.button !== 0) return;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    clearTimeout(release);
    pressed = true;
    dragging = at(e);
    onInput?.(dragging);
  }
  function move(e: PointerEvent) {
    hover = at(e);
    if (!pressed) return;
    if ((e.buttons & 1) === 0) return up(); // the release happened outside our view
    dragging = hover;
    onInput?.(dragging);
  }
  function up() {
    if (!pressed) return;
    pressed = false;
    const v = dragging!;
    onCommit(v);
    // Keep showing our value until the parent's catches up.
    release = setTimeout(() => (dragging = null), 400);
  }
  function key(e: KeyboardEvent) {
    const delta = { ArrowRight: step, ArrowUp: step, ArrowLeft: -step, ArrowDown: -step }[e.key];
    if (delta === undefined || disabled) return;
    e.preventDefault();
    onCommit(clamp(shown + delta));
  }
  function scroll(e: WheelEvent) {
    if (!wheel || disabled) return;
    e.preventDefault();
    onCommit(clamp(shown + (e.deltaY < 0 ? step : -step)));
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div
  role="slider"
  tabindex={disabled ? -1 : 0}
  aria-label={label}
  aria-valuemin={0}
  aria-valuemax={max}
  aria-valuenow={Math.round(shown)}
  aria-valuetext={format?.(shown)}
  aria-disabled={disabled}
  class={cn("group/slider relative flex touch-none items-center outline-none select-none",
    thin ? "h-3" : "h-4", disabled ? "cursor-not-allowed opacity-40" : "cursor-pointer", className)}
  onpointerdown={down}
  onpointermove={move}
  onpointerup={up}
  onpointercancel={up}
  onlostpointercapture={up}
  onpointerleave={() => (hover = null)}
  onkeydown={key}
  onwheel={scroll}
>
  <div bind:this={track}
    class={cn("relative w-full rounded-full bg-foreground/15 transition-[height]",
      thin ? "h-0.5 group-hover/slider:h-1" : "h-1 group-hover/slider:h-1.5", dragging !== null && (thin ? "h-1" : "h-1.5"))}>
    <div class={cn("absolute inset-y-0 left-0 rounded-full bg-foreground/80 group-hover/slider:bg-primary",
      dragging !== null && "bg-primary", thin && "bg-primary")}
      style:width="{ratio(shown) * 100}%"></div>
  </div>
  <div class={cn("pointer-events-none absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-foreground shadow transition-opacity",
    dragging !== null ? "opacity-100" : "opacity-0 group-hover/slider:opacity-100 group-focus-visible/slider:opacity-100")}
    style:left="{ratio(shown) * 100}%"></div>
  {#if format && (dragging ?? hover) !== null && !disabled}
    <div class="pointer-events-none absolute bottom-full mb-1.5 -translate-x-1/2 rounded bg-popover px-1.5 py-0.5 text-[10px] text-popover-foreground tabular-nums shadow-md"
      style:left="{ratio((dragging ?? hover)!) * 100}%">{format((dragging ?? hover)!)}</div>
  {/if}
</div>

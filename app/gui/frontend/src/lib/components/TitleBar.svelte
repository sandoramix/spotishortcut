<script lang="ts">
  // Our own window title bar (the system one is hidden where supported).
  // Mouse-down on empty space hands the drag to the OS: native move and Snap.
  import type { Snippet } from "svelte";
  import CopyIcon from "@lucide/svelte/icons/copy";
  import MinusIcon from "@lucide/svelte/icons/minus";
  import SquareIcon from "@lucide/svelte/icons/square";
  import CompactMenu from "$lib/components/CompactMenu.svelte";
  import XIcon from "@lucide/svelte/icons/x";
  import AppLogo from "$lib/components/AppLogo.svelte";
  import { api } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { ui } from "$lib/ui.svelte";
  import { cn } from "$lib/utils";

  let { compact = false, tools }: {
    /** Mini player: thinner, no maximize, no title text. */
    compact?: boolean;
    /** Extra buttons shown before the window buttons. */
    tools?: Snippet;
  } = $props();


  function onmousedown(e: MouseEvent) {
    // Only empty bar space drags; buttons keep working.
    if (e.button !== 0 || (e.target as HTMLElement).closest("button, input, a")) return;
    if (e.detail === 2) return; // double-click is handled below
    api.window_drag();
  }

  async function toggleMaximize() {
    ui.maximized = await api.window_toggle_maximize();
  }
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<header
  class={cn("flex shrink-0 items-center gap-2 select-none", compact ? "h-7 pr-0 pl-2" : "h-9 pr-0 pl-3")}
  {onmousedown}
  ondblclick={(e) => !compact && !(e.target as HTMLElement).closest("button") && toggleMaximize()}
>
  <AppLogo class={compact ? "size-3.5" : "size-4"} />
  {#if !compact}<span class="text-xs font-medium text-muted-foreground">SpotiShortcut</span>{/if}
  <div class="ml-auto flex h-full items-center">
    {@render tools?.()}
    {#if compact}<CompactMenu />{/if}
    <button class={cn("grid h-full place-items-center text-muted-foreground transition-colors hover:bg-foreground/10 hover:text-foreground", compact ? "w-8" : "w-11")}
      aria-label={t("window_minimize")} title={t("window_minimize")} onclick={() => api.window_minimize()}>
      <MinusIcon class="size-4" />
    </button>
    {#if !compact}
      <button class="grid h-full w-11 place-items-center text-muted-foreground transition-colors hover:bg-foreground/10 hover:text-foreground"
        aria-label={ui.maximized ? t("window_restore") : t("window_maximize")} title={ui.maximized ? t("window_restore") : t("window_maximize")}
        onclick={toggleMaximize}>
        {#if ui.maximized}<CopyIcon class="size-3.5 -scale-x-100" />{:else}<SquareIcon class="size-3.5" />{/if}
      </button>
    {/if}
    <button class={cn("grid h-full place-items-center text-muted-foreground transition-colors hover:bg-[#c42b1c] hover:text-white", compact ? "w-8" : "w-11")}
      aria-label={t("window_close")} title={t("window_close")} onclick={() => api.window_close()}>
      <XIcon class="size-4" />
    </button>
  </div>
</header>

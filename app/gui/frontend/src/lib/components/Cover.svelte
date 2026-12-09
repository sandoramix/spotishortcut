<script lang="ts">
  import MusicIcon from "@lucide/svelte/icons/music";
  import { smallImage } from "$lib/format";
  import { cn } from "$lib/utils";

  let { src, class: className = "size-10", large = false }: {
    src: string | null | undefined;
    class?: string;
    /** A big cover: full resolution instead of the 64 px thumbnail. */
    large?: boolean;
  } = $props();

  const url = $derived(src && !large ? smallImage(src) : src);
</script>

{#if url}
  <img src={url} alt="" loading="lazy" decoding="async" class={cn("shrink-0 rounded-md bg-muted object-cover", className)} />
{:else}
  <div class={cn("grid shrink-0 place-items-center rounded-md bg-muted text-muted-foreground", className)}>
    <MusicIcon class="size-1/2 max-h-6 max-w-6 opacity-60" />
  </div>
{/if}

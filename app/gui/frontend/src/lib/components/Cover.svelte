<script lang="ts">
  import MusicIcon from "@lucide/svelte/icons/music";
  import { cn } from "$lib/utils";

  let { src, class: className = "size-10" }: { src: string | null | undefined; class?: string } = $props();
</script>

{#if src}
  <img {src} alt="" loading="lazy" class={cn("shrink-0 rounded-md bg-muted object-cover", className)} />
{:else}
  <div class={cn("grid shrink-0 place-items-center rounded-md bg-muted text-muted-foreground", className)}>
    <MusicIcon class="size-1/2 max-h-6 max-w-6 opacity-60" />
  </div>
{/if}

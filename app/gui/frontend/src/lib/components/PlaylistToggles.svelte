<script lang="ts">
  // The playing song's membership in each visible playlist, as switches.
  import Cover from "$lib/components/Cover.svelte";
  import { Switch } from "$lib/components/ui/switch";
  import type { NowPlayingPlaylist } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { cn } from "$lib/utils";

  let { playlists, filter = "", pending, onToggle, dense = false, class: className }: {
    playlists: NowPlayingPlaylist[];
    filter?: string;
    pending: string | null | undefined;
    onToggle: (playlistId: string, present: boolean) => void;
    /** Mini player: smaller rows, no cards. */
    dense?: boolean;
    class?: string;
  } = $props();

  const shown = $derived(
    playlists
      .filter((p) => p.name.toLowerCase().includes(filter.toLowerCase()))
      .toSorted((a, b) => a.name.localeCompare(b.name)),
  );
</script>

{#if !playlists.length}
  <p class="text-xs text-muted-foreground">{t("playlists_none_yet")}</p>
{:else}
  <div class={cn("grid min-w-0 grid-cols-[minmax(0,1fr)]", dense ? "gap-0.5" : "gap-2", className)}>
    {#each shown as p (p.id)}
      <label
        class={cn(
          "flex min-w-0 cursor-pointer items-center transition-colors",
          dense ? "gap-2 rounded-md px-1.5 py-1 hover:bg-accent/60" : "surface gap-3 p-2 pr-3 hover:bg-accent/60",
          p.contains && !dense && "border-primary/25",
        )}
      >
        <Cover src={p.image_url} class={dense ? "size-6 rounded" : "size-9"} />
        <span class={cn("min-w-0 flex-1 truncate", dense ? "text-xs" : "text-sm")} title={p.name}>{p.name}</span>
        <Switch size={dense ? "sm" : "default"} checked={p.contains} disabled={pending === p.id}
          onCheckedChange={(present) => onToggle(p.id, present)} />
      </label>
    {/each}
  </div>
{/if}

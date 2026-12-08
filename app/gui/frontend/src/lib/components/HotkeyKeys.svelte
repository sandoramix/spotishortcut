<script lang="ts">
  import { Kbd, KbdGroup } from "$lib/components/ui/kbd";
  import { hotkeyParts, keyLabel } from "$lib/format";

  let { hotkey }: { hotkey: string } = $props();
</script>

<KbdGroup>
  {#each hotkeyParts(hotkey) as key, i (i)}
    {#if i}<span class="text-xs text-muted-foreground">+</span>{/if}
    <Kbd>{keyLabel(key)}</Kbd>
  {/each}
</KbdGroup>

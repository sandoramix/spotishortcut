<script lang="ts">
  import { QueryClientProvider } from "@tanstack/svelte-query";
  import Shell from "$lib/Shell.svelte";
  import { Toaster } from "$lib/components/ui/sonner";
  import * as Tooltip from "$lib/components/ui/tooltip";
  import { queryClient } from "$lib/queries";

  // The mini player is narrow: toasts get a tighter margin.
  let width = $state(window.innerWidth);
  const narrow = $derived(width < 480);
</script>

<svelte:window bind:innerWidth={width} />

<QueryClientProvider client={queryClient}>
  <Tooltip.Provider delayDuration={300}>
    <Shell />
  </Tooltip.Provider>
</QueryClientProvider>

<Toaster position="bottom-right" closeButton gap={6} visibleToasts={3} offset={narrow ? 8 : { bottom: 84, right: 16 }} duration={2500} />

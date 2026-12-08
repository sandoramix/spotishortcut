<script lang="ts">
  // Turns new backend log entries into toasts and refreshes data they may affect.
  import { createQuery } from "@tanstack/svelte-query";
  import { toast } from "svelte-sonner";
  import { tm } from "$lib/i18n/index.svelte";
  import { invalidateLibrary, queries } from "$lib/queries";

  const events = createQuery(() => queries.events());
  let lastSeen: number | null = null; // null until first load: old entries don't toast

  $effect(() => {
    const entries = events.data;
    if (!entries) return;
    const newest = entries.at(-1)?.id ?? 0;
    if (lastSeen === null) {
      lastSeen = newest;
      return;
    }
    const fresh = entries.filter((e) => e.id > lastSeen!);
    if (!fresh.length) return;
    lastSeen = newest;
    for (const e of fresh) {
      if (e.level === "success") toast.success(tm(e.message));
      else if (e.level === "warning") toast.warning(tm(e.message));
      else if (e.level === "error") toast.error(tm(e.message));
    }
    invalidateLibrary();
  });
</script>

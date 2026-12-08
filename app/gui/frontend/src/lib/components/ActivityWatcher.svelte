<script lang="ts">
  // Turns new backend log entries into toasts and refreshes data they may affect.
  import { createQuery } from "@tanstack/svelte-query";
  import type { Level } from "$lib/api.gen";
  import { toast } from "svelte-sonner";
  import { tm } from "$lib/i18n/index.svelte";
  import { invalidateLibrary, queries } from "$lib/queries";

  const events = createQuery(() => queries.events());
  const appState = createQuery(() => queries.state());

  // How long each kind stays; the same text again replaces the toast instead of stacking.
  const DURATION: Partial<Record<Level, number>> = { success: 2000, warning: 3500, error: 5000 };
  const SHOWN: Record<string, Level[]> = { all: ["success", "warning", "error"], problems: ["warning", "error"], off: [] };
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
    const shown = SHOWN[appState.data?.notifications ?? "problems"] ?? [];
    for (const e of fresh) {
      if (!shown.includes(e.level)) continue;
      const text = tm(e.message);
      const options = { id: text, duration: DURATION[e.level] };
      if (e.level === "success") toast.success(text, options);
      else if (e.level === "warning") toast.warning(text, options);
      else if (e.level === "error") toast.error(text, options);
    }
    invalidateLibrary();
  });
</script>

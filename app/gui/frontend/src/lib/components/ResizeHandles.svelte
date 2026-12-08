<script lang="ts">
  // Invisible strips along the edges of the frameless window: a mouse-down
  // starts the native resize from that edge.
  import { api, type ResizeEdge } from "$lib/api.gen";

  const EDGES: { edge: ResizeEdge; class: string }[] = [
    { edge: "top", class: "top-0 inset-x-2 h-1 cursor-ns-resize" },
    { edge: "bottom", class: "bottom-0 inset-x-2 h-1 cursor-ns-resize" },
    { edge: "left", class: "left-0 inset-y-2 w-1 cursor-ew-resize" },
    { edge: "right", class: "right-0 inset-y-2 w-1 cursor-ew-resize" },
    { edge: "top_left", class: "top-0 left-0 size-2 cursor-nwse-resize" },
    { edge: "top_right", class: "top-0 right-0 size-2 cursor-nesw-resize" },
    { edge: "bottom_left", class: "bottom-0 left-0 size-2 cursor-nesw-resize" },
    { edge: "bottom_right", class: "bottom-0 right-0 size-2 cursor-nwse-resize" },
  ];
</script>

{#each EDGES as e (e.edge)}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class="fixed z-[100] {e.class}" onmousedown={(ev) => ev.button === 0 && api.window_resize(e.edge)}></div>
{/each}

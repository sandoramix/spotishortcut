<script lang="ts">
  import icon from "$assets/icon.png";
  import { cn } from "$lib/utils";

  let { class: className = "size-8" }: { class?: string } = $props();
</script>

<img src={icon} alt="" class={cn("shrink-0", className)} />

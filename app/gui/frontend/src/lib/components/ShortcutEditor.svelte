<script lang="ts">
  // Global host of the shortcut dialog: loads the list, saves, shows problems.
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import { api, type Message, type Shortcut } from "$lib/api.gen";
  import { keys, queries } from "$lib/queries";
  import { shortcutEditor } from "$lib/shortcutEditor.svelte";
  import ShortcutDialog from "$lib/views/ShortcutDialog.svelte";

  const client = useQueryClient();
  const query = createQuery(() => queries.shortcuts());
  let errors = $state<Message[]>([]);

  $effect(() => {
    if (shortcutEditor.open) errors = [];
  });

  const save = createMutation(() => ({
    mutationFn: api.save_shortcuts,
    onSuccess: (res) => {
      if (!res.ok) {
        errors = res.errors;
        return;
      }
      shortcutEditor.open = false;
      client.invalidateQueries({ queryKey: keys.shortcuts });
    },
  }));

  function submit(shortcut: Shortcut) {
    const list = [...query.data!.shortcuts];
    if (shortcutEditor.index === null) list.push(shortcut);
    else list[shortcutEditor.index] = shortcut;
    save.mutate(list);
  }
</script>

{#if query.data}
  <ShortcutDialog
    bind:open={shortcutEditor.open}
    data={query.data}
    editIndex={shortcutEditor.index}
    preset={shortcutEditor.preset}
    {errors}
    saving={save.isPending}
    onSave={submit}
  />
{/if}

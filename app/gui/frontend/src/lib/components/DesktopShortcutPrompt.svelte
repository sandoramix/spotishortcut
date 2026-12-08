<script lang="ts">
  // First start of an installed release: offer a Desktop icon, once.
  // Either answer is remembered; Settings can change it later.
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import * as AlertDialog from "$lib/components/ui/alert-dialog";
  import { api } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { keys, queries } from "$lib/queries";

  const client = useQueryClient();
  const appState = createQuery(() => queries.state());
  const answer = createMutation(() => ({
    mutationFn: api.set_desktop_shortcut,
    onSettled: () => {
      client.invalidateQueries({ queryKey: keys.state });
      client.invalidateQueries({ queryKey: keys.settings });
    },
  }));

  let dismissed = $state(false);
  const open = $derived(!dismissed && appState.data?.status === "ready" && !!appState.data?.ask_desktop_shortcut);

  function reply(add: boolean) {
    dismissed = true;
    answer.mutate(add);
  }
</script>

<AlertDialog.Root open={open} onOpenChange={(o) => { if (!o && open) reply(false); }}>
  <AlertDialog.Content class="max-w-sm">
    <AlertDialog.Header>
      <AlertDialog.Title>{t("desktop_prompt_title")}</AlertDialog.Title>
      <AlertDialog.Description>{t("desktop_prompt_text")}</AlertDialog.Description>
    </AlertDialog.Header>
    <AlertDialog.Footer>
      <AlertDialog.Cancel onclick={() => reply(false)}>{t("desktop_prompt_no")}</AlertDialog.Cancel>
      <AlertDialog.Action onclick={() => reply(true)}>{t("desktop_prompt_yes")}</AlertDialog.Action>
    </AlertDialog.Footer>
  </AlertDialog.Content>
</AlertDialog.Root>

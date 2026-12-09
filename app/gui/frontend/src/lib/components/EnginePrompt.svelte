<script lang="ts">
  // Linux with NVIDIA graphics: offer the Chromium build, once.
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import { toast } from "svelte-sonner";
  import * as AlertDialog from "$lib/components/ui/alert-dialog";
  import { api } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { keys, queries } from "$lib/queries";

  const client = useQueryClient();
  const appState = createQuery(() => queries.state());
  const refresh = () => client.invalidateQueries({ queryKey: keys.state });
  const dismiss = createMutation(() => ({ mutationFn: api.dismiss_engine_suggestion, onSettled: refresh }));
  const switchEngine = createMutation(() => ({
    mutationFn: () => api.switch_engine("chromium"),
    onMutate: () => { toast.loading(t("engine_switching"), { id: "engine" }); },
    onSettled: () => { toast.dismiss("engine"); refresh(); },
  }));

  let answered = $state(false);
  // One question at a time: the Desktop icon one goes first.
  const open = $derived(!answered && appState.data?.status === "ready" && !!appState.data?.suggest_engine
    && !appState.data?.ask_desktop_shortcut);

  function reply(change: boolean) {
    answered = true;
    if (change) switchEngine.mutate();
    else dismiss.mutate();
  }
</script>

<AlertDialog.Root open={open} onOpenChange={(o) => { if (!o && open) reply(false); }}>
  <AlertDialog.Content class="max-w-sm">
    <AlertDialog.Header>
      <AlertDialog.Title>{t("engine_prompt_title")}</AlertDialog.Title>
      <AlertDialog.Description>{t("engine_prompt_text")}</AlertDialog.Description>
    </AlertDialog.Header>
    <AlertDialog.Footer>
      <AlertDialog.Cancel onclick={() => reply(false)}>{t("engine_prompt_no")}</AlertDialog.Cancel>
      <AlertDialog.Action onclick={() => reply(true)}>{t("engine_prompt_yes")}</AlertDialog.Action>
    </AlertDialog.Footer>
  </AlertDialog.Content>
</AlertDialog.Root>

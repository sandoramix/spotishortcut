<script lang="ts">
  import { createMutation, useQueryClient } from "@tanstack/svelte-query";
  import AlertIcon from "@lucide/svelte/icons/triangle-alert";
  import LoaderIcon from "@lucide/svelte/icons/loader-circle";
  import LogInIcon from "@lucide/svelte/icons/log-in";
  import RefreshIcon from "@lucide/svelte/icons/refresh-cw";
  import AppLogo from "$lib/components/AppLogo.svelte";
  import * as Alert from "$lib/components/ui/alert";
  import { Button } from "$lib/components/ui/button";
  import { api, type Status } from "$lib/api.gen";
  import { t } from "$lib/i18n/index.svelte";
  import { keys } from "$lib/queries";

  let { status, error }: { status: Status; error: string | null } = $props();

  const client = useQueryClient();
  const retry = createMutation(() => ({
    mutationFn: api.retry_connect,
    onSettled: () => client.invalidateQueries({ queryKey: keys.state }),
  }));
</script>

<div class="grid h-full place-items-center px-6">
  {#if status === "logged_out"}
    <div class="max-w-md space-y-3 text-center">
      <AppLogo class="mx-auto size-12" />
      <h2 class="text-xl font-semibold">{t("logged_out_title")}</h2>
      <p class="text-sm text-muted-foreground">{t("logged_out_hint")}</p>
      <Button disabled={retry.isPending} onclick={() => retry.mutate()}><LogInIcon /> {t("logged_out_login")}</Button>
    </div>
  {:else if status === "error"}
    <div class="w-full max-w-md space-y-4 text-center">
      <Alert.Root variant="destructive" class="text-left">
        <AlertIcon />
        <Alert.Title>{t("connect_failed_title")}</Alert.Title>
        <!-- Raw error from Spotify/the network: not translatable. -->
        <Alert.Description class="selectable">{error}</Alert.Description>
      </Alert.Root>
      <Button disabled={retry.isPending} onclick={() => retry.mutate()}><RefreshIcon /> {t("common_retry")}</Button>
    </div>
  {:else}
    <div class="max-w-md space-y-3 text-center">
      <LoaderIcon class="mx-auto size-8 animate-spin text-primary" />
      <h2 class="text-xl font-semibold">{t("connecting_title")}</h2>
      <p class="text-sm text-muted-foreground">{t("connecting_hint")}</p>
    </div>
  {/if}
</div>

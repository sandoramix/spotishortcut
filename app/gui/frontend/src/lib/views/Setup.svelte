<script lang="ts">
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import ExternalLinkIcon from "@lucide/svelte/icons/external-link";
  import AppLogo from "$lib/components/AppLogo.svelte";
  import LanguagePicker from "$lib/components/LanguagePicker.svelte";
  import { Badge } from "$lib/components/ui/badge";
  import { Button } from "$lib/components/ui/button";
  import * as Card from "$lib/components/ui/card";
  import { Input } from "$lib/components/ui/input";
  import { Label } from "$lib/components/ui/label";
  import * as RadioGroup from "$lib/components/ui/radio-group";
  import { api, type Location } from "$lib/api.gen";
  import { CLIENT_ID_RE } from "$lib/format";
  import { t } from "$lib/i18n/index.svelte";
  import { keys, queries } from "$lib/queries";
  import { cn } from "$lib/utils";

  let { language }: { language: string | null } = $props();

  const options = createQuery(() => queries.setupOptions());
  const client = useQueryClient();

  let location = $state<Location>("user");
  let clientId = $state("");

  const trimmed = $derived(clientId.trim());
  const valid = $derived(CLIENT_ID_RE.test(trimmed));
  const hint = $derived(
    valid ? t("setup_client_id_ok") : trimmed ? t("setup_client_id_progress", { count: trimmed.length }) : t("setup_client_id_hint"),
  );

  const LOCATION_TEXT = {
    user: { label: "setup_location_user", hint: "setup_location_user_hint" },
    app: { label: "setup_location_app", hint: "setup_location_app_hint" },
  } as const;

  // Errors (e.g. an invalid Client ID) are shown as a toast by the mutation cache.
  const connect = createMutation(() => ({
    mutationFn: () => api.complete_setup(location, trimmed),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.state }),
  }));
</script>

<div class="h-full overflow-y-auto">
  <div class="mx-auto max-w-2xl space-y-6 px-6 py-10">
    <header class="space-y-2">
      <div class="flex items-center gap-3">
        <AppLogo class="size-10" />
        <h1 class="flex-1 text-3xl font-bold tracking-tight">{t("setup_title")}</h1>
        <LanguagePicker saved={language} class="w-40" />
      </div>
      <p class="text-muted-foreground">{t("setup_subtitle")}</p>
    </header>

    {#if options.data}
      {@const opts = options.data}
      <Card.Root>
        <Card.Header>
          <Card.Title class="flex items-center gap-2"><Badge>1</Badge> {t("setup_location_title")}</Card.Title>
          <Card.Description>{t("setup_location_description")}</Card.Description>
        </Card.Header>
        <Card.Content>
          <RadioGroup.Root bind:value={() => location, (v) => (location = v as Location)} class="gap-3">
            {#each opts.locations as loc (loc.id)}
              <Label
                for="loc-{loc.id}"
                class={cn(
                  "flex cursor-pointer items-start gap-3 rounded-lg border p-4 font-normal transition-colors",
                  location === loc.id ? "border-primary bg-primary/5" : "hover:bg-accent/50",
                )}
              >
                <RadioGroup.Item value={loc.id} id="loc-{loc.id}" class="mt-0.5" />
                <span class="min-w-0 space-y-1">
                  <span class="block font-medium">{t(LOCATION_TEXT[loc.id].label)}</span>
                  <span class="selectable block font-mono text-xs break-all text-muted-foreground">{loc.path}</span>
                  <span class="block text-xs text-muted-foreground">{t(LOCATION_TEXT[loc.id].hint)}</span>
                </span>
              </Label>
            {/each}
          </RadioGroup.Root>
        </Card.Content>
      </Card.Root>

      <Card.Root class="selectable">
        <Card.Header>
          <Card.Title class="flex items-center gap-2"><Badge>2</Badge> {t("setup_spotify_title")}</Card.Title>
          <Card.Description>{t("setup_spotify_description")}</Card.Description>
        </Card.Header>
        <Card.Content class="space-y-4">
          <ol class="list-inside list-decimal space-y-1 text-sm">
            <li>{t("setup_step_open")}</li>
            <li>{t("setup_step_create")}</li>
            <li>{t("setup_step_redirect", { url: opts.redirect_url })}</li>
            <li>{t("setup_step_api")}</li>
            <li>{t("setup_step_copy")}</li>
          </ol>
          <div class="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" onclick={() => api.open_dashboard()}>
              <ExternalLinkIcon /> {t("setup_open_dashboard")}
            </Button>
            <span class="text-sm text-muted-foreground">{t("setup_redirect_label")}</span>
            <code class="rounded-sm bg-muted px-1.5 py-0.5 text-xs select-all">{opts.redirect_url}</code>
          </div>
          <div class="space-y-1.5">
            <Label for="client-id">{t("client_id_label")}</Label>
            <Input
              id="client-id"
              bind:value={clientId}
              spellcheck={false}
              autocomplete="off"
              maxlength={40}
              placeholder={t("client_id_placeholder")}
              class="font-mono"
              aria-invalid={trimmed.length > 0 && !valid}
            />
            <p class={cn("text-xs", valid ? "text-primary" : "text-muted-foreground")}>{hint}</p>
          </div>
        </Card.Content>
        <Card.Footer class="justify-end">
          <Button disabled={!valid || connect.isPending} onclick={() => connect.mutate()}>{t("setup_connect")}</Button>
        </Card.Footer>
      </Card.Root>
    {/if}
  </div>
</div>

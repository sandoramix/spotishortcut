<script lang="ts">
  import { createMutation, useQueryClient } from "@tanstack/svelte-query";
  import LanguagesIcon from "@lucide/svelte/icons/languages";
  import * as Select from "$lib/components/ui/select";
  import { api } from "$lib/api.gen";
  import { applyLanguage, locales, t } from "$lib/i18n/index.svelte";
  import { keys } from "$lib/queries";

  let { saved, class: className = "w-48" }: { saved: string | null; class?: string } = $props();

  const SYSTEM = "system";
  const client = useQueryClient();
  const save = createMutation(() => ({
    mutationFn: (language: string | null) => api.set_language(language),
    onMutate: (language) => applyLanguage(language), // switch right away
    onSettled: () => {
      client.invalidateQueries({ queryKey: keys.state });
      client.invalidateQueries({ queryKey: keys.settings });
    },
  }));

  const value = $derived(saved ?? SYSTEM);
  const label = $derived(value === SYSTEM ? t("language_system") : (locales[value]?.name ?? value));
</script>

<Select.Root type="single" {value} onValueChange={(v) => save.mutate(v === SYSTEM ? null : v)}>
  <Select.Trigger class={className} aria-label={t("language_label")}>
    <LanguagesIcon class="size-4 opacity-70" />
    {label}
  </Select.Trigger>
  <Select.Content>
    <Select.Item value={SYSTEM} label={t("language_system")} />
    {#each Object.entries(locales) as [code, locale] (code)}
      <Select.Item value={code} label={locale.name} />
    {/each}
  </Select.Content>
</Select.Root>

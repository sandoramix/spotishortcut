<script lang="ts">
  import { untrack } from "svelte";
  import AlertIcon from "@lucide/svelte/icons/triangle-alert";
  import CircleIcon from "@lucide/svelte/icons/circle";
  import PlayIcon from "@lucide/svelte/icons/play";
  import HotkeyKeys from "$lib/components/HotkeyKeys.svelte";
  import * as Alert from "$lib/components/ui/alert";
  import { Button } from "$lib/components/ui/button";
  import * as Dialog from "$lib/components/ui/dialog";
  import { Label } from "$lib/components/ui/label";
  import * as Select from "$lib/components/ui/select";
  import { api, type Message, type Shortcut, type ShortcutsData } from "$lib/api.gen";
  import { actionLabel, t, tm } from "$lib/i18n/index.svelte";

  let {
    open = $bindable(false),
    data,
    editIndex,
    preset = null,
    errors,
    saving,
    onSave,
  }: {
    open?: boolean;
    data: ShortcutsData;
    editIndex: number | null; // null = new shortcut
    preset?: Partial<Shortcut> | null; // initial fields of a new shortcut
    errors: Message[];
    saving: boolean;
    onSave: (shortcut: Shortcut) => void;
  } = $props();

  let action = $state("");
  let hotkey = $state("");
  let playlistId = $state("");
  let recording = $state(false);

  // Load the edited shortcut (or defaults) each time the dialog opens.
  // (untrack: a background refetch of `data` must not wipe edits in progress)
  $effect(() => {
    if (!open) return;
    const index = editIndex;
    const initial = preset;
    untrack(() => {
      const existing = index === null ? initial : data.shortcuts[index];
      action = existing?.action ?? data.actions[0]?.id ?? "";
      hotkey = existing?.hotkey ?? "";
      playlistId = existing?.playlist_id ?? "";
    });
  });

  const info = $derived(data.actions.find((a) => a.id === action));
  const playlistName = $derived(data.playlists.find((p) => p.id === playlistId)?.name);
  const sharedWith = $derived(
    data.shortcuts
      .filter((s, i) => i !== editIndex && hotkey && s.hotkey === hotkey)
      .map((s) => actionLabel(s.action)),
  );

  async function toggleRecording() {
    if (recording) {
      await api.cancel_record();
      return;
    }
    recording = true;
    try {
      const recorded = await api.record_hotkey();
      if (recorded) hotkey = recorded;
    } finally {
      recording = false;
    }
  }

  // While recording, keys pressed in this window must not click buttons or close the dialog.
  $effect(() => {
    if (!recording) return;
    const swallow = (e: KeyboardEvent) => {
      e.preventDefault();
      e.stopPropagation();
    };
    window.addEventListener("keydown", swallow, true);
    return () => window.removeEventListener("keydown", swallow, true);
  });

  // Closing the dialog mid-recording stops the recorder.
  $effect(() => {
    if (!open && recording) api.cancel_record();
  });

  // Hotkeys you'd hit while typing, or that the system already uses.
  let warning = $state<string | null>(null);
  $effect(() => {
    const h = hotkey;
    if (!h) {
      warning = null;
      return;
    }
    let stale = false;
    api.hotkey_warning(h).then((w) => { if (!stale) warning = w; });
    return () => { stale = true; };
  });

  const canTry = $derived(!!action && (!info?.needs_playlist || !!playlistId) && !["close", "pause", "showWindow"].includes(action));

  function save() {
    onSave({ action, hotkey, playlist_id: info?.needs_playlist ? playlistId || null : null });
  }
</script>

<Dialog.Root bind:open>
  <Dialog.Content class="sm:max-w-lg">
    <Dialog.Header>
      <Dialog.Title>{editIndex === null ? t("shortcuts_add") : t("shortcuts_edit")}</Dialog.Title>
      <Dialog.Description>{t("shortcuts_dialog_hint")}</Dialog.Description>
    </Dialog.Header>

    <div class="space-y-4">
      <div class="space-y-1.5">
        <Label>{t("shortcuts_col_action")}</Label>
        <Select.Root type="single" bind:value={action}>
          <Select.Trigger class="w-full">{info ? actionLabel(info.id) : t("shortcuts_choose_action")}</Select.Trigger>
          <Select.Content>
            {#each data.actions as a (a.id)}
              <Select.Item value={a.id} label={actionLabel(a.id)}>{actionLabel(a.id)}</Select.Item>
            {/each}
          </Select.Content>
        </Select.Root>
      </div>

      <div class="space-y-1.5">
        <Label>{t("shortcuts_col_hotkey")}</Label>
        <div class="flex items-center gap-2">
          <div class="flex min-h-9 flex-1 items-center rounded-md border bg-muted/40 px-3">
            {#if recording}
              <span class="flex items-center gap-2 text-sm text-muted-foreground">
                <CircleIcon class="size-2.5 animate-pulse fill-destructive text-destructive" /> {t("shortcuts_recording")}
              </span>
            {:else if hotkey}
              <HotkeyKeys {hotkey} />
            {:else}
              <span class="text-sm text-muted-foreground">{t("shortcuts_no_hotkey")}</span>
            {/if}
          </div>
          <Button variant="outline" onclick={toggleRecording}>
            {#if recording}{t("common_cancel")}{:else}<CircleIcon class="fill-destructive text-destructive" /> {t("shortcuts_record")}{/if}
          </Button>
        </div>
      </div>

      {#if info?.needs_playlist}
        <div class="space-y-1.5">
          <Label>{t("shortcuts_col_playlist")}</Label>
          <Select.Root type="single" bind:value={playlistId}>
            <Select.Trigger class="w-full">
              {playlistName ?? (data.playlists.length ? t("shortcuts_choose_playlist") : t("shortcuts_no_playlists"))}
            </Select.Trigger>
            <Select.Content>
              {#each data.playlists as p (p.id)}
                <Select.Item value={p.id} label={p.name}>{p.name}</Select.Item>
              {/each}
            </Select.Content>
          </Select.Root>
        </div>
      {/if}

      {#if recording}
        <p class="text-xs text-muted-foreground">{t("shortcuts_record_hint")}</p>
      {/if}
      {#if warning && !recording}
        <Alert.Root>
          <AlertIcon class="text-warning" />
          <Alert.Description>{warning === "typing" ? t("shortcuts_warn_typing") : t("shortcuts_warn_reserved")}</Alert.Description>
        </Alert.Root>
      {/if}
      {#if sharedWith.length}
        <Alert.Root>
          <AlertIcon class="text-warning" />
          <Alert.Description>{t("shortcuts_also_used_by", { actions: sharedWith })}</Alert.Description>
        </Alert.Root>
      {/if}
      {#if errors.length}
        <Alert.Root variant="destructive">
          <Alert.Description>
            <ul class="list-inside list-disc">{#each errors as e, i (i)}<li>{tm(e)}</li>{/each}</ul>
          </Alert.Description>
        </Alert.Root>
      {/if}
    </div>

    <Dialog.Footer>
      <Button variant="ghost" class="sm:mr-auto" disabled={!canTry} title={t("shortcuts_try_hint")}
        onclick={() => api.try_shortcut({ action, hotkey, playlist_id: info?.needs_playlist ? playlistId || null : null })}>
        <PlayIcon /> {t("shortcuts_try")}
      </Button>
      <Button variant="ghost" onclick={() => (open = false)}>{t("common_cancel")}</Button>
      <Button disabled={saving || recording} onclick={save}>{t("common_save")}</Button>
    </Dialog.Footer>
  </Dialog.Content>
</Dialog.Root>

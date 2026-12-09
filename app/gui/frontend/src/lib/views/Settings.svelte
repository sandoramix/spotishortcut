<script lang="ts">
  import { createMutation, createQuery, useQueryClient } from "@tanstack/svelte-query";
  import ExternalLinkIcon from "@lucide/svelte/icons/external-link";
  import FolderInputIcon from "@lucide/svelte/icons/folder-input";
  import RefreshIcon from "@lucide/svelte/icons/refresh-cw";
  import FolderOpenIcon from "@lucide/svelte/icons/folder-open";
  import PencilIcon from "@lucide/svelte/icons/pencil";
  import TrashIcon from "@lucide/svelte/icons/trash-2";
  import FileArchiveIcon from "@lucide/svelte/icons/file-archive";
  import FolderIcon from "@lucide/svelte/icons/folder";
  import LoaderIcon from "@lucide/svelte/icons/loader-circle";
  import LogOutIcon from "@lucide/svelte/icons/log-out";
  import { longDate } from "$lib/format";
  import ConfirmDialog from "$lib/components/ConfirmDialog.svelte";
  import * as AlertDialog from "$lib/components/ui/alert-dialog";
  import LanguagePicker from "$lib/components/LanguagePicker.svelte";
  import { Button, buttonVariants } from "$lib/components/ui/button";
  import * as Card from "$lib/components/ui/card";
  import { Input } from "$lib/components/ui/input";
  import { ScrollArea } from "$lib/components/ui/scroll-area";
  import { Switch } from "$lib/components/ui/switch";
  import { api, type Level } from "$lib/api.gen";
  import { i18n, t, tm } from "$lib/i18n/index.svelte";
  import { keys, queries } from "$lib/queries";
  import { cn } from "$lib/utils";

  let { tray }: { tray: boolean } = $props();

  const client = useQueryClient();
  const settings = createQuery(() => queries.settings());
  const events = createQuery(() => queries.events()); // shared with ActivityWatcher (same cache entry)
  const activity = $derived((events.data ?? []).toReversed());

  let editing = $state(false);
  let newClientId = $state("");
  let uninstallOpen = $state(false);
  let keepData = $state(true);
  let logoutOpen = $state(false);
  let deleteHistory = $state(false);

  const logout = createMutation(() => ({
    mutationFn: api.logout,
    onSuccess: () => {
      // Nothing of this account may show after the next login.
      for (const queryKey of [keys.nowPlaying, keys.playlists, keys.shortcuts]) client.removeQueries({ queryKey });
      client.invalidateQueries({ queryKey: keys.state });
    },
  }));

  const blockKeys = createMutation(() => ({
    mutationFn: api.set_block_keys,
    onSettled: () => client.invalidateQueries({ queryKey: keys.settings }),
  }));

  const changeClientId = createMutation(() => ({
    mutationFn: () => api.change_client_id(newClientId.trim()),
    onSuccess: () => {
      editing = false;
      newClientId = "";
      client.invalidateQueries({ queryKey: keys.settings });
    },
  }));

  // Data folder: one click to the per-user folder (or back next to the app).
  const moveData = createMutation(() => ({
    mutationFn: api.move_data,
    onSuccess: () => {
      client.invalidateQueries({ queryKey: keys.settings });
      client.invalidateQueries({ queryKey: keys.state });
    },
  }));
  const userFolder = $derived(settings.data?.data_locations.find((l) => l.id === "user"));
  const appFolder = $derived(settings.data?.data_locations.find((l) => l.id === "app"));

  // Listening history: import Spotify's data export, or forget it all.
  const library = createQuery(() => queries.libraryInfo());
  const history = $derived(library.data?.history);
  const importHistory = createMutation(() => ({
    mutationFn: api.history_import,
    onSuccess: () => client.invalidateQueries({ queryKey: keys.playlists }),
  }));
  let clearOpen = $state(false);
  const clearHistory = createMutation(() => ({
    mutationFn: api.history_clear,
    onSuccess: () => { importHistory.reset(); client.invalidateQueries({ queryKey: keys.playlists }); },
  }));

  // Which backend activity pops up as toasts.
  const appState = createQuery(() => queries.state());
  const setNotifications = createMutation(() => ({
    mutationFn: api.set_notifications,
    onSettled: () => client.invalidateQueries({ queryKey: keys.state }),
  }));

  // Updates: background check toggle, a manual check, install when downloaded.
  const autoUpdate = createMutation(() => ({
    mutationFn: api.set_auto_update,
    onSettled: () => client.invalidateQueries({ queryKey: keys.settings }),
  }));
  const checkUpdates = createMutation(() => ({
    mutationFn: api.check_updates,
    onSuccess: () => client.invalidateQueries({ queryKey: keys.state }),
  }));
  const installUpdate = createMutation(() => ({ mutationFn: api.install_update }));
  const switchEngine = createMutation(() => ({ mutationFn: api.switch_engine }));

  const autostart = createMutation(() => ({
    mutationFn: api.set_autostart,
    onSettled: () => client.invalidateQueries({ queryKey: keys.settings }),
  }));

  const desktopShortcut = createMutation(() => ({
    mutationFn: api.set_desktop_shortcut,
    onSettled: () => client.invalidateQueries({ queryKey: keys.settings }),
  }));

  const closeToTray = createMutation(() => ({
    mutationFn: api.set_close_to_tray,
    onSettled: () => client.invalidateQueries({ queryKey: keys.settings }),
  }));

  const LEVEL_CLASS: Record<Level, string> = {
    info: "text-muted-foreground",
    success: "text-primary",
    warning: "text-warning",
    error: "text-destructive",
  };
</script>

<div class="max-w-3xl space-y-6 p-8">
  <h1 class="text-2xl font-bold tracking-tight">{t("nav_settings")}</h1>

  <Card.Root>
    <Card.Header>
      <Card.Title>{t("language_label")}</Card.Title>
      <Card.Description>{t("language_description")}</Card.Description>
    </Card.Header>
    <Card.Content class="space-y-4">
      <LanguagePicker saved={settings.data?.language ?? null} />
      <div class="flex flex-wrap items-center justify-between gap-3 text-sm">
        <span>
          <span class="block font-medium">{t("notifications_label")}</span>
          <span class="block text-xs text-muted-foreground">{t("notifications_hint")}</span>
        </span>
        <div class="inline-flex rounded-lg border bg-muted/40 p-0.5">
          {#each ["all", "problems", "off"] as const as level (level)}
            <button type="button" onclick={() => setNotifications.mutate(level)}
              class={cn("rounded-md px-3 py-1 text-sm transition-colors",
                appState.data?.notifications === level ? "bg-background font-medium text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
              {t(`notifications_${level}`)}
            </button>
          {/each}
        </div>
      </div>
    </Card.Content>
  </Card.Root>

  <Card.Root>
    <Card.Header><Card.Title>{t("settings_spotify_title")}</Card.Title></Card.Header>
    <Card.Content class="space-y-4">
      <dl class="grid grid-cols-[8rem_1fr] items-center gap-y-2 text-sm">
        <dt class="text-muted-foreground">{t("client_id_label")}</dt>
        <dd><code class="selectable">{settings.data?.client_id ?? "—"}</code></dd>
        <dt class="text-muted-foreground">{t("setup_redirect_label")}</dt>
        <dd><code class="selectable">{settings.data?.redirect_url ?? ""}</code></dd>
      </dl>
      {#if editing}
        <div class="flex gap-2">
          <Input bind:value={newClientId} placeholder={t("settings_new_client_id")} spellcheck={false} class="font-mono" />
          <Button disabled={changeClientId.isPending} onclick={() => changeClientId.mutate()}>{t("common_save")}</Button>
        </div>
        <p class="text-xs text-muted-foreground">{t("settings_client_id_restart")}</p>
      {/if}
    </Card.Content>
    <Card.Footer class="gap-2">
      <Button variant="ghost" size="sm" onclick={() => (editing = !editing)}><PencilIcon /> {t("settings_change_client_id")}</Button>
      <Button variant="ghost" size="sm" onclick={() => api.open_dashboard()}>
        <ExternalLinkIcon /> {t("settings_dashboard")}
      </Button>
      <Button variant="ghost" size="sm" class="ml-auto text-destructive hover:text-destructive" disabled={logout.isPending}
        onclick={() => { deleteHistory = false; logoutOpen = true; }}><LogOutIcon /> {t("settings_logout")}</Button>
    </Card.Footer>
  </Card.Root>

  <Card.Root>
    <Card.Header>
      <Card.Title>{t("settings_data_title")}</Card.Title>
      <Card.Description>{t("settings_data_description")}</Card.Description>
    </Card.Header>
    <Card.Content class="space-y-3">
      <code class="selectable block text-sm break-all">{settings.data?.data_dir ?? "—"}</code>
      {#if settings.data && settings.data.data_location !== "user" && userFolder}
        <div class="flex items-center gap-3 rounded-lg border border-primary/25 bg-primary/5 p-3">
          <FolderInputIcon class="size-5 shrink-0 text-primary" />
          <div class="min-w-0 flex-1">
            <p class="text-sm font-medium">{t("settings_data_suggest_user")}</p>
            <p class="text-xs text-muted-foreground">{t("settings_data_suggest_user_hint")}</p>
            <code class="selectable text-xs break-all text-muted-foreground">{userFolder.path}</code>
          </div>
          <Button size="sm" disabled={moveData.isPending} onclick={() => moveData.mutate("user")}>
            {t("settings_data_move_user")}
          </Button>
        </div>
      {/if}
    </Card.Content>
    <Card.Footer class="gap-2">
      <Button variant="ghost" size="sm" onclick={() => api.open_data_dir()}><FolderOpenIcon /> {t("settings_open_folder")}</Button>
      {#if settings.data?.data_location === "user" && appFolder}
        <Button variant="ghost" size="sm" title={appFolder.path} disabled={moveData.isPending} onclick={() => moveData.mutate("app")}>
          <FolderInputIcon /> {t("settings_data_move_app")}
        </Button>
      {/if}
    </Card.Footer>
  </Card.Root>

  <Card.Root>
    <Card.Header>
      <Card.Title>{t("history_title")}</Card.Title>
      <Card.Description>{t("history_description")}</Card.Description>
    </Card.Header>
    <Card.Content class="space-y-3 text-sm">
      {#if history}
        <p class="font-medium">
          {history.plays
            ? t("history_summary", { plays: history.plays.toLocaleString(i18n.locale), tracks: history.tracks.toLocaleString(i18n.locale),
                first: longDate(history.first), last: longDate(history.last) })
            : t("history_empty")}
        </p>
        {#if history.recording_error}
          <p class="text-xs text-destructive">{t("history_recording_error", { error: history.recording_error })}</p>
        {/if}
      {/if}
      {#if importHistory.data}
        {@const r = importHistory.data}
        <div class="rounded-lg border border-primary/30 bg-primary/5 p-3">
          <p>{t("history_imported", { added: r.added, plays: r.plays, files: r.files })}</p>
          {#if r.short || r.unmatched}
            <p class="text-xs text-muted-foreground">{t("history_imported_extra", { short: r.short, unmatched: r.unmatched })}</p>
          {/if}
        </div>
      {/if}
      <p class="text-xs text-muted-foreground">{t("history_how")}</p>
    </Card.Content>
    <Card.Footer class="gap-2">
      <Button variant="secondary" size="sm" disabled={importHistory.isPending} onclick={() => importHistory.mutate("zip")}>
        {#if importHistory.isPending}<LoaderIcon class="animate-spin" />{:else}<FileArchiveIcon />{/if} {t("history_import_zip")}
      </Button>
      <Button variant="ghost" size="sm" disabled={importHistory.isPending} onclick={() => importHistory.mutate("folder")}>
        <FolderIcon /> {t("history_import_folder")}
      </Button>
      {#if history?.plays}
        <Button variant="ghost" size="sm" class="ml-auto text-destructive" onclick={() => (clearOpen = true)}>{t("history_clear")}</Button>
      {/if}
    </Card.Footer>
  </Card.Root>

  <ConfirmDialog bind:open={clearOpen} title={t("history_clear_title")} description={t("history_clear_description")}
    confirmLabel={t("history_clear")} onConfirm={() => clearHistory.mutate()} />

  <Card.Root>
    <Card.Header>
      <Card.Title>{t("updates_title")}</Card.Title>
      <Card.Description>
        {settings.data?.version === "dev" ? t("updates_dev") : t("updates_version", { version: settings.data?.version ?? "" })}
      </Card.Description>
    </Card.Header>
    <Card.Content class="space-y-3">
      {#if settings.data?.can_self_update}
        <label class="flex cursor-pointer items-center justify-between gap-4 text-sm">
          <span>
            <span class="block font-medium">{t("updates_auto")}</span>
            <span class="block text-xs text-muted-foreground">{t("updates_auto_hint")}</span>
          </span>
          <Switch checked={settings.data.auto_update} disabled={autoUpdate.isPending}
            onCheckedChange={(on) => autoUpdate.mutate(on)} />
        </label>
      {/if}
      {#if checkUpdates.data}
        {@const r = checkUpdates.data}
        <p class="text-sm">
          {#if r.ready}{t("updates_ready", { version: r.ready })}
          {:else if r.latest}{t("updates_available", { version: r.latest })}
          {:else}{t("updates_none")}{/if}
        </p>
      {/if}
    </Card.Content>
    <Card.Footer class="gap-2">
      <Button variant="ghost" size="sm" disabled={checkUpdates.isPending} onclick={() => checkUpdates.mutate()}>
        <RefreshIcon class={cn(checkUpdates.isPending && "animate-spin")} /> {t("updates_check")}
      </Button>
      {#if checkUpdates.data?.ready}
        <Button size="sm" disabled={installUpdate.isPending} onclick={() => installUpdate.mutate()}>
          {t("update_restart", { version: checkUpdates.data.ready })}
        </Button>
      {:else if checkUpdates.data?.latest}
        <Button variant="secondary" size="sm" onclick={() => api.open_releases()}><ExternalLinkIcon /> {t("updates_open_page")}</Button>
      {/if}
    </Card.Footer>
  </Card.Root>

  {#if settings.data?.engine}
    <Card.Root>
      <Card.Header>
        <Card.Title>{t("engine_title")}</Card.Title>
        <Card.Description>{t("engine_description")}</Card.Description>
      </Card.Header>
      <Card.Content class="space-y-2">
        <div class="inline-flex flex-wrap rounded-lg border bg-muted/40 p-0.5">
          {#each ["webkit", "chromium"] as const as engine (engine)}
            <button type="button" disabled={switchEngine.isPending} onclick={() => switchEngine.mutate(engine)}
              class={cn("rounded-md px-3 py-1 text-sm transition-colors",
                settings.data.engine === engine ? "bg-background font-medium text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
              {t(`engine_${engine}`)}
            </button>
          {/each}
        </div>
        {#if switchEngine.isPending}
          <p class="flex items-center gap-2 text-xs text-muted-foreground"><LoaderIcon class="size-3.5 animate-spin" /> {t("engine_switching")}</p>
        {/if}
      </Card.Content>
    </Card.Root>
  {/if}

  <Card.Root>
    <Card.Header>
      <Card.Title>{t("settings_background_title")}</Card.Title>
      <Card.Description>{tray ? t("settings_background_tray") : t("settings_background_no_tray")}</Card.Description>
    </Card.Header>
    <Card.Content class="space-y-4">
      {#if settings.data && settings.data.desktop_shortcut !== null}
        <label class="flex cursor-pointer items-center justify-between gap-4 text-sm">
          <span>
            <span class="block font-medium">{t("settings_desktop_shortcut")}</span>
            <span class="block text-xs text-muted-foreground">{t("settings_desktop_shortcut_hint")}</span>
          </span>
          <Switch checked={settings.data.desktop_shortcut} disabled={desktopShortcut.isPending}
            onCheckedChange={(on) => desktopShortcut.mutate(on)} />
        </label>
      {/if}
      {#if settings.data && settings.data.autostart !== null}
        <label class="flex cursor-pointer items-center justify-between gap-4 text-sm">
          <span>
            <span class="block font-medium">{t("settings_autostart")}</span>
            <span class="block text-xs text-muted-foreground">{t("settings_autostart_hint")}</span>
          </span>
          <Switch checked={settings.data.autostart} disabled={autostart.isPending}
            onCheckedChange={(on) => autostart.mutate(on)} />
        </label>
      {/if}
      {#if settings.data && settings.data.block_keys !== null}
        <label class="flex cursor-pointer items-center justify-between gap-4 text-sm">
          <span>
            <span class="block font-medium">{t("shortcuts_block_keys")}</span>
            <span class="block text-xs text-muted-foreground">{t("shortcuts_block_keys_hint")}</span>
          </span>
          <Switch checked={settings.data.block_keys} disabled={blockKeys.isPending}
            onCheckedChange={(on) => blockKeys.mutate(on)} />
        </label>
      {/if}
      {#if tray}
        <label class="flex cursor-pointer items-center justify-between gap-4 text-sm">
          <span>
            <span class="block font-medium">{t("settings_close_to_tray")}</span>
            <span class="block text-xs text-muted-foreground">{t("settings_close_to_tray_hint")}</span>
          </span>
          <Switch checked={settings.data?.close_to_tray ?? false} disabled={!settings.data || closeToTray.isPending}
            onCheckedChange={(on) => closeToTray.mutate(on)} />
        </label>
      {/if}
    </Card.Content>
  </Card.Root>

  <Card.Root>
    <Card.Header><Card.Title>{t("settings_activity_title")}</Card.Title></Card.Header>
    <Card.Content>
      <ScrollArea class="h-72">
        <ul class="space-y-1 pr-3 font-mono text-xs">
          {#each activity as e (e.id)}
            <li class={cn("flex gap-3", LEVEL_CLASS[e.level])}>
              <span class="shrink-0 text-muted-foreground/60">{new Date(e.time * 1000).toLocaleTimeString(i18n.locale)}</span>
              <span class="selectable min-w-0 break-words">{tm(e.message)}</span>
            </li>
          {:else}
            <li class="text-muted-foreground">{t("settings_activity_empty")}</li>
          {/each}
        </ul>
      </ScrollArea>
    </Card.Content>
  </Card.Root>

  {#if settings.data?.can_uninstall}
    <Card.Root>
      <Card.Header>
        <Card.Title>{t("settings_uninstall_title")}</Card.Title>
        <Card.Description>{t("settings_uninstall_description")}</Card.Description>
      </Card.Header>
      <Card.Footer>
        <Button variant="outline" size="sm" class="text-destructive hover:text-destructive"
          onclick={() => { keepData = true; uninstallOpen = true; }}><TrashIcon /> {t("settings_uninstall")}</Button>
      </Card.Footer>
    </Card.Root>
  {/if}
</div>

<AlertDialog.Root bind:open={logoutOpen}>
  <AlertDialog.Content>
    <AlertDialog.Header>
      <AlertDialog.Title>{t("settings_logout_confirm_title")}</AlertDialog.Title>
      <AlertDialog.Description>{t("settings_logout_confirm_description")}</AlertDialog.Description>
    </AlertDialog.Header>
    <label class="flex cursor-pointer items-center justify-between gap-4 text-sm">
      <span>{t("settings_logout_delete_history")}</span>
      <Switch bind:checked={deleteHistory} />
    </label>
    <AlertDialog.Footer>
      <AlertDialog.Cancel>{t("common_cancel")}</AlertDialog.Cancel>
      <AlertDialog.Action class={buttonVariants({ variant: "destructive" })}
        onclick={() => { logoutOpen = false; logout.mutate(deleteHistory); }}>{t("settings_logout_go")}</AlertDialog.Action>
    </AlertDialog.Footer>
  </AlertDialog.Content>
</AlertDialog.Root>

<AlertDialog.Root bind:open={uninstallOpen}>
  <AlertDialog.Content>
    <AlertDialog.Header>
      <AlertDialog.Title>{t("settings_uninstall_confirm_title")}</AlertDialog.Title>
      <AlertDialog.Description>{t("settings_uninstall_confirm_description")}</AlertDialog.Description>
    </AlertDialog.Header>
    <label class="flex cursor-pointer items-center justify-between gap-4 text-sm">
      <span>{t("settings_uninstall_keep_data")}</span>
      <Switch bind:checked={keepData} />
    </label>
    <AlertDialog.Footer>
      <AlertDialog.Cancel>{t("common_cancel")}</AlertDialog.Cancel>
      <AlertDialog.Action class={buttonVariants({ variant: "destructive" })}
        onclick={() => { uninstallOpen = false; api.uninstall(!keepData); }}>{t("settings_uninstall_go")}</AlertDialog.Action>
    </AlertDialog.Footer>
  </AlertDialog.Content>
</AlertDialog.Root>

"""GUI host: owns the window, tray, database, Spotify connection and hotkeys."""
from __future__ import annotations

import os
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Optional

import webview

from app import autostart, credentials, installer, quit_keys, single_instance, updater
from app.custom_spotify import CustomSpotify
from app.db import Database
from app.events import log
from app.gui import native
from app.gui.api import Api, Bridge
from app.gui.models import Status, ViewMode
from app.gui.tray import notify, start_tray, stop_tray
from app.hotkeys import HotkeyManager, spotify_handlers
from app.messages import AppError, Code, message
from app.paths import APP_NAME, ASSETS_DIR, CONFIG_NAME, DB_NAME, QT_BUILD, WEB_DIR, config_file, db_file
from app.utils import CLOSE, SHOW_WINDOW

# `python run.py --dev` points the window at the Vite dev server instead of the built UI.
DEV_URL = os.environ.get("SPOTISHORTCUT_DEV_URL")

# Default window size per view mode (outer size). Both modes remember the
# size the user last gave them. The mini player starts small: song and
# controls; making it taller reveals the playlist toggles.
SIZES: dict[str, tuple[int, int]] = {"full": (960, 640), "compact": (320, 200)}
MIN_SIZE = (300, 180)

# Settings keys (app-level preferences, stored in the database).
VIEW_MODE = "view_mode"
ON_TOP = "compact_on_top"
CLOSE_TO_TRAY = "close_to_tray"
NOTIFICATIONS = "notifications"
BLOCK_KEYS = "block_keys"
DESKTOP_ASKED = "desktop_shortcut_asked"
NOTIFICATION_LEVELS = ("all", "problems", "off")
CLOSE_HINT_SHOWN = "close_hint_shown"
AUTO_UPDATE = "auto_update"
ENGINE_ASKED = "engine_asked"
UPDATE_INTERVAL = 6 * 3600  # seconds between background update checks
OPACITY = "mini_opacity"


class GuiApp:
    def __init__(self, minimized: bool = False) -> None:
        self.data_dir: Optional[Path] = credentials.find_data_dir()
        self.db: Optional[Database] = credentials.open_database(self.data_dir) if self.data_dir else None
        ready = self.db is not None and credentials.read_client_id(self.db) is not None
        self.status: Status = "connecting" if ready else "setup"
        if ready and self.db.get_setting(credentials.LOGGED_OUT):
            self.status = "logged_out"
        self.error: Optional[str] = None
        self.spotify: Optional[CustomSpotify] = None
        self.hotkeys: Optional[HotkeyManager] = None
        self.window: Optional[webview.Window] = None
        self._language: Optional[str] = None  # chosen before setup, saved once there is a database
        self._tray = None
        self._connect_lock = threading.Lock()
        self._update_lock = threading.Lock()
        self.update_ready: Optional[str] = updater.staged_version() if updater.staged() else None
        self.latest_release: Optional[updater.Release] = None
        # Started at login (--minimized): only the tray, unless setup or a login is needed.
        self._start_minimized = minimized and self.status == "connecting"
        # See-through window (blurred backdrop) where supported. Not when
        # starting minimized: pywebview shows a transparent window as its page
        # loads, even one created hidden, which would flash at login. The mini
        # player then fades the whole window instead, until the next start.
        self._backdrop = native.supports_backdrop() and not self._start_minimized

    # ── lifecycle ───────────────────────────────────────────────────────────

    def run(self) -> None:
        if sys.platform == "win32":
            # Own taskbar identity: show our icon, not python.exe's.
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)
        # Keep the login entry and the shortcuts pointing at this copy.
        autostart.refresh()
        threading.Thread(target=installer.refresh_shortcuts, name="shortcuts", daemon=True).start()
        mode = self.view_mode() if self.status != "setup" else "full"
        width, height = self._size(mode)
        self.window = webview.create_window(
            APP_NAME,
            url=DEV_URL or str(WEB_DIR / "index.html"),
            js_api=Bridge(Api(self)),
            width=width,
            height=height,
            min_size=MIN_SIZE,
            on_top=mode == "compact" and self.on_top(),
            background_color="#121212",
            # see-through background where the OS can blur what's behind
            transparent=self._backdrop,
            # our own title bar and resize handles (Windows): no system frame at all
            frameless=native.supports_custom_titlebar(),
            easy_drag=False,
            hidden=self._start_minimized,
        )
        self.window.events.closing += self._on_closing
        self.window.events.resized += self._on_resized
        quit_keys.watch(self.quit)
        log(Code.QUIT_KEYS)
        if sys.platform == "darwin":
            # AppKit: the status item must be made on the main thread; pywebview's
            # event loop (started below) then runs it.
            self._tray = start_tray(self.show_window, self.toggle_pause, self.is_paused, self.quit)
        # GTK can't read an .ico with PNG-compressed sizes, so Linux gets the PNG.
        icon = ASSETS_DIR / ("icon.ico" if sys.platform == "win32" else "icon.png")
        webview.start(self._on_started, http_server=not DEV_URL, icon=str(icon),
                      gui="qt" if QT_BUILD else None,
                      debug=bool(DEV_URL or os.environ.get("SPOTISHORTCUT_DEBUG")))

    def _on_started(self) -> None:
        native.style_frame(self.window, backdrop=self._backdrop)
        if self.view_mode() == "compact" and self.status != "setup" and not self._backdrop:
            native.set_opacity(self.window, self.opacity())
        if sys.platform != "darwin":
            self._tray = start_tray(self.show_window, self.toggle_pause, self.is_paused, self.quit)
        threading.Thread(target=self._update_loop, name="updates", daemon=True).start()
        if self._start_minimized:
            if self._tray is None:
                self.show_window()  # no tray to come back from: show the window after all
            # else it stays hidden until opened from the tray
        if self.status == "connecting":
            self.connect()

    # ── custom title bar ────────────────────────────────────────────────────

    def backdrop(self) -> bool:
        return self._backdrop

    def custom_titlebar(self) -> bool:
        return native.supports_custom_titlebar()

    def drag_window(self) -> None:
        if self.window:
            native.start_drag(self.window)

    def resize_from(self, edge: str) -> None:
        if self.window:
            native.start_resize(self.window, edge)

    def minimize_window(self) -> None:
        if self.window:
            self.window.minimize()

    def toggle_maximize(self) -> bool:
        """Maximize or restore; returns whether the window is now maximized."""
        return native.toggle_maximize(self.window) if self.window else False

    def close_window(self) -> None:
        """The title bar's close button: same as the system one (hide to the
        tray, or quit)."""
        self._on_closing()

    def _on_closing(self) -> bool:
        if self._tray is None or not self.close_to_tray():
            self.quit()
            return True
        # Keep running in the tray: hotkeys stay active. Say so the first time.
        threading.Thread(target=self.hide_window, daemon=True).start()
        if self.db and not self.db.get_setting(CLOSE_HINT_SHOWN):
            self.db.set_setting(CLOSE_HINT_SHOWN, "1")
            notify(self._tray, message(Code.STILL_RUNNING).english())
        return False

    def has_tray(self) -> bool:
        return self._tray is not None

    def show_window(self) -> None:
        if self.window:
            self.window.show()
            self.window.restore()

    def hide_window(self) -> None:
        if self.window:
            self.window.hide()

    def quit(self) -> None:
        # Disappear at once; the cleanup (tray icon removal can block for a
        # second or two on Windows) happens out of sight, with a time limit.
        # The time limit starts first: hiding a window that never appeared
        # blocks, then raises.
        threading.Timer(1.5, lambda: os._exit(0)).start()
        try:
            if self.window and self.window.events.shown.is_set():
                self.hide_window()
        except Exception:
            pass
        log(Code.BYE)

        def cleanup() -> None:
            if self.hotkeys:
                self.hotkeys.stop()
            if self.db:
                self.db.close()
            stop_tray(self._tray)  # removes the tray icon (no ghost icon left)
            os._exit(0)

        # Hard exit at the end: webview/pynput/tray threads would otherwise keep us alive.
        threading.Thread(target=cleanup, daemon=True).start()

    # ── settings ────────────────────────────────────────────────────────────

    def _setting(self, key: str) -> Optional[str]:
        return self.db.get_setting(key) if self.db else None

    def _set_setting(self, key: str, value: Optional[str]) -> None:
        if self.db:
            self.db.set_setting(key, value)

    def language(self) -> Optional[str]:
        return self._setting(credentials.LANGUAGE) if self.db else self._language

    def set_language(self, language: Optional[str]) -> None:
        self._language = language
        self._set_setting(credentials.LANGUAGE, language)

    def view_mode(self) -> ViewMode:
        return "compact" if self._setting(VIEW_MODE) == "compact" else "full"

    def on_top(self) -> bool:
        return self._setting(ON_TOP) == "1"

    # ── updates ─────────────────────────────────────────────────────────────

    def auto_update(self) -> bool:
        return self._setting(AUTO_UPDATE) != "0"

    def set_auto_update(self, enabled: bool) -> None:
        self._set_setting(AUTO_UPDATE, "1" if enabled else "0")

    def _update_loop(self) -> None:
        updater.cleanup()
        while True:
            if self.auto_update() and updater.can_install():
                try:
                    self.check_updates(download=True)
                except Exception:
                    pass  # offline, rate-limited, ...: try again later
            threading.Event().wait(UPDATE_INTERVAL)

    def check_updates(self, download: bool) -> Optional[updater.Release]:
        """Ask GitHub; with download (and a release build), also fetch and
        verify the new version so a restart installs it."""
        with self._update_lock:
            release = updater.check()
            self.latest_release = release
            if release and download and updater.can_install() and self.update_ready != release.version:
                try:
                    updater.download(release)
                except (OSError, ValueError) as e:
                    log(Code.UPDATE_FAILED, "error", error=str(e))
                    raise
                self.update_ready = release.version
                log(Code.UPDATE_READY, "success", version=release.version)
            return release

    def install_update(self) -> None:
        """Restart into the downloaded version."""
        if not self.update_ready:
            return
        single_instance.release()  # the new version starts while we are still exiting
        try:
            updater.install([])
        except OSError as e:
            single_instance.acquire()
            log(Code.UPDATE_FAILED, "error", error=str(e))
            raise
        self.quit()

    # ── Linux window engine ─────────────────────────────────────────────────

    def engine(self) -> Optional[str]:
        """"webkit" or "chromium"; None where there is no choice."""
        return updater.ENGINE if updater.can_switch_engine() else None

    def suggest_engine(self) -> bool:
        """WebKitGTK often fails with NVIDIA's driver: offer the other build, once."""
        return (self.engine() == "webkit" and self._setting(ENGINE_ASKED) is None
                and Path("/proc/driver/nvidia/version").exists())

    def dismiss_engine_suggestion(self) -> None:
        self._set_setting(ENGINE_ASKED, "1")

    def switch_engine(self, engine: str) -> None:
        """Replace this app with the other Linux build and restart."""
        if engine == self.engine() or not updater.can_switch_engine():
            return
        self.dismiss_engine_suggestion()
        with self._update_lock:
            self.update_ready = None  # the download takes the staged update's place
            try:
                version = updater.stage_engine(engine)
            except (OSError, ValueError) as e:
                log(Code.UPDATE_FAILED, "error", error=str(e))
                raise
            self.update_ready = version
            self.install_update()

    def close_to_tray(self) -> bool:
        return self._setting(CLOSE_TO_TRAY) == "1"  # default: the X button quits

    def desktop_shortcut(self) -> Optional[bool]:
        """Is there a Desktop icon? None: not offered here (source run, not Windows)."""
        return installer.desktop_shortcut() if installer.shortcuts_supported() else None

    def set_desktop_shortcut(self, enabled: bool) -> None:
        installer.set_desktop_shortcut(enabled)
        self._set_setting(DESKTOP_ASKED, "1")

    def ask_desktop_shortcut(self) -> bool:
        """First start of a Windows release without a Desktop icon: ask once."""
        return (installer.shortcuts_supported() and self._setting(DESKTOP_ASKED) is None
                and not installer.desktop_shortcut())

    def notifications(self) -> str:
        value = self._setting(NOTIFICATIONS)
        return value if value in NOTIFICATION_LEVELS else "problems"  # default: warnings and errors only

    def set_notifications(self, level: str) -> None:
        self._set_setting(NOTIFICATIONS, level)

    def block_keys(self) -> bool:
        """Windows: keep a hotkey's key away from the app in front."""
        return self._setting(BLOCK_KEYS) == "1"

    def set_block_keys(self, enabled: bool) -> None:
        self._set_setting(BLOCK_KEYS, "1" if enabled else "0")
        if self.hotkeys:
            self.hotkeys.block_keys = enabled

    def set_close_to_tray(self, enabled: bool) -> None:
        self._set_setting(CLOSE_TO_TRAY, "1" if enabled else "0")

    def _size(self, mode: str) -> tuple[int, int]:
        saved = self._setting(f"size_{mode}")
        try:
            w, h = (int(v) for v in saved.split("x"))  # type: ignore[union-attr]
            return max(w, MIN_SIZE[0]), max(h, MIN_SIZE[1])
        except (AttributeError, ValueError):
            return SIZES[mode]

    def _on_resized(self, width: int, height: int) -> None:
        if self.window and not getattr(self, "_switching", False):
            self._set_setting(f"size_{self.view_mode()}", f"{width}x{height}")

    def set_view_mode(self, mode: ViewMode) -> None:
        self._set_setting(VIEW_MODE, mode)
        if self.window:
            self._switching = True  # this resize must not overwrite the other mode's size
            try:
                self.window.on_top = mode == "compact" and self.on_top()
                self.window.resize(*self._size(mode))
            finally:
                self._switching = False
            if not self._backdrop:  # else the UI fades only its background
                native.set_opacity(self.window, self.opacity() if mode == "compact" else 1.0)

    def opacity(self) -> float:
        try:
            return float(self._setting(OPACITY) or 1)
        except ValueError:
            return 1.0

    def set_opacity(self, value: float) -> None:
        value = max(0.0 if self._backdrop else 0.2, min(1.0, value))
        self._set_setting(OPACITY, f"{value:.2f}")
        if self.window and self.view_mode() == "compact" and not self._backdrop:
            native.set_opacity(self.window, value)

    def grow_window(self, delta_height: int) -> None:
        if self.window:
            self.window.resize(self.window.width, max(MIN_SIZE[1], self.window.height + delta_height))

    def set_on_top(self, enabled: bool) -> None:
        self._set_setting(ON_TOP, "1" if enabled else "0")
        if self.window:
            self.window.on_top = enabled and self.view_mode() == "compact"

    def autostart(self) -> Optional[bool]:
        """Starts at login? None where not supported."""
        try:
            return autostart.is_enabled() if autostart.supported() else None
        except OSError:
            return None

    def set_autostart(self, enabled: bool) -> None:
        autostart.set_enabled(enabled)

    def can_uninstall(self) -> bool:
        return installer.supported() and not installer.should_install()

    def uninstall(self, remove_data: bool) -> None:
        """Remove the app (and its data, if asked), then quit."""
        if not self.can_uninstall():
            return
        try:
            if autostart.supported() and autostart.is_enabled():
                autostart.set_enabled(False)
        except OSError:
            pass
        installer.uninstall(self.data_dir, remove_data)
        self.quit()

    def config_path(self) -> Optional[Path]:
        return config_file(self.data_dir) if self.data_dir else None

    def data_location(self) -> Optional[str]:
        """"app" or "user": which of the two standard folders holds the data."""
        if self.data_dir is None:
            return None
        # "user" first: an installed copy lives in the user folder, so both match.
        return next((loc for loc in ("user", "app")
                     if credentials.location_dir(loc).resolve() == self.data_dir.resolve()), None)

    def data_locations(self) -> list[str]:
        """The places data can be moved to. Only one when the app itself
        lives in the user folder (installed): "next to the app" is the same."""
        same = credentials.location_dir("app").resolve() == credentials.location_dir("user").resolve()
        return ["user"] if same else ["user", "app"]

    def move_data(self, location: str) -> None:
        """Move the database and config.yaml to the other standard folder,
        then reconnect from there."""
        target = credentials.location_dir(location)
        if self.data_dir is None or self.db is None:
            raise AppError(Code.SETUP_REQUIRED)
        if target.resolve() == self.data_dir.resolve():
            return
        if self.spotify and self.spotify.syncing:
            raise AppError(Code.DATA_MOVE_BUSY)
        if db_file(target).exists():
            raise AppError(Code.DATA_FOLDER_IN_USE, path=str(target))
        if self.hotkeys:
            self.hotkeys.stop()
            self.hotkeys = None
        self.db.close()
        source = self.data_dir
        try:
            target.mkdir(parents=True, exist_ok=True)
            for name in (DB_NAME, f"{DB_NAME}-wal", f"{DB_NAME}-shm", CONFIG_NAME):
                if (source / name).exists():
                    shutil.move(source / name, target / name)
        finally:
            # wherever the database ended up (all moved, or none on early failure)
            self.data_dir = target if db_file(target).exists() else source
            self.db = credentials.open_database(self.data_dir)
            self.connect()  # new session on the (re)opened database, hotkeys restart
        log(Code.DATA_MOVED, "success", path=str(target))

    # ── setup / connection ──────────────────────────────────────────────────

    def complete_setup(self, data_dir: Path, client_id: str) -> None:
        if self.db is None or data_dir != self.data_dir:
            if self.db:
                self.db.close()
            self.db = credentials.open_database(data_dir)
            self.data_dir = data_dir
        credentials.save_client_id(self.db, client_id)
        if self._language:
            self.db.set_setting(credentials.LANGUAGE, self._language)
        self.connect()

    def connect(self) -> None:
        """Log in and start hotkeys, in the background (the first login waits
        for the user in the browser)."""
        if not self._connect_lock.acquire(blocking=False):
            return
        self.status, self.error = "connecting", None
        self._set_setting(credentials.LOGGED_OUT, None)

        def worker() -> None:
            try:
                self.spotify = CustomSpotify(self.db)
                self._start_hotkeys()
                self.status = "ready"
            except Exception as e:
                self.status, self.error = "error", str(e) or type(e).__name__
                log(Code.CONNECT_FAILED, "error", error=self.error)
            finally:
                self._connect_lock.release()

        threading.Thread(target=worker, name="spotify-connect", daemon=True).start()

    def logout(self, delete_history: bool) -> None:
        """Forget the Spotify login and stop everything that uses it. The
        Client ID, settings and shortcuts stay."""
        if self.db is None:
            raise AppError(Code.SETUP_REQUIRED)
        if self.spotify and self.spotify.syncing:
            raise AppError(Code.DATA_MOVE_BUSY)  # it would still be writing this account's library
        if self.hotkeys:
            self.hotkeys.stop()
            self.hotkeys = None
        if self.spotify:
            self.spotify.history.stop()
            self.spotify = None
        credentials.forget_login(self.db)
        self.db.set_setting(credentials.LOGGED_OUT, "1")
        if delete_history:
            self.db.clear_history()
        self.status, self.error = "logged_out", None
        log(Code.LOGGED_OUT, "success")

    def _start_hotkeys(self) -> None:
        if self.hotkeys:
            return
        handlers = spotify_handlers(self.spotify)
        handlers[CLOSE] = lambda _: self.quit()
        handlers[SHOW_WINDOW] = lambda _: self.show_window()
        self.hotkeys = HotkeyManager(config_file(self.data_dir), handlers)
        self.hotkeys.block_keys = self.block_keys()
        self.hotkeys.on_action = self._on_shortcut
        self.hotkeys.start()

    def _on_shortcut(self, shortcut, logged) -> None:
        """Remember the last shortcut that ran, for the Shortcuts page."""
        self.last_shortcut = (shortcut.action, shortcut.hotkey, shortcut.playlist_id, time.time())

    # ── hotkey pause (shared by tray and GUI) ───────────────────────────────

    def is_paused(self) -> bool:
        return bool(self.hotkeys and self.hotkeys.paused)

    def toggle_pause(self) -> None:
        if self.hotkeys:
            self.hotkeys.set_paused(not self.hotkeys.paused)


def run_gui(minimized: bool = False) -> None:
    GuiApp(minimized).run()

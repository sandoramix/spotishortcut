"""System tray icon. Optional: if pystray can't run on this desktop
(e.g. some Linux setups), start_tray returns None and closing the window
quits the app instead of hiding it."""
from __future__ import annotations

import threading
from typing import Callable, Optional

from app.events import log
from app.messages import Code
from app.paths import ASSETS_DIR, QT_BUILD


def _icon_image():
    from PIL import Image

    return Image.open(ASSETS_DIR / "icon.png")


class _QtTray:
    """The Qt build's tray icon. pystray needs the system's GObject bindings
    for a menu on Linux; Qt brings its own tray support. Same methods as a
    pystray icon, where we use them."""

    HAS_NOTIFICATION = True

    def __init__(self, on_show, on_toggle_pause, is_paused, on_quit):
        from app.gui.native import _on_qt_thread

        self._run = _on_qt_thread
        self._icon = self._menu = None
        done, errors = threading.Event(), []

        def create():
            try:
                from qtpy.QtGui import QIcon
                from qtpy.QtWidgets import QMenu, QSystemTrayIcon

                if not QSystemTrayIcon.isSystemTrayAvailable():
                    raise RuntimeError("this desktop has no tray")
                menu = QMenu()
                menu.addAction("Open").triggered.connect(lambda *_: on_show())
                pause = menu.addAction("Pause hotkeys")
                pause.setCheckable(True)
                pause.triggered.connect(lambda *_: on_toggle_pause())
                menu.aboutToShow.connect(lambda: pause.setChecked(is_paused()))
                menu.addSeparator()
                menu.addAction("Quit").triggered.connect(lambda *_: on_quit())
                icon = QSystemTrayIcon(QIcon(str(ASSETS_DIR / "icon.png")))
                icon.setToolTip("SpotiShortcut")
                icon.setContextMenu(menu)
                icon.activated.connect(
                    lambda reason: on_show() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
                icon.show()
                self._icon, self._menu = icon, menu
            except Exception as e:
                errors.append(e)
            finally:
                done.set()

        self._run(create)
        if not done.wait(10):
            raise RuntimeError("the tray did not start in time")
        if errors:
            raise errors[0]

    def notify(self, text: str, title: str) -> None:
        self._run(lambda: self._icon.showMessage(title, text))

    def stop(self) -> None:
        self._run(self._icon.hide)


def start_tray(on_show: Callable[[], None], on_toggle_pause: Callable[[], None],
               is_paused: Callable[[], bool], on_quit: Callable[[], None]):
    try:
        if QT_BUILD:
            return _QtTray(on_show, on_toggle_pause, is_paused, on_quit)
        import pystray
        from pystray import Menu, MenuItem

        icon = pystray.Icon(
            "SpotiShortcut",
            _icon_image(),
            "SpotiShortcut",
            menu=Menu(
                MenuItem("Open", lambda: on_show(), default=True),
                MenuItem("Pause hotkeys", lambda: on_toggle_pause(), checked=lambda _: is_paused()),
                Menu.SEPARATOR,
                MenuItem("Quit", lambda: on_quit()),
            ),
        )
        if not icon.HAS_MENU:
            # Linux's bare X11 fallback: no right-click menu, so no way to quit from it.
            raise RuntimeError("this desktop's tray has no menu")
        icon.run_detached()
        return icon
    except Exception as e:
        log(Code.TRAY_UNAVAILABLE, "warning", error=str(e))
        return None


def notify(icon: Optional[object], text: str) -> None:
    """A desktop notification from the tray icon, where supported."""
    try:
        if icon is not None and getattr(icon, "HAS_NOTIFICATION", False):
            icon.notify(text, "SpotiShortcut")
    except Exception:
        pass


def stop_tray(icon: Optional[object]) -> None:
    if icon is not None:
        try:
            icon.stop()
        except Exception:
            pass

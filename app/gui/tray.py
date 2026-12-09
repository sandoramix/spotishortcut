"""System tray icon. Optional: if pystray can't run on this desktop
(e.g. some Linux setups), start_tray returns None and closing the window
quits the app instead of hiding it."""
from __future__ import annotations

from typing import Callable, Optional

from app.events import log
from app.messages import Code
from app.paths import ASSETS_DIR


def _icon_image():
    from PIL import Image

    return Image.open(ASSETS_DIR / "icon.png")


def start_tray(on_show: Callable[[], None], on_toggle_pause: Callable[[], None],
               is_paused: Callable[[], bool], on_quit: Callable[[], None]):
    try:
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

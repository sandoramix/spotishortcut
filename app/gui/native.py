"""Small native window tweaks pywebview has no API for, plus launching Spotify."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import webview

from app.paths import QT_BUILD


def set_opacity(window: webview.Window, value: float) -> None:
    """Whole-window opacity, 0.2 (almost see-through) .. 1 (opaque).
    Best effort: silently does nothing where unsupported."""
    value = max(0.2, min(1.0, value))
    try:
        native = window.native
        if sys.platform == "win32":  # WinForms Form, must be changed on its UI thread

            def apply():
                native.Opacity = value

            _on_ui_thread(window, apply)
        elif QT_BUILD:  # Qt window (needs a compositor)
            _on_qt_thread(lambda: native.setWindowOpacity(value))
        else:  # GTK window (needs a compositor)
            from gi.repository import GLib  # type: ignore[import-not-found]

            GLib.idle_add(lambda: native.set_opacity(value) and False)
    except Exception as e:
        _warn("set_opacity", e)


def _warn(what: str, error: Exception) -> None:
    print(f"[native] {what} failed: {error!r}", file=sys.stderr)


def _on_ui_thread(window: webview.Window, fn) -> None:
    """Run fn on the WinForms UI thread (required for any Form change).
    Waits for the window to exist: pywebview's start callback can run first."""
    window.events.loaded.wait(20)  # after WebView2 is attached: changing the form earlier aborts it
    from System import Action  # type: ignore[import-not-found]

    window.native.Invoke(Action(fn))


_qt_invoker = None


def _on_qt_thread(fn) -> None:
    """Run fn on Qt's UI thread (required for any widget change)."""
    global _qt_invoker
    if _qt_invoker is None:
        from qtpy.QtCore import QObject, Signal, Slot  # type: ignore[import-not-found]
        from qtpy.QtWidgets import QApplication  # type: ignore[import-not-found]

        class Invoker(QObject):
            call = Signal(object)

            @Slot(object)
            def run(self, function) -> None:
                function()

        _qt_invoker = Invoker()
        _qt_invoker.moveToThread(QApplication.instance().thread())
        _qt_invoker.call.connect(_qt_invoker.run)  # queued: emitted from other threads
    _qt_invoker.call.emit(fn)


def supports_custom_titlebar() -> bool:
    """Windows only for now: there the caption can go while the window keeps
    its resizable border and Snap. (GTK windows without decorations can't be
    resized on many desktops, so Linux keeps the system title bar.)"""
    return sys.platform == "win32"


def supports_backdrop() -> bool:
    """Windows 11 22H2+: DWM can draw a blurred (Acrylic) backdrop behind a
    transparent page, so the UI can make just its background see-through."""
    return sys.platform == "win32" and sys.getwindowsversion().build >= 22621


def toggle_maximize(window: webview.Window) -> bool:
    """Maximize (to the work area: a frameless window would otherwise cover
    the taskbar) or restore. Returns whether it is now maximized."""
    result = [False]

    def apply():
        from System.Drawing import Rectangle  # type: ignore[import-not-found]
        from System.Windows.Forms import FormWindowState, Screen  # type: ignore[import-not-found]

        form = window.native
        if form.WindowState == FormWindowState.Maximized:
            form.WindowState = FormWindowState.Normal
        else:
            screen = Screen.FromControl(form)
            work, bounds = screen.WorkingArea, screen.Bounds
            # relative to the monitor, as Windows expects for maximized windows
            form.MaximizedBounds = Rectangle(work.X - bounds.X, work.Y - bounds.Y, work.Width, work.Height)
            form.WindowState = FormWindowState.Maximized
            result[0] = True

    try:
        _on_ui_thread(window, apply)
    except Exception as e:
        _warn("toggle_maximize", e)
    return result[0]


def style_frame(window: webview.Window, backdrop: bool) -> None:
    """Frameless window (custom title bar): dark rounded corners and border,
    plus the blurred backdrop for the see-through mini player.
    Only one-off DWM attributes: no Python code runs in the window's message
    handling (that can deadlock with other Python threads)."""
    if not supports_custom_titlebar():
        return
    import ctypes

    def apply():
        form = window.native
        hwnd = ctypes.c_void_p(form.Handle.ToInt64())
        dwm = ctypes.windll.dwmapi

        def attr(key: int, value: int) -> None:
            v = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, key, ctypes.byref(v), 4)

        attr(20, 1)  # DWMWA_USE_IMMERSIVE_DARK_MODE
        attr(33, 2)  # DWMWA_WINDOW_CORNER_PREFERENCE: round (Windows 11)
        attr(34, 0x00231A17)  # DWMWA_BORDER_COLOR, 0x00BBGGRR: the app background

        class MARGINS(ctypes.Structure):
            _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]

        if backdrop:
            # Acrylic behind the whole window; the page (created with
            # transparent=True) decides how much of it shows through.
            from System.Drawing import Color  # type: ignore[import-not-found]

            form.BackColor = Color.Black  # DWM treats black as "show the backdrop"
            dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(-1, -1, -1, -1)))
            attr(38, 3)  # DWMWA_SYSTEMBACKDROP_TYPE: DWMSBT_TRANSIENTWINDOW (acrylic)
        else:
            dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(0, 0, 1, 0)))  # drop shadow

    try:
        _on_ui_thread(window, apply)
    except Exception as e:
        _warn("style_frame", e)


# Window edges the UI's resize handles stand for -> Win32 hit-test codes.
RESIZE_EDGES = {"left": 10, "right": 11, "top": 12, "top_left": 13, "top_right": 14,
                "bottom": 15, "bottom_left": 16, "bottom_right": 17}


def start_resize(window: webview.Window, edge: str) -> None:
    """Hand a mouse-down on a resize handle to Windows: native sizing loop."""
    _nc_mouse_down(window, RESIZE_EDGES[edge], "start_resize")

def start_drag(window: webview.Window) -> None:
    """Hand a mouse-down in the custom title bar to Windows: native moving."""
    _nc_mouse_down(window, 2, "start_drag")  # HTCAPTION


def _nc_mouse_down(window: webview.Window, hit: int, what: str) -> None:
    if not supports_custom_titlebar():
        return
    import ctypes

    def apply():
        hwnd = ctypes.c_void_p(window.native.Handle.ToInt64())
        ctypes.windll.user32.ReleaseCapture()
        ctypes.windll.user32.PostMessageW(hwnd, 0x00A1, hit, 0)  # WM_NCLBUTTONDOWN

    try:
        _on_ui_thread(window, apply)
    except Exception as e:
        _warn(what, e)

def is_maximized(window: webview.Window) -> bool:
    try:
        from System.Windows.Forms import FormWindowState  # type: ignore[import-not-found]

        return window.native.WindowState == FormWindowState.Maximized
    except Exception:
        return False


def launch_spotify() -> bool:
    """Start the Spotify desktop app. False if it can't be found."""
    try:
        if sys.platform == "win32":
            exe = Path(os.environ.get("APPDATA", "")) / "Spotify" / "Spotify.exe"
            if exe.is_file():  # classic installer
                subprocess.Popen([str(exe)], close_fds=True)
            else:  # Microsoft Store version (registers the spotify: protocol)
                os.startfile("spotify:")  # type: ignore[attr-defined]
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-a", "Spotify"])
            return True
        exe = shutil.which("spotify")
        if exe:
            subprocess.Popen([exe], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        subprocess.Popen(["xdg-open", "spotify:"], start_new_session=True)
        return True
    except OSError:
        return False

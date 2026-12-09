"""`SpotiShortcut --engine-check`: can this build's window engine start on this
system? Exit code 0 if so; used before switching builds (app/updater.py)."""
from __future__ import annotations

from app.paths import QT_BUILD


def check() -> None:
    if QT_BUILD:
        # Missing libraries fail the import, a missing display plugin aborts here.
        import webview.platforms.qt  # noqa: F401
        from qtpy.QtWidgets import QApplication

        QApplication.instance() or QApplication([])
    else:
        import webview.platforms.gtk  # noqa: F401

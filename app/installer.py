"""Run the released app from one fixed place (Windows and Linux).

A downloaded SpotiShortcut(.exe), started from anywhere else (Downloads, the
Desktop, ...), moves itself into the data folder (%APPDATA%\\SpotiShortcut,
~/.config/spotishortcut) and adds a Start Menu / app menu entry for that
copy. Updates then only touch files in that folder (SpotiShortcut.new /
.old), so nothing appears or moves around on the Desktop.

Steps: copy the binary there; move the data of a portable setup (database
and config.yaml next to the downloaded binary) along; add the menu entry (a
Desktop icon only if the user says so: asked once, then in Settings); start
the installed copy with --installed-from; that copy deletes the original
once it has exited (only if it is byte-for-byte the installed file).

A file named "portable" next to the binary keeps it where it is.

macOS: SpotiShortcut.app goes to ~/Applications instead (Launchpad and
Spotlight list it; no shortcuts are made), unless it already runs from an
Applications folder. The copy drops the download's quarantine flag, so
macOS doesn't run it from a random read-only location ("translocation"),
where it could not update itself. Data still goes to the data folder.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from app.paths import APP_NAME, ASSETS_DIR, BUNDLE, CONFIG_NAME, DB_NAME, FROZEN, MACOS, user_dir
from app.version import __version__

WINDOWS = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")
EXE_NAME = f"{APP_NAME}.exe" if WINDOWS else APP_NAME
PORTABLE_MARKER = "portable"
INSTALLED_FROM = "--installed-from"
DATA_FILES = (DB_NAME, DB_NAME + "-wal", DB_NAME + "-shm", CONFIG_NAME)
LEFTOVERS = (".old", ".new", ".new.version", ".part")  # updater files next to a binary
DESKTOP_ENTRY = f"{APP_NAME.lower()}.desktop"


def install_dir() -> Path:
    return Path.home() / "Applications" if MACOS else user_dir()


def installed_exe() -> Path:
    """What gets installed: the binary, or on macOS the .app bundle."""
    return install_dir() / (f"{APP_NAME}.app" if MACOS else EXE_NAME)


def current_exe() -> Path:
    """The running binary, or on macOS its .app bundle."""
    return BUNDLE if (MACOS and BUNDLE is not None) else Path(sys.executable).resolve()


def binary(app: Path) -> Path:
    """The file that runs: inside a bundle on macOS."""
    return app / "Contents" / "MacOS" / APP_NAME if app.suffix == ".app" else app


def supported() -> bool:
    """A release build on a system we install on."""
    mac_bundle = MACOS and BUNDLE is not None
    return FROZEN and (WINDOWS or LINUX or mac_bundle) and __version__ != "dev"


def shortcuts_supported() -> bool:
    """Menu / Desktop shortcuts are ours to make (macOS: the Applications folder is the menu)."""
    return supported() and not MACOS


def should_install() -> bool:
    """A release build started outside the install folder."""
    if not supported():
        return False
    exe = current_exe()
    if (exe.parent / PORTABLE_MARKER).exists():
        return False
    if MACOS and exe.parent.resolve() in (Path("/Applications"), install_dir().resolve()):
        return False  # already where Mac apps live
    return exe.parent.resolve() != install_dir().resolve()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _same(a: Path, b: Path) -> bool:
    try:
        return binary(a).is_file() and binary(b).is_file() and _sha256(binary(a)) == _sha256(binary(b))
    except OSError:
        return False


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def _copy_exe(source: Path, target: Path) -> None:
    if _same(source, target):
        return
    part = target.with_name(target.name + ".part")
    _remove(part)
    if MACOS:
        # ditto keeps the bundle's links and signature; --noqtn drops the quarantine flag
        subprocess.run(["ditto", "--noqtn", str(source), str(part)], check=True, capture_output=True)
    else:
        shutil.copy2(source, part)
        if not WINDOWS:
            part.chmod(0o755)
    if target.exists():
        # A running installed copy can't be overwritten on Windows, but can be renamed.
        old = target.with_name(target.name + ".old")
        _remove(old)
        os.replace(target, old)
    os.replace(part, target)


def _move_data(source_dir: Path, target_dir: Path) -> None:
    """A portable setup's data goes along. If the install folder already has
    a database, it is kept as spotishortcut.db.replaced-<time> (never deleted)."""
    if not (source_dir / DB_NAME).is_file():
        return
    stamp = int(time.time())
    for name in DATA_FILES:
        src, dst = source_dir / name, target_dir / name
        if not src.is_file():
            continue
        if dst.exists():
            os.replace(dst, dst.with_name(f"{name}.replaced-{stamp}"))
        shutil.move(str(src), str(dst))


# ── shortcuts ───────────────────────────────────────────────────────────────

def _run(cmd: list[str]) -> Optional[str]:
    try:
        done = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=30,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _windows_folder(csidl: int) -> Optional[Path]:
    """Desktop (0x10) / Start Menu Programs (0x02), also when redirected (OneDrive)."""
    import ctypes
    buffer = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buffer) != 0:
        return None
    return Path(buffer.value)


def _linux_desktop_dir() -> Optional[Path]:
    """The user's Desktop folder (localized names included), if there is one."""
    found = _run(["xdg-user-dir", "DESKTOP"])
    path = Path(found) if found else Path.home() / "Desktop"
    return path if path.is_dir() and path != Path.home() else None


def shortcut_path(where: str) -> Optional[Path]:
    """where: "desktop" or "menu" (Start Menu / applications menu)."""
    if WINDOWS:
        folder = _windows_folder({"desktop": 0x10, "menu": 0x02}[where])
        return folder / f"{APP_NAME}.lnk" if folder else None
    if where == "desktop":
        folder = _linux_desktop_dir()
        return folder / DESKTOP_ENTRY if folder else None
    data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data) / "applications" / DESKTOP_ENTRY


def _linux_icon(target: Path) -> Path:
    """The app icon as a file next to the binary (the bundled one is temporary)."""
    icon = target.parent / "icon.png"
    try:
        shutil.copyfile(ASSETS_DIR / "icon.png", icon)
    except OSError:
        pass
    return icon


def create_shortcut(target: Path, where: str) -> None:
    """A shortcut to `target` on the Desktop or in the menu (replaced if present)."""
    path = shortcut_path(where)
    if path is None:
        return
    if WINDOWS:
        _run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
              f"$s = New-Object -ComObject WScript.Shell; $l = $s.CreateShortcut({_quote(str(path))}); "
              f"$l.TargetPath = {_quote(str(target))}; $l.WorkingDirectory = {_quote(str(target.parent))}; "
              f"$l.IconLocation = {_quote(str(target) + ',0')}; $l.Description = {_quote(APP_NAME)}; $l.Save()"])
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "Comment=Global hotkeys for Spotify\n"
        f'Exec="{target}"\n'
        f"Icon={_linux_icon(target)}\n"
        "Terminal=false\n"
        "Categories=AudioVideo;Audio;Utility;\n"
    )
    path.chmod(0o755)
    if where == "desktop":  # GNOME: launchable without the "untrusted" prompt
        _run(["gio", "set", str(path), "metadata::trusted", "true"])


def desktop_shortcut() -> bool:
    path = shortcut_path("desktop")
    return bool(path and path.is_file())


def set_desktop_shortcut(enabled: bool) -> None:
    path = shortcut_path("desktop")
    if path is None:
        return
    if enabled:
        create_shortcut(current_exe(), "desktop")
    else:
        path.unlink(missing_ok=True)


def refresh_shortcuts() -> None:
    """Point existing shortcuts at this copy (it may have moved)."""
    if not shortcuts_supported():
        return
    for where in ("menu", "desktop"):
        path = shortcut_path(where)
        if path and path.is_file():
            create_shortcut(current_exe(), where)


# ── install ─────────────────────────────────────────────────────────────────

def install_and_launch(args: list[str]) -> bool:
    """Install this binary and start the installed copy. False if that failed
    (then this copy just keeps running where it is)."""
    source, target = current_exe(), installed_exe()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _copy_exe(source, target)
        _move_data(source.parent, user_dir())
        if shortcuts_supported():
            create_shortcut(target, "menu")  # the Desktop icon is asked about in the app
        env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
        if WINDOWS:
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            subprocess.Popen([str(target), *args, INSTALLED_FROM, str(source)], env=env, close_fds=True,
                             creationflags=flags)
        else:
            subprocess.Popen([str(binary(target)), *args, INSTALLED_FROM, str(source)], env=env, close_fds=True,
                             start_new_session=True)
    except (OSError, subprocess.CalledProcessError):
        return False
    return True


def take_installed_from(argv: list[str]) -> tuple[list[str], Optional[Path]]:
    """Split our --installed-from <path> off the command line."""
    if INSTALLED_FROM in argv:
        i = argv.index(INSTALLED_FROM)
        if i + 1 < len(argv):
            return argv[:i] + argv[i + 2:], Path(argv[i + 1])
        return argv[:i], None
    return argv, None


def remove_original(original: Path) -> None:
    """In the background: delete the downloaded binary we were installed from
    (and updater leftovers next to it) once its process has exited."""
    def work() -> None:
        me = current_exe()
        for _ in range(30):  # the launcher is still exiting: retry for ~15 s
            try:
                if original.exists() and original.resolve() != me and _same(original, me):
                    _remove(original)  # macOS: fails quietly if it ran translocated (read-only)
                break
            except PermissionError:
                time.sleep(0.5)
            except OSError:
                break
        for suffix in LEFTOVERS:
            try:
                _remove(original.with_name(original.name + suffix))
            except OSError:
                pass

    threading.Thread(target=work, name="installer-cleanup", daemon=True).start()


# ── uninstall ───────────────────────────────────────────────────────────────

def uninstall(data_dir: Optional[Path], remove_data: bool) -> None:
    """Remove menu/Desktop shortcuts now; once this process has exited, a
    detached helper deletes the installed app (and, if asked, the data:
    database, config.yaml, then the folder if nothing else is left). The
    caller quits right after. Only for an installed release build."""
    for where in ("menu", "desktop"):
        path = shortcut_path(where) if shortcuts_supported() else None
        if path:
            path.unlink(missing_ok=True)
    app = current_exe()
    doomed = [app, *(app.with_name(app.name + s) for s in LEFTOVERS)]
    if LINUX:
        doomed.append(app.parent / "icon.png")
    folders = [app.parent] if app.parent.resolve() == user_dir().resolve() else []
    if remove_data and data_dir is not None:
        doomed += [data_dir / name for name in DATA_FILES]
        folders.append(data_dir)
    _after_exit(os.getpid(), doomed, folders)


def _after_exit(pid: int, files: list[Path], empty_folders: list[Path]) -> None:
    if WINDOWS:
        q = lambda p: "'" + str(p).replace("'", "''") + "'"
        # The onefile launcher (our parent) holds the .exe a moment longer: retry.
        paths = ", ".join(q(f) for f in files)
        script = (f"try {{ Wait-Process -Id {pid} -Timeout 60 -ErrorAction Stop }} catch {{}}; "
                  f"$paths = @({paths}); "
                  "for ($i = 0; $i -lt 40; $i++) { "
                  "$left = @($paths | Where-Object { Test-Path -LiteralPath $_ }); if (-not $left) { break }; "
                  "$left | ForEach-Object { Remove-Item -LiteralPath $_ -Recurse -Force -ErrorAction SilentlyContinue }; "
                  "Start-Sleep -Milliseconds 500 }; "
                  + "".join(f"if (-not (Get-ChildItem -LiteralPath {q(d)} -Force -ErrorAction SilentlyContinue)) "
                            f"{{ Remove-Item -LiteralPath {q(d)} -Force -ErrorAction SilentlyContinue }}; " for d in empty_folders))
        # Not DETACHED_PROCESS: PowerShell without a console exits without running.
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", script],
                         close_fds=True, creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        return
    q = lambda p: "'" + str(p).replace("'", "'\\''") + "'"
    script = (f"i=0; while kill -0 {pid} 2>/dev/null && [ $i -lt 120 ]; do sleep 0.5; i=$((i+1)); done; "
              + "".join(f"rm -rf {q(f)}; " for f in files)
              + "".join(f"rmdir {q(d)} 2>/dev/null; " for d in empty_folders))
    subprocess.Popen(["/bin/sh", "-c", script], close_fds=True, start_new_session=True)
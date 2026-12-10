"""Self-update of the released executable from GitHub Releases.

1. check(): ask GitHub for the latest release; newer than us?
2. download(): fetch this platform's file next to the running one as
   "<exe>.part", verify it against the release's SHA256SUMS.txt, then rename
   it to "<exe>.new" (so a ".new" file is always complete and verified).
3. install(): swap it in and start it. On Windows a running exe can't be
   overwritten but can be renamed: the old one becomes "<exe>.old" and is
   deleted by the next start (cleanup()).
On macOS the file is a zip of SpotiShortcut.app: it is unpacked (with ditto,
which keeps the bundle's links and signature) to "SpotiShortcut.app.new",
and install() swaps whole bundles the same way.
A staged update left from an earlier session is installed at the next start
(apply_staged()). Running from source never updates itself.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.paths import APPIMAGE, BUNDLE, EXECUTABLE, FROZEN, MACOS, QT_BUILD
from app.version import __version__

REPO = "sandoramix/spotishortcut"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
SUMS_NAME = "SHA256SUMS.txt"
_HEADERS = {"User-Agent": "SpotiShortcut-updater", "Accept": "application/vnd.github+json"}
# Linux releases come in two builds: "webkit" (the system's WebKitGTK, small)
# and "chromium" (brings its own engine through Qt, big).
ENGINE = "chromium" if QT_BUILD else "webkit"
ENGINE_CHECK_ARG = "--engine-check"


@dataclass
class Release:
    version: str  # "2.2.0"
    page_url: str
    asset_url: Optional[str]  # this platform's executable (None: not in this release)
    sums_url: Optional[str]


def parse_version(text: str) -> Optional[tuple[int, ...]]:
    """'v2.1.0' / '2.1.0' -> (2, 1, 0); None for 'dev' or pre-releases."""
    try:
        return tuple(int(part) for part in text.strip().lstrip("vV").split("."))
    except ValueError:
        return None


def is_newer(candidate: str, current: Optional[str] = None) -> bool:
    new, old = parse_version(candidate), parse_version(current or __version__)
    return new is not None and old is not None and new > old


def asset_name(engine: Optional[str] = None) -> str:
    """This platform's release file; Linux: of `engine` (default: our own)."""
    if sys.platform == "win32":
        return "SpotiShortcut.exe"
    if MACOS:
        return "SpotiShortcut.app.zip"
    if APPIMAGE:
        return "SpotiShortcut-x86_64.AppImage"
    return "SpotiShortcut-qt" if (engine or ENGINE) == "chromium" else "SpotiShortcut"


def executable() -> Path:
    return EXECUTABLE


def target() -> Path:
    """What an update replaces: the binary, or on macOS the whole .app."""
    return BUNDLE if BUNDLE is not None else executable()


def _sibling(suffix: str) -> Path:
    return target().with_name(target().name + suffix)


def _staged() -> Path:
    return _sibling(".new")


def _staged_version_file() -> Path:
    return _sibling(".new.version")


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def staged_version() -> Optional[str]:
    try:
        return _staged_version_file().read_text().strip() if _staged().exists() else None
    except OSError:
        return None


def can_install() -> bool:
    """A released build in a folder it may write to."""
    return FROZEN and parse_version(__version__) is not None and os.access(target().parent, os.W_OK)


def _get(url: str, timeout: float = 15) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=_HEADERS), timeout=timeout) as response:
        return response.read()


def latest(engine: Optional[str] = None) -> Release:
    """The latest release, newer or not (network errors raise OSError)."""
    data = json.loads(_get(LATEST_URL))
    assets = {a.get("name"): a.get("browser_download_url") for a in data.get("assets") or []}
    return Release(version=str(data.get("tag_name", "")).lstrip("vV"), page_url=data.get("html_url") or RELEASES_PAGE,
                   asset_url=assets.get(asset_name(engine)), sums_url=assets.get(SUMS_NAME))


def check() -> Optional[Release]:
    """The latest release if it is newer than this version (network errors raise OSError)."""
    release = latest()
    return release if is_newer(release.version) else None

def expected_hash(sums: str, name: str) -> Optional[str]:
    """The sha256 for `name` in a `sha256sum` style listing."""
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            return parts[0].lower()
    return None


def _unpack_bundle(archive: Path, staged: Path) -> None:
    """macOS: the .app out of the downloaded zip, to `staged`."""
    work = Path(tempfile.mkdtemp(prefix=".unpack-", dir=staged.parent))
    try:
        subprocess.run(["ditto", "-x", "-k", str(archive), str(work)], check=True, capture_output=True)
        apps = [p for p in work.iterdir() if p.suffix == ".app"]
        if len(apps) != 1:
            raise ValueError("the download holds no app bundle")
        _remove(staged)
        os.replace(apps[0], staged)
    except subprocess.CalledProcessError as e:
        raise OSError(f"could not unpack the update: {e.stderr.decode(errors='replace').strip()}") from e
    finally:
        shutil.rmtree(work, ignore_errors=True)


def download(release: Release, engine: Optional[str] = None) -> Path:
    """Fetch and verify the new version; returns what was staged.
    Raises OSError / ValueError on any failure (nothing is staged then)."""
    if not (release.asset_url and release.sums_url):
        raise ValueError("release has no file for this platform")
    expected = expected_hash(_get(release.sums_url).decode(), asset_name(engine))
    if not expected:
        raise ValueError("no checksum for this platform's file")
    part = _sibling(".part")
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(urllib.request.Request(release.asset_url, headers=_HEADERS), timeout=60) as r, \
                open(part, "wb") as out:
            while chunk := r.read(1 << 16):
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != expected:
            raise ValueError("checksum mismatch: download discarded")
        if MACOS:
            _unpack_bundle(part, _staged())
        else:
            if sys.platform != "win32":
                part.chmod(0o755)
            os.replace(part, _staged())
        _staged_version_file().write_text(release.version)
    finally:
        part.unlink(missing_ok=True)
    return _staged()


def can_switch_engine() -> bool:
    return sys.platform.startswith("linux") and not APPIMAGE and can_install()


def stage_engine(engine: str) -> str:
    """Download the latest release's other build and make sure it starts here;
    install() then swaps it in. Returns its version. Raises OSError / ValueError."""
    release = latest(engine)
    if not release.asset_url:
        raise ValueError("the latest release doesn't have that build")
    if is_newer(__version__, release.version):
        raise ValueError("the latest release is older than this version")
    new = download(release, engine)
    try:
        # A build missing a system library must not replace a working one.
        subprocess.run([str(new), ENGINE_CHECK_ARG], check=True, capture_output=True, timeout=120,
                       env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
    except subprocess.SubprocessError as e:
        _remove(new)
        _staged_version_file().unlink(missing_ok=True)
        lines = (getattr(e, "stderr", None) or b"").decode(errors="replace").strip().splitlines()
        raise ValueError(f"that build doesn't start on this system: {lines[-1] if lines else e}") from e
    return release.version


def staged() -> bool:
    """A verified download newer than this version waits to be installed."""
    version = staged_version()
    return can_install() and version is not None and is_newer(version)


def install(args: list[str]) -> None:
    """Swap the staged version in and start it. The caller then quits."""
    current, new = target(), _staged()
    if sys.platform == "win32" or MACOS:
        # Windows: a running exe can't be overwritten, but can be renamed.
        # macOS: a bundle is a folder; it is swapped whole.
        old = _sibling(".old")
        _remove(old)
        os.replace(current, old)
        try:
            os.replace(new, current)
        except OSError:
            os.replace(old, current)  # put the old one back
            raise
    else:
        os.replace(new, current)  # the running process keeps its open copy
    _staged_version_file().unlink(missing_ok=True)
    # A fresh, independent instance: PyInstaller must not reuse our unpacked files.
    env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    flags = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP) if sys.platform == "win32" else 0
    subprocess.Popen([str(executable()), *args], env=env, close_fds=True, creationflags=flags,
                     start_new_session=sys.platform != "win32")


def apply_staged(args: list[str]) -> bool:
    """At startup: install an update downloaded in an earlier session.
    True if a new instance was started (then exit right away)."""
    if not staged():
        return False
    try:
        install(args)
        return True
    except OSError:
        return False


def cleanup() -> None:
    """Remove leftovers of an earlier update (best effort)."""
    if not FROZEN:
        return
    leftovers = [".old", ".part"]
    if not staged():  # a stale or not-newer download
        leftovers += [".new", ".new.version"]
    for suffix in leftovers:
        try:
            _remove(_sibling(suffix))
        except OSError:
            pass  # the old process may still be exiting: next time
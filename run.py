"""Run SpotiShortcut from source with one command:

    python run.py             (Windows; python3 on Linux)
    python run.py --cli       terminal-only mode
    python run.py --dev       UI development: Vite dev server with hot reload (needs Node.js)
    python run.py --codegen   regenerate the frontend's TypeScript from the Python types
    python run.py --build     single-file executable in build/dist (PyInstaller; rebuilds the UI if npm is present)
                              add --qt (Linux) for the Chromium variant, SpotiShortcut-qt;
                              add --onedir with it for a folder (packaging/linux)

The first run creates .venv and installs requirements.txt into it. Later runs
start right away, reinstalling only when requirements.txt changed.
Uses only the standard library, so it works before anything is installed.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
FRONTEND = ROOT / "app" / "gui" / "frontend"
REQUIREMENTS = ROOT / "requirements.txt"
STAMP = VENV / ".requirements.sha256"
DEV_URL = "http://localhost:5173"


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def ensure_venv() -> None:
    if not venv_python().exists():
        print("First run: creating .venv ...")
        # Linux: pywebview uses the system's GTK bindings (python3-gi), which
        # pip can't install, so let the venv see system packages there.
        venv.create(VENV, with_pip=True, system_site_packages=sys.platform.startswith("linux"))

    digest = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    if not STAMP.exists() or STAMP.read_text() != digest:
        print("Installing dependencies ...")
        subprocess.check_call([str(venv_python()), "-m", "pip", "install", "--disable-pip-version-check",
                               "-q", "-r", str(REQUIREMENTS)])
        STAMP.write_text(digest)


def codegen() -> int:
    return subprocess.call([str(venv_python()), "-m", "app.gui.codegen"], cwd=ROOT)


PYINSTALLER = "pyinstaller==6.16.0"


def _windows_version_file(out: Path) -> Path:
    """Version info shown in the exe's Properties (and checked by code signing):
    product name and the version from app/version.py ("dev": 0.0.0)."""
    text = (ROOT / "app" / "version.py").read_text()
    version = text.split("=", 1)[1].strip().strip("\"'") if "=" in text else "dev"
    parts = [int(p) for p in version.split(".")[:3] if p.isdigit()] if version != "dev" else []
    nums = tuple((parts + [0, 0, 0, 0])[:4])
    shown = version if parts else "0.0.0"
    path = out / "version_info.txt"
    out.mkdir(parents=True, exist_ok=True)
    path.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Sandoramix'),
      StringStruct('FileDescription', 'SpotiShortcut'),
      StringStruct('FileVersion', '{shown}'),
      StringStruct('InternalName', 'SpotiShortcut'),
      StringStruct('LegalCopyright', 'MIT License'),
      StringStruct('OriginalFilename', 'SpotiShortcut.exe'),
      StringStruct('ProductName', 'SpotiShortcut'),
      StringStruct('ProductVersion', '{shown}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""", encoding="utf-8")
    return path


# Linux libraries never to bundle: the system's graphics driver loads them too,
# and a copy from an older build machine, loaded first, makes the driver fail
# (e.g. "GLIBCXX_3.4.26 not found", then no window). Every desktop has them.
HOST_LIBS = ("libstdc++.so", "libgcc_s.so", "libgbm.so", "libdrm", "libexpat.so", "libz.so",
             "libX11.so", "libX11-xcb.so")


def _pyinstaller_without_host_libs(args: list[str], out: Path) -> int:
    """PyInstaller with HOST_LIBS left out. Only a spec file can drop single
    libraries, so: write the spec, add the filter, build it."""
    run_options = {"--noconfirm", "--clean"}
    paths = {"--distpath", "--workpath"}
    spec_args, build_args, rest = [], [], iter(args)
    for arg in rest:
        if arg in run_options:
            build_args.append(arg)
        elif arg in paths:
            build_args += [arg, next(rest)]
        else:
            spec_args.append(arg)
    subprocess.check_call([str(venv_python()), "-m", "PyInstaller.utils.cliutils.makespec", *spec_args], cwd=ROOT)
    spec = out / "SpotiShortcut.spec"
    text = spec.read_text()
    marker = "pyz = PYZ("
    if marker not in text:
        sys.exit("Unexpected PyInstaller spec: cannot leave out the system libraries.")
    keep = f"a.binaries = [b for b in a.binaries if not b[0].rsplit('/', 1)[-1].startswith({HOST_LIBS!r})]\n"
    spec.write_text(text.replace(marker, keep + marker, 1))
    return subprocess.call([str(venv_python()), "-m", "PyInstaller", str(spec), *build_args], cwd=ROOT)


def build(qt: bool = False, onedir: bool = False) -> int:
    """One executable with everything inside (UI, icons, example config):
    data files (config.yaml, database) are created next to it or in the
    user folder at first run. `qt` (Linux): SpotiShortcut-qt, which brings
    its own Chromium engine instead of using the system's WebKitGTK.
    `onedir` (with `qt`): a folder instead of one file, for the AppImage."""
    if qt and not sys.platform.startswith("linux"):
        sys.exit("--qt builds are for Linux only.")
    npm = shutil.which("npm")
    if npm:
        if not (FRONTEND / "node_modules").exists():
            subprocess.check_call([npm, "ci"], cwd=FRONTEND)
        subprocess.check_call([npm, "run", "build"], cwd=FRONTEND)  # runs codegen first (prebuild)
    elif not (FRONTEND / "dist" / "index.html").exists():
        sys.exit("--build needs the built UI (app/gui/frontend/dist) or Node.js (npm) to build it.")
    subprocess.check_call([str(venv_python()), "-m", "pip", "install", "--disable-pip-version-check", "-q", PYINSTALLER])

    out = ROOT / "build"
    mac = sys.platform == "darwin"
    assets = ROOT / "app" / "gui" / "assets"
    if os.name == "nt":
        platform = ["webview.platforms.winforms", "webview.platforms.edgechromium"]
    elif mac:
        platform = ["webview.platforms.cocoa"]
    elif qt:
        platform = ["webview.platforms.qt"]
    else:
        platform = ["webview.platforms.gtk"]
    # macOS: a SpotiShortcut.app bundle (a one-file .app is deprecated), its
    # icon converted from the PNG (needs Pillow, already a dependency).
    packaging = ["--onedir", "--osx-bundle-identifier", "io.github.sandoramix.spotishortcut",
                 "--icon", str(assets / "icon.png")] if mac else ["--onedir" if onedir else "--onefile", "--icon", str(assets / "icon.ico")]
    if os.name == "nt":
        packaging += ["--version-file", str(_windows_version_file(out))]
    cmd = [
        str(venv_python()), "-m", "PyInstaller", str(ROOT / "main.py"),
        "--name", "SpotiShortcut", "--windowed", "--noconfirm", "--clean", *packaging,
        "--distpath", str(out / "dist"), "--workpath", str(out / "work"), "--specpath", str(out),
        # resources, at the paths app/paths.py expects inside the bundle
        "--add-data", f"{FRONTEND / 'dist'}:app/gui/frontend/dist",
        "--add-data", f"{ROOT / 'app' / 'gui' / 'assets'}:app/gui/assets",
        "--add-data", f"{ROOT / 'config.example.yaml'}:.",
        # backends chosen at runtime, invisible to PyInstaller's import scan
        *([] if qt else ["--collect-submodules", "pystray"]), "--collect-submodules", "pynput",
        *[arg for module in platform for arg in ("--hidden-import", module)],
    ]
    if qt:
        subprocess.check_call([str(venv_python()), "-m", "pip", "install", "--disable-pip-version-check", "-q",
                               "-r", str(ROOT / "requirements-qt.txt")])
        marker = out / "engine-qt"  # tells the app which build it is (app/paths.py)
        out.mkdir(parents=True, exist_ok=True)
        marker.write_text("qt\n")
        cmd += ["--add-data", f"{marker}:."]
        # the Qt build has its own tray: nothing may come from the system's GTK
        cmd += ["--exclude-module", "pystray", "--exclude-module", "gi", "--exclude-module", "PyQt5"]
    elif sys.platform.startswith("linux"):
        # keep Qt out, also when an earlier --qt build left it in the venv
        cmd += ["--exclude-module", "PyQt6", "--exclude-module", "PyQt5", "--exclude-module", "qtpy"]
    if sys.platform.startswith("linux"):
        # unused, but the venv sees system packages, where these may be broken
        cmd += ["--exclude-module", "matplotlib", "--exclude-module", "numpy"]
    if sys.platform.startswith("linux"):
        code = _pyinstaller_without_host_libs(cmd[3:], out)  # cmd[:3]: python -m PyInstaller
    else:
        code = subprocess.call(cmd, cwd=ROOT)
    if code == 0 and qt and not onedir:
        os.replace(out / "dist" / "SpotiShortcut", out / "dist" / "SpotiShortcut-qt")
    if code == 0 and mac:
        # The release file: the bundle zipped with ditto (keeps its links and
        # signature); the loose onedir folder next to it is not needed.
        shutil.rmtree(out / "dist" / "SpotiShortcut", ignore_errors=True)
        subprocess.check_call(["ditto", "-c", "-k", "--keepParent", str(out / "dist" / "SpotiShortcut.app"),
                               str(out / "dist" / "SpotiShortcut.app.zip")])
        shutil.rmtree(out / "dist" / "SpotiShortcut.app")
    if code == 0:
        print(f"Built: {next((out / 'dist').iterdir())}")
    return code


def dev(args: list[str]) -> int:
    npm = shutil.which("npm")
    if not npm:
        sys.exit("--dev needs Node.js (npm) to run the UI dev server.")
    if not (FRONTEND / "node_modules").exists():
        subprocess.check_call([npm, "install"], cwd=FRONTEND)
    vite = subprocess.Popen([npm, "run", "dev"], cwd=FRONTEND)  # runs codegen first (predev)
    try:
        env = {**os.environ, "SPOTISHORTCUT_DEV_URL": DEV_URL}
        return wait_for([str(venv_python()), str(ROOT / "main.py"), *args], env=env)
    finally:
        vite.terminate()


def main() -> int:
    if sys.version_info < (3, 10):
        sys.exit("SpotiShortcut needs Python 3.10 or newer.")
    ensure_venv()
    args = sys.argv[1:]
    if "--codegen" in args:
        return codegen()
    if "--build" in args:
        return build(qt="--qt" in args, onedir="--onedir" in args)
    if "--dev" in args:
        return dev([a for a in args if a != "--dev"])
    return wait_for([str(venv_python()), str(ROOT / "main.py"), *args])


def wait_for(cmd: list[str], **kwargs) -> int:
    """Run the app; Ctrl+C / Ctrl+\\ reach it directly (same terminal) and it
    quits on its own, so the launcher only keeps waiting, without a traceback."""
    proc = subprocess.Popen(cmd, **kwargs)
    while True:
        try:
            return proc.wait()
        except KeyboardInterrupt:
            continue


if __name__ == "__main__":
    sys.exit(main())

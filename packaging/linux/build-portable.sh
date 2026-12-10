#!/bin/bash
# The portable Linux builds: the Qt variant made on glibc 2.28, with a
# standalone Python, so nothing depends on the build machine's distro.
# Runs inside quay.io/pypa/manylinux_2_28_x86_64:
#
#   docker run --rm -v "$PWD:/src:ro" -v "$PWD/build/portable:/out" \
#       quay.io/pypa/manylinux_2_28_x86_64 bash /src/packaging/linux/build-portable.sh
#
# /out gets SpotiShortcut-qt (one file) and SpotiShortcut-x86_64.AppImage.
set -euo pipefail

APPIMAGETOOL=https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage

dnf install -y -q nss alsa-lib libxkbfile libXcomposite libXdamage libXrandr libXtst libXi \
    libxkbcommon-x11 xcb-util-cursor xcb-util-image xcb-util-keysyms xcb-util-renderutil xcb-util-wm \
    libglvnd-glx libglvnd-egl libglvnd-opengl fontconfig dbus-libs libdrm mesa-libgbm \
    xorg-x11-server-Xvfb xorg-x11-xauth file

mkdir -p /work && cd /work
tar -C /src --exclude=./.git --exclude=./.venv --exclude=./build --exclude=./pyenv --exclude=node_modules -cf - . | tar -xf -

uv python install 3.12
PYTHON=$(uv python find --managed-python 3.12)
export CC=gcc

# pynput connects to an X display on import: give it a virtual one
xvfb-run -a "$PYTHON" run.py --build --qt
cp build/dist/SpotiShortcut-qt /out/

xvfb-run -a "$PYTHON" run.py --build --qt --onedir

APPDIR=/work/SpotiShortcut.AppDir
mkdir -p "$APPDIR/usr/lib"
cp -a build/dist/SpotiShortcut "$APPDIR/usr/lib/"
ln -s usr/lib/SpotiShortcut/SpotiShortcut "$APPDIR/AppRun"
cp app/gui/assets/icon.png "$APPDIR/spotishortcut.png"
cp packaging/linux/io.github.sandoramix.spotishortcut.desktop "$APPDIR/"
curl -fsSL -o /tmp/appimagetool "$APPIMAGETOOL"
chmod +x /tmp/appimagetool
ARCH=x86_64 /tmp/appimagetool --appimage-extract-and-run "$APPDIR" /out/SpotiShortcut-x86_64.AppImage

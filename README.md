# SpotiShortcut

**Global hotkeys for the song you're listening to on Spotify**, with a small desktop app to manage them.

Website: **https://sandoramix.github.io/spotishortcut/**

- Add/remove the playing song to/from playlists or Liked Songs
- Play/pause, next, previous, shuffle and repeat
- **Now Playing** view: see the current song and flip it in/out of any of your playlists
- **Mini player**: a tiny always-on-top window with adjustable background transparency
- **Shortcut editor**: press *Record*, hit your keys, done. Playlists get one-click "add hotkey" buttons
- Hotkeys fire the moment you press them; volume and seek repeat while held. Like/unlike and add/remove toggles, ±10 s seek, numpad keys, modifier-only combos
- Optional: keep a hotkey's key from also reaching your game or app (Windows)
- **Playlists** view: browse your playlists, remove songs, choose which ones show on Now Playing
- **Sort on Spotify**: reorder a playlist by artist, album, release date, date added, last played or play count (songs keep their added dates; undo available)
- **Split Liked Songs** into playlists by date liked (week to decade), artist, release year or decade, last played, or fixed-size parts
- Nothing playing? Start Spotify or resume on another device from the app
- Runs in the system tray, so hotkeys keep working with the window closed
- Optional start at login (Settings), straight to the tray
- Listening history: import your Spotify data export and keep recording recent plays, then sort and filter any playlist or Liked Songs by last played, added date or play count, and play, move, remove or unlike the songs you pick (e.g. everything not played in a year)
- Updates itself from GitHub releases: downloads in the background, installs when you restart
- Installs itself on first start: into its data folder with a Start Menu / app menu entry and an optional Desktop icon (Windows, Linux), or into `~/Applications` (macOS); a `portable` file next to the binary keeps it where it is

---

## Download

Grab the single-file executable for Windows or Linux from the
[latest release](https://github.com/sandoramix/spotishortcut/releases/latest). No install: run it and
the app walks you through connecting your Spotify account (you create a free Spotify app and paste its
Client ID; the steps are shown in the window).

**Linux (Ubuntu):** download a `.tar.gz` and extract it (the file inside is already executable; a plain
file downloaded by a browser is not, and needs `chmod +x`). There are three:

- `SpotiShortcut-linux.tar.gz`: small, uses your system's WebKit. Ubuntu 22.04 or newer, needs
  `sudo apt install gir1.2-webkit2-4.1`.
- `SpotiShortcut-qt-linux.tar.gz`: bigger (about 250 MB), brings its own Chromium engine. Ubuntu 20.04 or
  newer. Take it if the small one doesn't start, or if its window freezes or closes (can happen with NVIDIA
  drivers). The app can switch between these two itself (*Settings > Window engine*).
- `SpotiShortcut-AppImage-linux.tar.gz`: the Chromium build as an AppImage.

The tray icon needs a desktop with tray support (without it, closing the window quits).

**macOS** (Apple Silicon): no ready-made download for now; build it with `python run.py --build`
(see below), which makes `build/dist/SpotiShortcut.app.zip`. The app is not signed by Apple, so the first
start is blocked: unzip it, open it once, then allow it in *System Settings > Privacy & Security* ("Open Anyway"), or run
`xattr -dr com.apple.quarantine SpotiShortcut.app`. Hotkeys also need *Privacy & Security >
Accessibility*; macOS may ask for that again after an update, because unsigned builds look new to it.

---

## Run from source

Needs Python 3.10+.

```
python run.py            # the app (python3 on Linux)
python run.py --cli      # terminal only, no window
```

The first start creates `.venv` and installs the requirements (about 20 seconds); later starts are
instant. **Linux** also needs the GTK bindings: `sudo apt install python3-gi gir1.2-webkit2-4.1`.

Stuck window or bad config? Press `Ctrl+\` (or `Ctrl+C`) in the terminal to quit.

---

## Where your data lives

At first start you choose your user folder (`%APPDATA%\SpotiShortcut` on Windows,
`~/.config/spotishortcut` on Linux, `~/Library/Application Support/SpotiShortcut` on macOS) or the app
folder (portable). It holds:

- `config.yaml`: your shortcuts. Edit it in the app or by hand; changes apply on save.
  It is created from `config.example.yaml`, which documents every action.
- `spotishortcut.db`: settings, login and the song cache.

*Settings* shows the folder and can move the data between the two places in one click.

---

## Development

The UI is Svelte 5 + Vite + Tailwind (shadcn-svelte) in `app/gui/frontend`, shown in a
[pywebview](https://pywebview.flowrl.com/) window. The built UI (`app/gui/frontend/dist`) is committed,
so running from source needs no Node.js. To work on the UI (needs Node.js):

```
python run.py --dev       # Vite dev server with hot reload + the app
python run.py --codegen   # regenerate TypeScript types from the Python models
```

Types shared by Python and the UI are declared once in Python (Pydantic) and generated into
`src/lib/api.gen.ts`. UI text lives in `src/lib/i18n` (English in `en.ts`; add a language by adding a file
next to it).

### Build the executable

```
python run.py --build     # -> build/dist/SpotiShortcut(.exe), or SpotiShortcut.app.zip on macOS
```

PyInstaller packs everything into one file (on macOS, one zipped `.app`); the data files are created at
first run.

### Releases

GitHub Actions (`.github/workflows/build.yml`) builds the Windows and Linux files when a version
tag is pushed, and **publishes a release** with them attached (it can also be started by hand from
the Actions tab):

```
git tag v2.1.0
git push origin v2.1.0
```

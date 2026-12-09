"""SpotiShortcut entry point.

    python main.py          # GUI (window + tray), hotkeys in the background
    python main.py --cli    # terminal only (shortcuts: config.yaml in the data folder)
"""
import argparse
import os
import sys


def run_cli() -> None:
	from app.credentials import setup_in_terminal
	from app.custom_spotify import CustomSpotify
	from app.events import log
	from app.hotkeys import HotkeyManager, spotify_handlers
	from app.messages import Code
	from app.paths import config_file
	from app import quit_keys
	from app.utils import CLOSE, SHOW_WINDOW

	data_dir, db = setup_in_terminal()
	log(Code.DATA_FOLDER, path=str(data_dir))
	spotify = CustomSpotify(db)

	def close(_=None):
		log(Code.BYE)
		hotkeys.stop()
		spotify.exit()
		# Hard exit: the pynput listener thread would otherwise keep the process alive.
		os._exit(0)

	handlers = spotify_handlers(spotify)
	handlers[CLOSE] = close
	handlers[SHOW_WINDOW] = lambda _: log(Code.NO_WINDOW_IN_CLI, "warning")
	hotkeys = HotkeyManager(config_file(data_dir), handlers)
	hotkeys.start()
	quit_keys.watch(close)  # after setup: its prompts read the terminal
	log(Code.QUIT_KEYS)
	try:
		hotkeys.join()
	except KeyboardInterrupt:
		close()


def _safe_console() -> None:
	"""Characters the console can't show are replaced, never an error
	(e.g. emoji in song titles on a Windows code page console)."""
	for stream in (sys.stdout, sys.stderr):
		try:
			stream.reconfigure(errors="backslashreplace")
		except (AttributeError, ValueError, OSError):
			pass  # no console (windowed build) or not reconfigurable


def main() -> None:
	_safe_console()
	if sys.argv[1:] == ["--engine-check"]:
		# Run on a downloaded build before it replaces the current one.
		from app.gui.engine_check import check
		check()
		return
	from app import installer, updater
	argv, installed_from = installer.take_installed_from(sys.argv[1:])
	# Windows release started from a download: move into the data folder, add
	# shortcuts and start that copy instead (see app/installer.py).
	if installer.should_install() and installer.install_and_launch(argv):
		return
	if installed_from:
		installer.remove_original(installed_from)
	parser = argparse.ArgumentParser(prog="SpotiShortcut")
	parser.add_argument("--cli", action="store_true", help="run in the terminal without a window")
	parser.add_argument("--minimized", action="store_true", help="start in the tray, without the window (used at login)")
	args = parser.parse_args(argv)
	from app import single_instance
	if not single_instance.acquire():
		from app.messages import Code, message
		text = message(Code.ALREADY_RUNNING).english()
		if args.cli:
			print(text)
		else:
			single_instance.warn(text)
		return
	# An update downloaded last time: start the new version instead.
	if updater.staged():
		single_instance.release()  # the new version takes it
		if updater.apply_staged(argv):
			return
		single_instance.acquire()
	if args.cli:
		run_cli()
	else:
		from app.gui.app import run_gui
		run_gui(minimized=args.minimized)


if __name__ == "__main__":
	main()

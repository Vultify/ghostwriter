"""Where Ghostwriter keeps its files. The program lives in the folder it was installed to. My own files (settings,
dictionary, history, logs) live there too on Windows, and in ~/.local/share/ghostwriter on Linux, where a package
installs the program into a folder only the system can write to."""

import os
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
# Set by the AppImage's runtime: the AppImage file itself, and the folder it's mounted at while it runs. That folder
# is read-only and gone once Ghostwriter quits, so anything saved for later (the launcher entry, Omarchy's commands,
# the bar panel's Start) names the AppImage file instead.
_APPDIR = os.environ.get("APPDIR")
APPIMAGE = (Path(os.environ["APPIMAGE"]) if os.environ.get("APPIMAGE") and _APPDIR
            and Path(_APPDIR).resolve() == PROJECT else None)
_TESTS_DIR = os.environ.get("GHOSTWRITER_USER_DIR")  # for tests, which must never touch my real files
if _TESTS_DIR:
    USER_DIR = Path(_TESTS_DIR)
elif sys.platform == "win32":
    USER_DIR = PROJECT
else:
    _data_home = Path(os.environ.get("XDG_DATA_HOME", ""))
    USER_DIR = (_data_home if _data_home.is_absolute() else Path.home() / ".local" / "share") / "ghostwriter"
# Where a Linux copy kept my files before they moved to USER_DIR. There's no such folder on Windows, where they
# never moved, or for the tests, whose throwaway folder would take my real files with it when it's deleted.
OLD_USER_DIR = PROJECT if sys.platform != "win32" and not _TESTS_DIR and not APPIMAGE else None
OWN_APP = "Ghostwriter"  # how History names the app window itself
SETTINGS_PATH = USER_DIR / "settings.json"
DICTIONARY_PATH = USER_DIR / "dictionary.txt"  # personal, so it isn't in git
STARTER_PATH = PROJECT / "dictionary.example.txt"  # copied to dictionary.txt on first run
DICTIONARY_DATES_PATH = USER_DIR / "dictionary-dates.json"  # when each entry was added, for the app window
HISTORY_PATH = USER_DIR / "history.db"  # personal, so it isn't in git
APP_ICONS_DIR = USER_DIR / "app-icons"  # the icons of apps dictated into, for History
STARTUP_PATH = USER_DIR / "startup.json"  # what the tray app is doing as it starts, for the window
TIER_PATH = USER_DIR / "tier.json"  # the speech model tier Ghostwriter picked for this PC
LOWERED_SOUNDS_PATH = USER_DIR / "lowered-sounds.json"  # other apps' volumes while turned down, to undo after a crash
RECORDINGS_DIR = USER_DIR / "recordings"  # dictations kept for comparing models, only when asked to
LOG_DIR = USER_DIR / "logs"
LOG_PATH = LOG_DIR / "ghostwriter.log"
WINDOW_LOG_PATH = LOG_DIR / "window.log"
WHISPER_CPP_DIR = PROJECT / ".whisper-cpp"  # the speech engine, for every graphics card
WHISPER_SERVER = WHISPER_CPP_DIR / ("whisper-server.exe" if sys.platform == "win32" else "whisper-server")
WEB_DATA_DIR = USER_DIR / ".webview"  # the app window's scratch space, cleared on every start
# The Python this copy runs on: its .venv in a git checkout, and otherwise the one it was started with, like the
# Arch package's own.
_VENV_PYTHON = PROJECT / ".venv" / "bin" / "python"
PYTHON = _VENV_PYTHON if _VENV_PYTHON.exists() else Path(sys.executable)
# How to start this copy later, from a launcher entry or a command, and the folder to start it in.
LAUNCH_COMMAND = [str(APPIMAGE)] if APPIMAGE else [str(PYTHON), "-m", "ghostwriter"]
LAUNCH_FOLDER = APPIMAGE.parent if APPIMAGE else PROJECT
UI_DIR = Path(__file__).resolve().parent / "ui"
ICON_PATH = Path(__file__).resolve().parent / "assets" / "ghostwriter.ico"
SPEED_TEST_CLIP = Path(__file__).resolve().parent / "assets" / "speed-test.wav"  # timed to pick a tier

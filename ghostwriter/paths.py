"""Where Ghostwriter keeps its files. The program lives in the folder it was installed to. My own files (settings,
dictionary, history, logs) live in %APPDATA%/Ghostwriter on Windows when the setup .exe installed it, and in
~/.local/share/ghostwriter on Linux, since an installed program's folder gets replaced by every update. A Windows
git checkout keeps them in its own folder."""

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
SETUP_MARKER = ".setup-install"  # put in the program folder by the Windows setup .exe (scripts/build_setup.ps1)
SETUP_INSTALL = sys.platform == "win32" and (PROJECT / SETUP_MARKER).is_file()
# Written in my files' folder by get.ps1 when the copy it replaces lives somewhere other than ~\Ghostwriter, like one
# unzipped from GitHub and set up with install.bat: that copy's folder, so the new copy moves my files out of it.
OLD_INSTALL_NOTE = "old-install.txt"
_TESTS_DIR = os.environ.get("GHOSTWRITER_USER_DIR")  # for tests, which must never touch my real files


def user_dir(platform: str, setup_install: bool, environ: dict[str, str], home: Path) -> Path:
    """Where my own files live, for a copy installed the given way."""
    if environ.get("GHOSTWRITER_USER_DIR"):
        return Path(environ["GHOSTWRITER_USER_DIR"])
    if platform == "win32":
        return Path(environ["APPDATA"]) / "Ghostwriter" if setup_install else PROJECT
    data_home = Path(environ.get("XDG_DATA_HOME", ""))
    return (data_home if data_home.is_absolute() else home / ".local" / "share") / "ghostwriter"


def old_user_dir(platform: str, setup_install: bool, environ: dict[str, str], home: Path) -> Path | None:
    """Where an older copy kept my files before they moved to user_dir: the program folder on Linux, and on Windows
    the folder of the copy the setup .exe replaced (the one get.ps1 noted, or the one-line install's ~\\Ghostwriter).
    None for a Windows git checkout, whose files never moved, and for the tests, whose throwaway folder would take
    my real files with it when it's deleted."""
    if environ.get("GHOSTWRITER_USER_DIR"):
        return None
    if platform != "win32":
        return None if APPIMAGE else PROJECT
    if not setup_install:
        return None
    folders = [home / "Ghostwriter"]
    try:
        noted = (user_dir(platform, setup_install, environ, home) / OLD_INSTALL_NOTE).read_text("utf-8-sig").strip()
    except OSError:
        noted = ""
    if noted and Path(noted).is_absolute():
        folders.insert(0, Path(noted))
    for folder in folders:
        # Only an old copy: never someone's own checkout, or a folder the setup installed itself.
        if ((folder / "ghostwriter" / "__init__.py").is_file() and not (folder / ".git").exists()
                and not (folder / SETUP_MARKER).exists()):
            return folder
    return None


USER_DIR = user_dir(sys.platform, SETUP_INSTALL, dict(os.environ), Path.home())
OLD_USER_DIR = old_user_dir(sys.platform, SETUP_INSTALL, dict(os.environ), Path.home())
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
# The speech models Ghostwriter downloads, kept apart from my files since they can always be downloaded again, and
# apart from the program, which an update replaces. Shared by every copy on the PC, like a git checkout's.
if sys.platform == "win32":
    MODELS_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Ghostwriter" / "models"
else:
    _cache_home = Path(os.environ.get("XDG_CACHE_HOME", ""))
    MODELS_DIR = (_cache_home if _cache_home.is_absolute() else Path.home() / ".cache") / "ghostwriter" / "models"
WHISPER_SERVER = WHISPER_CPP_DIR / ("whisper-server.exe" if sys.platform == "win32" else "whisper-server")
WEB_DATA_DIR = USER_DIR / ".webview"  # the app window's scratch space, cleared on every start
# The Python this copy runs on: its .venv in a git checkout, and otherwise the one it was started with, like the
# Arch package's or the Windows setup's own. On Windows it's pythonw, which runs without opening a terminal.
if sys.platform == "win32":
    _VENV_PYTHON = PROJECT / ".venv" / "Scripts" / "pythonw.exe"
    _OWN_PYTHON = Path(sys.executable).with_name("pythonw.exe")
else:
    _VENV_PYTHON = PROJECT / ".venv" / "bin" / "python"
    _OWN_PYTHON = Path(sys.executable)
PYTHON = _VENV_PYTHON if _VENV_PYTHON.exists() else _OWN_PYTHON
# How to start this copy later, from a launcher entry or a command, and the folder to start it in.
LAUNCH_COMMAND = [str(APPIMAGE)] if APPIMAGE else [str(PYTHON), "-m", "ghostwriter"]
LAUNCH_FOLDER = APPIMAGE.parent if APPIMAGE else PROJECT
UI_DIR = Path(__file__).resolve().parent / "ui"
ICON_PATH = Path(__file__).resolve().parent / "assets" / "ghostwriter.ico"
SPEED_TEST_CLIP = Path(__file__).resolve().parent / "assets" / "speed-test.wav"  # timed to pick a tier

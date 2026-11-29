"""Installing and updating on Linux. Ghostwriter installs there as the Arch package ghostwriter-dictation, which
Omarchy's Update keeps up to date along with the rest of the system. A git checkout updates with git pull and builds
its speech engine with scripts/build_whisper_cpp.sh."""

import json
import subprocess
from pathlib import Path

from ghostwriter.linux import tray_icon
from ghostwriter.paths import PROJECT

PACKAGE = "ghostwriter-dictation"
PACKAGE_MARKER = ".arch-package"  # put in the package's folder by its PKGBUILD
# How Omarchy's own menu opens its Update.
_TERMINAL = "omarchy-launch-floating-terminal-with-presentation"


def packaged(folder: Path = PROJECT) -> bool:
    """Whether this copy is the Arch package, which only pacman updates."""
    return (folder / PACKAGE_MARKER).is_file()


INSTALL_COMMAND = f"yay -S {PACKAGE}" if packaged() else "bash scripts/build_whisper_cpp.sh"
UPDATE_QUESTION = ("Update now? Omarchy's Update opens and updates Ghostwriter along with the rest of your system, "
                   "then starts Ghostwriter again.")


def start_update(folder: Path) -> None:
    """Open Omarchy's Update in a terminal. It closes Ghostwriter first, so pacman never swaps its files while it
    runs, and starts it again after, even if the update was turned down."""
    if not packaged(folder):
        raise RuntimeError("Only the ghostwriter-dictation package updates from here; a git checkout uses git pull")
    tray = _tray_pid()
    command = (f"{f'kill -INT {tray}; ' if tray else ''}omarchy-update; status=$?; "
               f"setsid -f uwsm-app -- {PACKAGE} --tray >/dev/null 2>&1; (exit $status)")
    subprocess.Popen([_TERMINAL, command], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _tray_pid() -> int | None:
    """The running Ghostwriter, from the status file it keeps for Omarchy's panel. The window asks for updates too,
    and it's the tray app that has to close."""
    try:
        status = json.loads(tray_icon.STATUS_PATH.read_text(encoding="utf-8"))
        pid = int(status["pid"])
        alive = status.get("state") != "stopped" and b"-m\0ghostwriter" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return pid if alive else None

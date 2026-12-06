"""Installing and updating on Linux. Ghostwriter installs there as an AppImage, which updates itself from GitHub's
releases (appimage.py), or as the Arch package ghostwriter-dictation, which Omarchy's Update keeps up to date along
with the rest of the system. A git checkout updates with git pull and builds its speech engine with
scripts/build_whisper_cpp.sh."""

import json
import shlex
import subprocess
import time
import urllib.request
from pathlib import Path

from ghostwriter import __version__
from ghostwriter.linux import appimage, tray_icon
from ghostwriter.paths import APPIMAGE, PROJECT

PACKAGE = "ghostwriter-dictation"  # also package_files.COMMAND and the PKGBUILD's pkgname
PACKAGE_MARKER = ".arch-package"  # put in the package's folder by its PKGBUILD
AUR_INFO_URL = f"https://aur.archlinux.org/rpc/v5/info/{PACKAGE}"
UPDATING_MARKER = "updating"  # in the state folder while an update runs, so the dictation keys don't start a copy
STARTING_MARKER = "starting"  # there while a copy loads, for the same reason (omarchy_dictation's commands make it too)
# How Omarchy's own menu opens its Update.
_TERMINAL = "omarchy-launch-floating-terminal-with-presentation"
_RESTART = f"setsid -f uwsm-app -- {PACKAGE} --tray >/dev/null 2>&1"


def packaged(folder: Path = PROJECT) -> bool:
    """Whether this copy is the Arch package, which only pacman updates."""
    return (folder / PACKAGE_MARKER).is_file()


if APPIMAGE:
    INSTALL_COMMAND = f"https://github.com/Vultify/ghostwriter/releases/latest/download/{appimage.FILE_NAME}"
    UPDATE_QUESTION = appimage.UPDATE_QUESTION
else:
    INSTALL_COMMAND = f"yay -S {PACKAGE}" if packaged() else "bash scripts/build_whisper_cpp.sh"
    UPDATE_QUESTION = ("Update now? Omarchy's Update opens and updates Ghostwriter along with the rest of your "
                       "system, then starts Ghostwriter again.")


def latest_version(timeout: float) -> str | None:
    """For the package, the version the AUR has, since that's what Omarchy's Update installs, and this version while
    the AUR has none. None for other copies, like the AppImage, which go by GitHub's releases."""
    if not packaged():
        return None
    request = urllib.request.Request(AUR_INFO_URL, headers={"User-Agent": "Ghostwriter"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        results = json.load(response).get("results") or []
    return results[0]["Version"].split("-")[0] if results else __version__


def start_update(folder: Path) -> None:
    """The AppImage downloads the new one itself. The package opens Omarchy's Update in its floating terminal, which
    closes Ghostwriter first, so pacman never swaps its files while it runs, and starts it again after, however the
    update ends."""
    if APPIMAGE:
        appimage.update()
        return
    if not packaged(folder):
        raise RuntimeError("Only the ghostwriter-dictation package updates from here; a git checkout uses git pull")
    subprocess.Popen([_TERMINAL, update_command(_tray_pid())], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def update_command(tray: int | None) -> str:
    """The shell line Omarchy's terminal runs: mark the update, close the tray app and wait for it to go, run
    Omarchy's Update, then start Ghostwriter again. The traps start it again too if the terminal is closed or the
    update is stopped partway, and the update's own result is what the terminal reports."""
    state = tray_icon.STATUS_PATH.parent
    updating, starting = (shlex.quote(str(state / marker)) for marker in (UPDATING_MARKER, STARTING_MARKER))
    # Marked as starting before the update's own mark goes, so a dictation key pressed in between starts no second copy.
    restart = f'touch "$starting"; rm -f "$updating"; {_RESTART}'
    parts = [f"updating={updating}", f"starting={starting}", 'mkdir -p "$(dirname "$updating")"', 'touch "$updating"',
             f"trap '{restart}; exit 129' HUP", f"trap '{restart}; exit 130' INT", f"trap '{restart}; exit 143' TERM"]
    if tray:
        parts += [f"kill -INT {tray}", f"for _ in $(seq 50); do kill -0 {tray} 2>/dev/null || break; sleep 0.1; done"]
    parts += ["omarchy-update", "status=$?", "trap - HUP INT TERM", restart, "(exit $status)"]
    return "; ".join(parts)


def _tray_pid() -> int | None:
    """The running Ghostwriter, from the status file it keeps for Omarchy's panel. The window asks for updates too,
    and it's the tray app that has to close, so the process has to be `-m ghostwriter` exactly, not the window's
    `-m ghostwriter.window`. The file is rewritten in place, so a half-written read is tried again."""
    for _ in range(5):
        try:
            status = json.loads(tray_icon.STATUS_PATH.read_text(encoding="utf-8"))
            break
        except ValueError:
            time.sleep(0.05)
        except OSError:
            return None
    else:
        return None
    try:
        pid = int(status["pid"])
        alive = status.get("state") != "stopped" and b"-m\0ghostwriter\0" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return pid if alive else None

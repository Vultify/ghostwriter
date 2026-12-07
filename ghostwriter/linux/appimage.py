"""Ghostwriter as an AppImage: one file, Ghostwriter-x86_64.AppImage, that runs on its own.

The first time it runs from anywhere else (like ~/Downloads), it moves itself into ~/Applications, where AppImages
usually live, and starts again from there. Each start then points the launcher entry, Start at login, and Omarchy's
dictation commands at that file, so nothing breaks if the download folder gets cleaned out. Check for updates
downloads the new release's AppImage next to it, checks it against the checksum GitHub publishes, swaps it in, and
starts Ghostwriter again.
"""

import logging
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

from ghostwriter import paths, releases

FILE_NAME = "Ghostwriter-x86_64.AppImage"  # the release's file, and the name it's kept under
UPDATE_QUESTION = "Update now? Ghostwriter downloads the new version, then closes and starts again."

log = logging.getLogger("ghostwriter")


def applications_folder() -> Path:
    return Path.home() / "Applications"


def move_into_place(appimage: Path | None = paths.APPIMAGE, folder: Path | None = None) -> Path | None:
    """Move the AppImage into ~/Applications unless it's already there, replacing an older copy by the same name.
    Returns where it went, or None when it stayed. Runs before logging starts, so trouble goes to stderr and
    Ghostwriter carries on from where it is."""
    folder = folder or applications_folder()
    if not appimage or appimage.parent.resolve() == folder.resolve():
        return None
    target = folder / FILE_NAME
    try:
        folder.mkdir(parents=True, exist_ok=True)
        try:
            appimage.rename(target)  # instant on the same drive, and a running copy keeps the file it opened
        except OSError:  # another drive: copied beside it, then swapped in, so a cut-off copy never takes its place
            draft = folder / f".{FILE_NAME}.new"
            shutil.copyfile(appimage, draft)
            draft.chmod(0o755)
            draft.replace(target)
            appimage.unlink()
    except OSError as error:
        print(f"Ghostwriter couldn't move itself into {folder}, so it runs from {appimage.parent}: {error}",
              file=sys.stderr)
        return None
    return target


def restart_from(target: Path) -> None:
    """Start the moved AppImage in this process's place, with the same arguments."""
    os.execv(target, [str(target), *sys.argv[1:]])


def set_up() -> None:
    """Point the launcher entry, Start at login, and Omarchy's dictation commands at this AppImage. Runs on every
    start, so they follow the file if it's renamed. Never raises: Ghostwriter runs the same without them."""
    from ghostwriter.linux import omarchy_dictation, omarchy_setup, shortcuts

    try:
        shortcuts.make_launcher_entry()
        if shortcuts.starts_at_login():
            shortcuts.set_start_at_login(True)
        if omarchy_setup.on_omarchy():
            omarchy_dictation.add_commands()
    except (OSError, ValueError):
        log.warning("Couldn't set up the launcher entry and commands for the AppImage", exc_info=True)


def update(appimage: Path | None = paths.APPIMAGE, timeout: float = 30) -> None:
    """Download the latest release's AppImage over this one, then close and start the new one. Raises when the
    download fails or doesn't match GitHub's checksum, leaving this copy as it was."""
    if not appimage:
        raise RuntimeError("This copy isn't an AppImage")
    url, digest = releases.latest_asset(FILE_NAME, timeout)
    _notify("Downloading the new version of Ghostwriter. It starts again when it's done.")
    draft = appimage.with_name(f".{appimage.name}.new")
    try:
        releases.download(url, digest, draft, timeout)
        draft.chmod(0o755)
        draft.replace(appimage)  # the running copy keeps reading the file it opened
    finally:
        draft.unlink(missing_ok=True)
    log.info("Updated %s; starting it again", appimage)
    from ghostwriter.linux import install

    # Update runs in whichever process asked: the tray app (its menu) or the app window. Either way it's the tray app
    # that has to quit, and quitting it closes the window too.
    tray = install.tray_pid()
    _restart_after_quitting(appimage, tray or os.getpid())
    if tray:
        try:
            os.kill(tray, signal.SIGINT)  # the same clean quit as Ctrl+C or the bar panel's Quit
        except ProcessLookupError:  # it quit on its own meanwhile, and the restart starts the new one all the same
            pass
    else:
        # No tray app running, so this is a window on its own. Its GTK loop never hands Python a SIGINT, but nothing
        # handles SIGTERM there, so that ends it.
        os.kill(os.getpid(), signal.SIGTERM)


def _restart_after_quitting(appimage: Path, quitting: int) -> None:
    """Start the new AppImage in the bar once the process quitting has quit. The starting marker keeps Omarchy's
    dictation keys from starting a second copy in between, the way an Omarchy update does."""
    from ghostwriter.linux import install, tray_icon

    starting = tray_icon.STATUS_PATH.parent / install.STARTING_MARKER
    starting.parent.mkdir(parents=True, exist_ok=True)
    starting.touch()
    start = ["uwsm-app", "--", str(appimage), "--tray"] if shutil.which("uwsm-app") else [str(appimage), "--tray"]
    script = 'while kill -0 "$1" 2>/dev/null; do sleep 0.1; done; shift; exec "$@"'
    # Started from the home folder: this process runs inside an AppImage's temporary folder, which is gone by the time
    # the new copy starts, and uwsm-app starts apps in the folder it was started from, so it would fail silently.
    subprocess.Popen(["bash", "-c", script, "restart", str(quitting), *start], start_new_session=True, cwd=Path.home(),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _notify(text: str) -> None:
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Ghostwriter", "Ghostwriter", text], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

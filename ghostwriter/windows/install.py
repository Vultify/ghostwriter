"""Installing and updating on Windows. Ghostwriter installs from Ghostwriter-Setup.exe (scripts/build_setup.ps1), and
Check for updates downloads the newest release's setup .exe and runs it without its screens. The setup closes
Ghostwriter, swaps in the new version, and starts it again. A git checkout is set up with install.bat and updates
with git pull."""

import contextlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from ghostwriter import releases
from ghostwriter.paths import SETUP_INSTALL, SETUP_MARKER

SETUP_FILE = "Ghostwriter-Setup.exe"  # the release's file; the version is inside it, not in its name
# How to install again, when a part is missing: the setup, or install.bat in a git checkout.
INSTALL_COMMAND = (f"https://github.com/Vultify/ghostwriter/releases/latest/download/{SETUP_FILE}" if SETUP_INSTALL
                   else "install.bat")
UPDATE_QUESTION = "Update now? Ghostwriter downloads the new version, then closes, updates, and starts again."
# No screens or questions. The setup starts Ghostwriter again in the tray when it's run this way.
SILENT_SETUP = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
BRIDGE_URL = "https://raw.githubusercontent.com/Vultify/ghostwriter/main/get.ps1"
# The setup must outlive Ghostwriter, which it closes, so it gets no console and its own process group.
_DETACHED = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP


def latest_version(timeout: float) -> None:
    """Windows installs update from GitHub's releases, which updates.py checks itself."""
    return None


def start_update(folder: Path, timeout: float = 60, download_folder: Path | None = None) -> None:
    """Download the latest release's setup .exe, check it against GitHub's checksum, and run it silently. Raises when
    the download fails, leaving everything as it was. A copy the setup didn't install (unzipped and set up with
    install.bat) runs get.ps1 instead, the way 1.7.0 does, which closes it and has the setup copy take its files."""
    if not (folder / SETUP_MARKER).is_file():
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                          f"irm {BRIDGE_URL} | iex; Read-Host 'Press Enter to close this window'"],
                         env={**os.environ, "GHOSTWRITER_HOME": str(folder)}, creationflags=subprocess.CREATE_NEW_CONSOLE)
        return
    url, digest = releases.latest_asset(SETUP_FILE, timeout)
    download_folder = download_folder or Path(tempfile.gettempdir()) / "Ghostwriter-update"
    download_folder.mkdir(parents=True, exist_ok=True)
    for earlier in download_folder.iterdir():  # earlier updates' setups; one still running is locked and stays
        shutil.rmtree(earlier, ignore_errors=True)
    # A folder of its own, so a second update started meanwhile never writes over a setup that's running.
    setup = Path(tempfile.mkdtemp(dir=download_folder)) / SETUP_FILE
    try:
        releases.download(url, digest, setup, timeout)
    except BaseException:
        with contextlib.suppress(OSError):  # the download's own error is the one to report
            setup.unlink(missing_ok=True)  # never run a download that was cut short or didn't match
        raise
    subprocess.Popen([str(setup), *SILENT_SETUP], creationflags=_DETACHED, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

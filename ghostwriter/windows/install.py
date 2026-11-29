"""Installing and updating on Windows, which get.ps1 does in PowerShell."""

import os
import subprocess
from pathlib import Path

from ghostwriter.windows.processes import NEW_CONSOLE

INSTALL_COMMAND = "irm https://raw.githubusercontent.com/Vultify/ghostwriter/main/get.ps1 | iex"
UPDATE_QUESTION = "Update now? Ghostwriter will close, update, and start again."


def latest_version(timeout: float) -> None:
    """Windows installs update from GitHub's releases, which updates.py checks itself."""
    return None


def start_update(folder: Path) -> None:
    """Open a PowerShell window that runs get.ps1 on this folder; it closes Ghostwriter, updates, and restarts it."""
    command = f"{INSTALL_COMMAND}; Read-Host 'Press Enter to close this window'"
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        env={**os.environ, "GHOSTWRITER_HOME": str(folder)},
        creationflags=NEW_CONSOLE,
    )

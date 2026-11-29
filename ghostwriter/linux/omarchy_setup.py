"""What Ghostwriter sets up in Omarchy for itself each time it starts, so a fresh install needs nothing done by hand:
its panel in Omarchy's bar, and its row in Omarchy's list of dictation apps.

A git checkout links the panel to its own folder, so edits show after a rescan. Any other copy, like the Arch
package, gets a copy of its own panel, refreshed after an update. The panel goes into the bar, just after the tray,
only the first time: taken out of the bar later, it stays out. A panel someone linked by hand is left alone.

    python -m ghostwriter.linux.omarchy_setup --link   # what scripts/install_omarchy_panel.sh runs
"""

import filecmp
import json
import logging
import shutil
import subprocess
import sys
import time
from pathlib import Path

from ghostwriter import updates
from ghostwriter.linux import omarchy_dictation, tray_icon
from ghostwriter.paths import PROJECT

log = logging.getLogger("ghostwriter")

PLUGIN_ID = "vultify.ghostwriter"
SOURCE = PROJECT / "ghostwriter" / "linux" / "omarchy"
TRAY = "omarchy.tray"
TRAY_ITEM = "Ghostwriter"  # the tray icon's name there, hidden while the panel takes its place
_SHOWN_MARKER = "panel-shown"  # in Ghostwriter's state folder, once the panel has been put in the bar
_FOUND_SECONDS = 5  # how long the shell gets to find a new plugin


def on_omarchy() -> bool:
    return Path("/usr/share/omarchy").is_dir() and shutil.which("omarchy") is not None


def plugins_folder() -> Path:
    return omarchy_dictation.config_home() / "omarchy" / "plugins"


def set_up(link: bool | None = None, source: Path = SOURCE, plugins: Path | None = None,
           state: Path | None = None) -> None:
    """Put the panel in place and in the bar, and the menu row in Omarchy's dictation list. link defaults to whether
    this copy is a git checkout. Never raises: Ghostwriter starts the same without them."""
    if not on_omarchy():
        return
    try:
        omarchy_dictation.add_menu_row()
        changed = place_panel(source, (plugins or plugins_folder()) / PLUGIN_ID,
                              updates.is_git_checkout() if link is None else link)
        marker = (state or tray_icon.STATUS_PATH.parent) / _SHOWN_MARKER
        if not marker.exists():
            show_in_bar()
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.touch()
        elif changed:
            _omarchy_shell("rescanPlugins")  # so the bar loads the new panel files
    except (OSError, ValueError, subprocess.SubprocessError):
        log.warning("Couldn't set Ghostwriter up in Omarchy's bar and menu", exc_info=True)


def place_panel(source: Path, target: Path, link: bool) -> bool:
    """Link or copy the panel into Omarchy's plugin folder, and return whether anything changed. A link that's
    already there is someone's choice, so it stays."""
    if target.is_symlink():
        return False
    if link and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(source, target_is_directory=True)
        return True
    if link or (target.is_dir() and _same(source, target)):
        return False
    # Copied beside it and swapped in, so the bar never loads a half-copied panel.
    draft, old = target.with_name(f".{target.name}.new"), target.with_name(f".{target.name}.old")
    for leftover in (draft, old):
        shutil.rmtree(leftover, ignore_errors=True)
    shutil.copytree(source, draft, ignore=shutil.ignore_patterns("__pycache__"))
    if target.exists():
        target.rename(old)
    draft.rename(target)
    shutil.rmtree(old, ignore_errors=True)
    return True


def show_in_bar() -> None:
    """Turn the panel on just after the tray, beside its arrow, and hide Ghostwriter's own tray icon there."""
    _omarchy_shell("rescanPlugins")
    deadline = time.monotonic() + _FOUND_SECONDS  # the shell finds new plugins in the background
    while not any(plugin.get("id") == PLUGIN_ID for plugin in _plugins()) and time.monotonic() < deadline:
        time.sleep(0.25)
    _omarchy("plugin", "enable", PLUGIN_ID, "--after", TRAY)
    pinned, hidden = _tray_list("pinned"), _tray_list("hidden")
    _omarchy("bar", "set", TRAY, "pinned", json.dumps([item for item in pinned if item != TRAY_ITEM]), "--json")
    _omarchy("bar", "set", TRAY, "hidden", json.dumps(sorted({*hidden, TRAY_ITEM})), "--json")


def _same(source: Path, target: Path) -> bool:
    """Whether target holds exactly the files in source."""
    def files(folder: Path) -> set[Path]:
        return {path.relative_to(folder) for path in folder.rglob("*")
                if path.is_file() and "__pycache__" not in path.parts}

    names = files(source)
    return names == files(target) and all(filecmp.cmp(source / name, target / name, shallow=False) for name in names)


def _plugins() -> list[dict]:
    try:
        return json.loads(_omarchy_shell("listPlugins") or "[]")
    except ValueError:
        return []


def _tray_list(key: str) -> list[str]:
    try:
        value = json.loads(_omarchy("bar", "get", TRAY, key, check=False) or "[]")
    except ValueError:
        return []
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _omarchy(*arguments: str, check: bool = True) -> str:
    return subprocess.run(["omarchy", *arguments], capture_output=True, text=True, timeout=20, check=check).stdout


def _omarchy_shell(command: str) -> str:
    return subprocess.run(["omarchy-shell", "-q", "shell", command], capture_output=True, text=True,
                          timeout=20).stdout


def link_by_hand() -> None:
    """What scripts/install_omarchy_panel.sh does: link this checkout's panel in place of whatever is there."""
    target = plugins_folder() / PLUGIN_ID
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.exists():
        shutil.rmtree(target)
    place_panel(SOURCE, target, link=True)
    show_in_bar()


if __name__ == "__main__":
    if not on_omarchy():
        sys.exit("This desktop isn't Omarchy, so Ghostwriter stays in the tray.")
    if "--link" in sys.argv[1:]:
        link_by_hand()
        print("Ghostwriter's panel is in the bar, linked to this folder.")
    else:
        set_up()

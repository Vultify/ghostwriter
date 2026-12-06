"""What Ghostwriter sets up in Omarchy for itself each time it starts, so a fresh install needs nothing done by hand:
its panel in Omarchy's bar, and its row in Omarchy's list of dictation apps.

A git checkout links the panel to its own folder, so edits show after a rescan. Any other copy, like the Arch
package, gets a copy of its own panel, refreshed after an update. The panel goes into the bar, just after the tray,
only the first time: taken out of the bar later, it stays out. A panel someone linked by hand is left alone, and a
git checkout doesn't replace another copy's panel; scripts/install_omarchy_panel.sh links it over that on purpose.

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
    except (OSError, ValueError, UnicodeError):
        log.warning("Couldn't add Ghostwriter to Omarchy's dictation menu", exc_info=True)
    try:
        target = (plugins or plugins_folder()) / PLUGIN_ID
        had_panel = target.exists()
        changed = place_panel(source, target, updates.is_git_checkout() if link is None else link)
        marker = (state or tray_icon.STATUS_PATH.parent) / _SHOWN_MARKER
        if not marker.exists():
            # A panel set up before Ghostwriter did this itself stays wherever it was put.
            if not (had_panel and _enabled()):
                show_in_bar()
            _mark_shown(marker)
        elif changed:
            # The bar keeps the panel code it compiled at login: neither a rescan nor its plugin reload swaps in new
            # files (tried 2026-12-05), so an update that changed the panel restarts the bar once. Omarchy's
            # restart command refuses while the screen is locked.
            subprocess.run(["omarchy-restart-shell"], capture_output=True, timeout=60)
    except (OSError, ValueError, subprocess.SubprocessError):
        log.warning("Couldn't put Ghostwriter's panel in Omarchy's bar", exc_info=True)


def place_panel(source: Path, target: Path, link: bool) -> bool:
    """Link or copy the panel into Omarchy's plugin folder, and return whether anything changed. A working link
    that's already there is someone's choice, so it stays; a broken one, say to a checkout since moved, is replaced."""
    if target.is_symlink():
        if target.exists():
            return False
        target.unlink()
    if link and not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(source, target_is_directory=True)
        return True
    if link or (target.is_dir() and _same(source, target)):
        return False
    # Copied beside it and swapped in, so the bar never loads a half-copied panel.
    draft, old = target.with_name(f".{target.name}.new"), target.with_name(f".{target.name}.old")
    for leftover in (draft, old):
        _remove(leftover)
    shutil.copytree(source, draft, ignore=shutil.ignore_patterns("__pycache__"))
    if target.exists():
        target.rename(old)
    draft.rename(target)
    _remove(old)
    return True


def show_in_bar() -> None:
    """Turn the panel on just after the tray, beside its arrow, and hide Ghostwriter's own tray icon there."""
    _omarchy_shell("rescanPlugins")
    deadline = time.monotonic() + _FOUND_SECONDS  # the shell finds new plugins in the background
    while not any(plugin.get("id") == PLUGIN_ID for plugin in _plugins()) and time.monotonic() < deadline:
        time.sleep(0.25)
    _omarchy("plugin", "enable", PLUGIN_ID, "--after", TRAY)
    # Both lists are read before either is written, so a tray that can't answer yet keeps its lists as they are.
    pinned, hidden = _tray_list("pinned"), _tray_list("hidden")
    _omarchy("bar", "set", TRAY, "pinned", json.dumps([item for item in pinned if item != TRAY_ITEM]), "--json")
    _omarchy("bar", "set", TRAY, "hidden", json.dumps(sorted({*hidden, TRAY_ITEM})), "--json")


def _mark_shown(marker: Path) -> None:
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


def _enabled() -> bool:
    return any(plugin.get("id") == PLUGIN_ID and plugin.get("enabled") for plugin in _plugins())


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def _same(source: Path, target: Path) -> bool:
    """Whether target holds exactly the files in source."""
    def files(folder: Path) -> set[Path]:
        return {path.relative_to(folder) for path in folder.rglob("*")
                if path.is_file() and "__pycache__" not in path.parts}

    names = files(source)
    return names == files(target) and all(filecmp.cmp(source / name, target / name, shallow=False) for name in names)


def _plugins() -> list[dict]:
    try:
        found = json.loads(_omarchy_shell("listPlugins", quiet=False) or "[]")
    except ValueError:
        return []
    return [plugin for plugin in found if isinstance(plugin, dict)] if isinstance(found, list) else []


def _tray_list(key: str) -> list[str]:
    """One of the tray's lists. Raises when the bar can't say, rather than passing off nothing as an empty list."""
    value = json.loads(_omarchy("bar", "get", TRAY, key) or "[]")
    if not isinstance(value, list):
        raise ValueError(f"The tray's {key} list isn't a list: {value!r}")
    return [item for item in value if isinstance(item, str)]


def _omarchy(*arguments: str) -> str:
    return subprocess.run(["omarchy", *arguments], capture_output=True, text=True, timeout=20, check=True).stdout


def _omarchy_shell(command: str, quiet: bool = True) -> str:
    """Ask Omarchy's shell to do something. Quiet drops its reply, so a command that answers, like listPlugins,
    needs quiet off."""
    return subprocess.run(["omarchy-shell", *(["-q"] if quiet else []), "shell", command], capture_output=True,
                          text=True, timeout=20).stdout


def link_by_hand() -> None:
    """What scripts/install_omarchy_panel.sh does: link this checkout's panel in place of whatever is there."""
    target = plugins_folder() / PLUGIN_ID
    _remove(target)
    place_panel(SOURCE, target, link=True)
    show_in_bar()
    _mark_shown(tray_icon.STATUS_PATH.parent / _SHOWN_MARKER)


if __name__ == "__main__":
    if not on_omarchy():
        print("This desktop isn't Omarchy, so Ghostwriter stays in the tray.")
        sys.exit(0)
    if "--link" in sys.argv[1:]:
        link_by_hand()
        print("Ghostwriter's panel is in the bar, linked to this folder.")
    else:
        set_up()

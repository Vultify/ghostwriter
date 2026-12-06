"""Ghostwriter's launcher entry, so it shows up in the desktop's app launcher with its icon, and a copy of it in the
autostart folder while "Start at login" is on. Both are standard XDG desktop entries: Omarchy's launcher, GNOME, and
KDE all read the same applications folder, and they all start what's in the autostart folder at login.

Run `python -m ghostwriter.linux.shortcuts` from the project folder to add the launcher entry. It also refreshes this
copy's Start at login entry, and leaves one that starts another copy alone. On Omarchy it adds the `ghostwriter`
command and makes Ghostwriter one of the dictation apps in Omarchy's menu (see omarchy_dictation.py)."""

import os
from pathlib import Path

from gi.repository import GLib

from ghostwriter.linux import omarchy_dictation
from ghostwriter.linux.desktop_files import data_home
from ghostwriter import paths
from ghostwriter.paths import ICON_PATH, PROJECT

APP_ID = "io.github.vultify.Ghostwriter"  # also the window's app id, so desktops match the window to its entry
ENTRY_NAME = f"{APP_ID}.desktop"
PYTHON = paths.PYTHON
LOGIN_ARGUMENTS = ["--tray"]  # at login, just the ghost in the bar, no window
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)

_ENTRY = """[Desktop Entry]
Type=Application
Name=Ghostwriter
GenericName=Dictation
Comment=Hold a key, talk, and the text lands where you're typing
Exec={exec}
Icon={icon}
Terminal=false
StartupNotify=false
Categories=Utility;Accessibility;
Keywords=speech;voice;talk;transcribe;whisper;
"""


def applications_folder() -> Path:
    return data_home() / "applications"


def icons_folder() -> Path:
    return data_home() / "icons" / "hicolor"


def autostart_folder() -> Path:
    """Desktops start every entry in this folder when you log in."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart"


def make_launcher_entry(folder: Path | None = None, icons: Path | None = None) -> Path:
    """Add Ghostwriter to the app launcher, with its icon at every size launchers and bars ask for."""
    save_icons(icons or icons_folder())
    return _write_entry((folder or applications_folder()) / ENTRY_NAME, [])


def starts_at_login(folder: Path | None = None) -> bool:
    """On when this copy's entry is in the autostart folder, and no desktop's own settings turned it off there."""
    entry = GLib.KeyFile()
    try:
        entry.load_from_file(str((folder or autostart_folder()) / ENTRY_NAME), GLib.KeyFileFlags.NONE)
    except GLib.Error:  # not there, or not readable as an entry
        return False
    return (_value(entry, "Path") == str(_launch()[1])  # another copy's entry isn't this one's setting
            and _value(entry, "Hidden") != "true"
            and _value(entry, "X-GNOME-Autostart-enabled") != "false")  # GNOME's and KDE's own off switches


def set_start_at_login(on: bool, folder: Path | None = None) -> None:
    path = (folder or autostart_folder()) / ENTRY_NAME
    if on:
        _write_entry(path, LOGIN_ARGUMENTS)
    else:
        path.unlink(missing_ok=True)


def entry_text(command: list[str], folder: Path | None = None) -> str:
    """A launcher entry that runs command, from folder if given."""
    text = _ENTRY.format(exec=_escape(" ".join(_exec_argument(part) for part in command)), icon=APP_ID)
    return text + (f"Path={_escape(str(folder))}\n" if folder else "")


def _write_entry(path: Path, arguments: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Written beside it and swapped in, so a crash mid-write never leaves a broken entry behind.
    draft = path.with_name(path.name + ".new")
    command, folder = _launch()
    draft.write_text(entry_text([*command, *arguments], folder), encoding="utf-8")
    draft.replace(path)
    return path


def _launch() -> tuple[list[str], Path]:
    """How this copy starts later and the folder it starts in: the AppImage file itself, or this copy's Python."""
    if paths.APPIMAGE:
        return [str(paths.APPIMAGE)], paths.APPIMAGE.parent
    return [str(PYTHON), "-m", "ghostwriter"], PROJECT


def save_icons(folder: Path) -> None:
    from PIL import Image

    with Image.open(ICON_PATH) as icon:
        for size in ICON_SIZES:
            target = folder / f"{size}x{size}" / "apps" / f"{APP_ID}.png"
            target.parent.mkdir(parents=True, exist_ok=True)
            picture = icon.ico.getimage((size, size))  # the .ico's own drawing at that size, else its largest
            if picture.size != (size, size):
                picture = picture.resize((size, size), Image.LANCZOS)
            picture.save(target)


def _exec_argument(argument: str) -> str:
    """Quote one argument of an Exec line, so a project folder with spaces or quotes in its path still starts."""
    if argument and not any(character in argument for character in " \t\n\"'\\><~|&;$*?#()`="):
        return argument
    return '"' + "".join("\\" + character if character in '"`$\\' else character for character in argument) + '"'


def _escape(value: str) -> str:
    """Escape a value the way desktop entry files store strings."""
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")


def _value(entry, key: str) -> str | None:
    try:
        return entry.get_string("Desktop Entry", key)
    except GLib.Error:
        return None


if __name__ == "__main__":
    print(f"Added Ghostwriter to the app launcher: {make_launcher_entry()}")
    if starts_at_login():
        set_start_at_login(True)
        print(f"Refreshed start at login: {autostart_folder() / ENTRY_NAME}")
    if Path("/usr/share/omarchy").is_dir():
        for command in omarchy_dictation.add_commands():
            print(f"Added the {command.name} command: {command}")
        if omarchy_dictation.add_menu_row():
            print(f"Added Ghostwriter to Omarchy's dictation apps ({omarchy_dictation.MENU_PLACE}): "
                  f"{omarchy_dictation.menu_path()}")

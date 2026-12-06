"""Moving my files from where an older copy kept them (paths.OLD_USER_DIR) into the folder they live in now
(paths.USER_DIR): out of the program folder on Linux, and out of the one-line install's folder on Windows once the
setup .exe replaces it. It runs at startup, and never over a file that's already there, like one another copy of
Ghostwriter moved first."""

import errno
import shutil
from pathlib import Path

from ghostwriter.paths import OLD_USER_DIR, USER_DIR

# The folder's own names for my files; history.db's journal goes along if a crash left one behind.
MOVED = ("settings.json", "dictionary.txt", "dictionary-dates.json", "history.db", "history.db-journal",
         "startup.json", "lowered-sounds.json", "app-icons", "recordings", "logs")
# The ones that matter if left behind: the old program stays with them, so they aren't stranded. Logs and status
# files left behind don't hold it up.
PERSONAL = ("settings.json", "dictionary.txt", "dictionary-dates.json", "history.db", "history.db-journal",
            "app-icons", "recordings")
_PARTIAL = ".moving"  # a copy to another drive that hasn't finished yet
# Everything the old one-line install (get.ps1 and install.bat) put in its folder, in any version. Anything else in
# there, like a file someone saved there themselves, is left alone. The ghostwriter folder goes last, since it's how
# the folder is recognized (paths.old_user_dir), so a removal cut short is finished on the next start.
ONE_LINE_INSTALL = (".venv", ".python", ".tools", ".whisper-cpp", ".webview", ".github", ".gitattributes", ".gitignore",
                    ".installed", "CHANGELOG.md", "LICENSE", "README.md", "ROADMAP.md", "dictionary.example.txt",
                    "get.ps1", "install.bat", "plans", "requirements.txt", "requirements-dev.txt",
                    "requirements-nvidia.txt", "requirements-windows.lock", "requirements-windows-nvidia.lock",
                    "scripts", "tests", "ghostwriter")


def move_into_place(old: Path | None = OLD_USER_DIR, new: Path = USER_DIR) -> tuple[list[str], list[str]]:
    """Move my files from the program folder into the user folder. Returns the names moved, and the names left
    behind because the user folder already has its own."""
    if old is None or old == new:
        return [], []  # nothing to move from, like a Windows git checkout, which keeps them in its own folder
    new.mkdir(parents=True, exist_ok=True)
    moved, left = [], []
    for name in MOVED:
        if not (old / name).exists():
            continue
        if (new / name).exists():
            left.append(name)
        else:
            _move(old / name, new / name)
            moved.append(name)
    return moved, left


def _move(source: Path, target: Path) -> None:
    try:
        source.rename(target)  # one step on the same drive, so it's never left half done
        return
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
    # To another drive: copied under a temporary name first, so a copy cut short is redone next time instead of
    # passing for the real thing.
    partial = target.with_name(target.name + _PARTIAL)
    _remove(partial)
    if source.is_dir():
        shutil.copytree(source, partial)
    else:
        shutil.copy2(source, partial)
    partial.rename(target)
    _remove(source)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def remove_one_line_install(folder: Path) -> list[str]:
    """Remove the program files the old one-line install left in its folder, once the setup .exe has replaced it and
    my files have moved out, and the folder itself if that empties it. Returns the names it couldn't remove; they're
    tried again on the next start."""
    stuck = []
    for name in ONE_LINE_INSTALL:
        path = folder / name
        if not (path.exists() or path.is_symlink()):
            continue
        if name == "ghostwriter" and stuck:
            stuck.append(name)  # kept, so the folder is still recognized and the rest is tried on the next start
            continue
        try:
            _remove(path)
        except OSError:
            stuck.append(name)
    try:
        folder.rmdir()  # only when nothing else is left in it
    except OSError:
        pass
    return stuck

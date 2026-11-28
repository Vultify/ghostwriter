"""Moving my files out of the program folder on Linux, where they used to live, into the folder they live in now
(paths.USER_DIR). It runs once at startup, and never over a file that's already there, like one another copy of
Ghostwriter moved first."""

import shutil
from pathlib import Path

from ghostwriter.paths import PROJECT, USER_DIR

# The folder's own names for my files; history.db's journal goes along if a crash left one behind.
MOVED = ("settings.json", "dictionary.txt", "dictionary-dates.json", "history.db", "history.db-journal",
         "app-icons", "recordings", "logs")


def move_into_place(old: Path = PROJECT, new: Path = USER_DIR) -> list[str]:
    """Move my files from the program folder into the user folder, and return the names moved."""
    if old == new:
        return []  # Windows keeps them in the program folder
    new.mkdir(parents=True, exist_ok=True)
    moved = []
    for name in MOVED:
        if (old / name).exists() and not (new / name).exists():
            shutil.move(old / name, new / name)
            moved.append(name)
    return moved

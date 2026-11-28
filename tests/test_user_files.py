"""My files moving out of the program folder on Linux, once, without ever replacing one that's already moved."""

import os
import subprocess
import sys
from pathlib import Path

from ghostwriter import paths, user_files


def _old_copy(folder):
    (folder / "settings.json").write_text('{"sound": "chime"}', encoding="utf-8")
    (folder / "dictionary.txt").write_text("Ghostwriter\n", encoding="utf-8")
    (folder / "history.db").write_bytes(b"SQLite format 3\0")
    (folder / "logs").mkdir()
    (folder / "logs" / "ghostwriter.log").write_text("Ready.\n", encoding="utf-8")
    (folder / "app-icons").mkdir()
    (folder / "app-icons" / "Firefox.png").write_bytes(b"png")
    (folder / "ghostwriter").mkdir()  # the program itself stays


def test_my_files_move_into_the_user_folder(tmp_path):
    old, new = tmp_path / "checkout", tmp_path / "share" / "ghostwriter"
    old.mkdir()
    _old_copy(old)
    moved = user_files.move_into_place(old, new)
    assert moved == ["settings.json", "dictionary.txt", "history.db", "app-icons", "logs"]
    assert (new / "settings.json").read_text(encoding="utf-8") == '{"sound": "chime"}'
    assert (new / "logs" / "ghostwriter.log").read_text(encoding="utf-8") == "Ready.\n"
    assert (new / "app-icons" / "Firefox.png").read_bytes() == b"png"
    assert not (old / "settings.json").exists() and (old / "ghostwriter").is_dir()
    assert user_files.move_into_place(old, new) == []  # only once


def test_a_file_already_in_the_user_folder_is_never_replaced(tmp_path):
    old, new = tmp_path / "checkout", tmp_path / "ghostwriter"
    old.mkdir()
    new.mkdir()
    _old_copy(old)
    (new / "dictionary.txt").write_text("Moved first by another copy\n", encoding="utf-8")
    moved = user_files.move_into_place(old, new)
    assert "dictionary.txt" not in moved
    assert (new / "dictionary.txt").read_text(encoding="utf-8") == "Moved first by another copy\n"
    assert (old / "dictionary.txt").exists()  # left where it was, not lost


def test_nothing_moves_when_my_files_already_live_in_the_program_folder(tmp_path):
    _old_copy(tmp_path)
    assert user_files.move_into_place(tmp_path, tmp_path) == []
    assert (tmp_path / "settings.json").exists()


def test_windows_keeps_my_files_in_the_program_folder_and_linux_in_my_data_folder(tmp_path):
    """Read by a fresh Python without the tests' own folder, the way Ghostwriter really runs."""
    environment = {name: value for name, value in os.environ.items() if name != "GHOSTWRITER_USER_DIR"}
    environment["XDG_DATA_HOME"] = str(tmp_path)
    found = subprocess.run([sys.executable, "-c", "from ghostwriter import paths; print(paths.USER_DIR); "
                            "print(paths.SETTINGS_PATH.parent == paths.LOG_DIR.parent == paths.USER_DIR)"],
                           cwd=paths.PROJECT, env=environment, capture_output=True, text=True, check=True)
    user_dir, together = found.stdout.split()
    assert Path(user_dir) == (paths.PROJECT if sys.platform == "win32" else tmp_path / "ghostwriter")
    assert together == "True"


def test_tests_never_touch_my_real_files():
    assert paths.USER_DIR == Path(os.environ["GHOSTWRITER_USER_DIR"])

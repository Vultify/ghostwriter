"""My files moving out of where an older copy kept them, once, without ever replacing one that's already moved."""

import errno
import inspect
import os
import subprocess
import sys
from pathlib import Path

import pytest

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
    moved, left = user_files.move_into_place(old, new)
    assert moved == ["settings.json", "dictionary.txt", "history.db", "app-icons", "logs"] and left == []
    assert (new / "settings.json").read_text(encoding="utf-8") == '{"sound": "chime"}'
    assert (new / "logs" / "ghostwriter.log").read_text(encoding="utf-8") == "Ready.\n"
    assert (new / "app-icons" / "Firefox.png").read_bytes() == b"png"
    assert not (old / "settings.json").exists() and (old / "ghostwriter").is_dir()
    assert user_files.move_into_place(old, new) == ([], [])  # only once


def test_a_file_already_in_the_user_folder_is_never_replaced(tmp_path):
    old, new = tmp_path / "checkout", tmp_path / "ghostwriter"
    old.mkdir()
    new.mkdir()
    _old_copy(old)
    (new / "dictionary.txt").write_text("Moved first by another copy\n", encoding="utf-8")
    moved, left = user_files.move_into_place(old, new)
    assert "dictionary.txt" not in moved and left == ["dictionary.txt"]
    assert (new / "dictionary.txt").read_text(encoding="utf-8") == "Moved first by another copy\n"
    assert (old / "dictionary.txt").exists()  # left where it was, not lost


def test_nothing_moves_when_my_files_already_live_in_the_program_folder(tmp_path):
    _old_copy(tmp_path)
    assert user_files.move_into_place(tmp_path, tmp_path) == ([], [])
    assert (tmp_path / "settings.json").exists()


def test_windows_keeps_my_files_in_the_program_folder_and_linux_in_my_data_folder(tmp_path):
    """Read by a fresh Python without the tests' own folder, the way Ghostwriter really runs."""
    environment = {name: value for name, value in os.environ.items() if name != "GHOSTWRITER_USER_DIR"}
    environment["XDG_DATA_HOME"] = str(tmp_path)
    found = subprocess.run([sys.executable, "-c", "from ghostwriter import paths; print(paths.USER_DIR); "
                            "print(paths.SETTINGS_PATH.parent == paths.LOG_DIR.parent == paths.USER_DIR); "
                            "print(paths.OLD_USER_DIR)"],
                           cwd=paths.PROJECT, env=environment, capture_output=True, text=True, check=True)
    user_dir, together, old_user_dir = found.stdout.splitlines()  # the folder can have a space in its name
    assert Path(user_dir) == (paths.PROJECT if sys.platform == "win32" else tmp_path / "ghostwriter")
    assert together == "True"
    assert old_user_dir == ("None" if sys.platform == "win32" else str(paths.PROJECT))  # only Linux has files to move


def test_tests_never_touch_my_real_files():
    assert paths.USER_DIR == Path(os.environ["GHOSTWRITER_USER_DIR"])


def test_the_tests_folder_never_takes_my_real_files():
    """Programs the tests start, like the real app window, run the move with these defaults. The tests' folder is
    deleted when they finish, so anything moved into it from the program folder would be gone for good."""
    assert paths.OLD_USER_DIR is None
    assert inspect.signature(user_files.move_into_place).parameters["old"].default is None


def test_nothing_moves_without_a_folder_to_move_from(tmp_path):
    assert user_files.move_into_place(None, tmp_path / "ghostwriter") == ([], [])
    assert not (tmp_path / "ghostwriter").exists()


def test_a_move_to_another_drive_cut_short_is_redone_next_time(tmp_path, monkeypatch):
    old, new = tmp_path / "checkout", tmp_path / "ghostwriter"
    old.mkdir()
    _old_copy(old)
    monkeypatch.setattr(Path, "rename", _rename_across_drives(Path.rename))
    copy = user_files.shutil.copytree

    def cut_short(source, target, **options):
        copy(source, target, **options)
        raise OSError("disk full")

    monkeypatch.setattr(user_files.shutil, "copytree", cut_short)
    with pytest.raises(OSError):
        user_files.move_into_place(old, new)
    assert not (new / "app-icons").exists() and (old / "app-icons" / "Firefox.png").exists()
    monkeypatch.setattr(user_files.shutil, "copytree", copy)
    moved, _ = user_files.move_into_place(old, new)
    assert "app-icons" in moved and (new / "app-icons" / "Firefox.png").read_bytes() == b"png"
    assert not (old / "app-icons").exists() and not (new / "app-icons.moving").exists()


def _rename_across_drives(rename):
    """Path.rename as it behaves between two drives: refused, so the move has to copy."""
    def refuse(self, target):
        if Path(target).name.endswith(user_files._PARTIAL) or Path(self).name.endswith(user_files._PARTIAL):
            return rename(self, target)  # the last step happens on the target's own drive
        raise OSError(errno.EXDEV, "Invalid cross-device link")
    return refuse


def test_a_setup_install_keeps_my_files_in_appdata_and_a_git_checkout_in_its_own_folder(tmp_path):
    environ = {"APPDATA": str(tmp_path / "Roaming")}
    assert paths.user_dir("win32", True, environ, tmp_path) == tmp_path / "Roaming" / "Ghostwriter"
    assert paths.user_dir("win32", False, environ, tmp_path) == paths.PROJECT
    tests = {**environ, "GHOSTWRITER_USER_DIR": str(tmp_path / "tests")}
    assert paths.user_dir("win32", True, tests, tmp_path) == tmp_path / "tests"


def test_a_setup_install_takes_my_files_from_the_one_line_install_it_replaces(tmp_path):
    environ = {"APPDATA": str(tmp_path / "Roaming")}
    one_line_install = tmp_path / "Ghostwriter"
    assert paths.old_user_dir("win32", True, environ, tmp_path) is None  # never installed that way
    (one_line_install / "ghostwriter").mkdir(parents=True)
    (one_line_install / "ghostwriter" / "__init__.py").write_text('__version__ = "1.7.0"\n', encoding="utf-8")
    assert paths.old_user_dir("win32", True, environ, tmp_path) == one_line_install
    assert paths.old_user_dir("win32", False, environ, tmp_path) is None  # a git checkout keeps its own
    tests = {**environ, "GHOSTWRITER_USER_DIR": str(tmp_path / "tests")}
    assert paths.old_user_dir("win32", True, tests, tmp_path) is None
    (one_line_install / paths.SETUP_MARKER).write_text("2.0.0", encoding="ascii")  # the setup's own copy is there
    assert paths.old_user_dir("win32", True, environ, tmp_path) is None
    (one_line_install / paths.SETUP_MARKER).unlink()
    (one_line_install / ".git").mkdir()  # someone's own checkout in that folder is left alone
    assert paths.old_user_dir("win32", True, environ, tmp_path) is None


def test_the_old_one_line_install_goes_once_my_files_have_moved(tmp_path):
    folder = tmp_path / "Ghostwriter"
    for name in (".venv/Scripts", ".python", "ghostwriter", "scripts"):
        (folder / name).mkdir(parents=True)
    for name in (".installed", "install.bat", "get.ps1", "README.md", "ghostwriter/__init__.py", ".venv/Scripts/x"):
        (folder / name).write_text("program", encoding="utf-8")
    assert user_files.remove_one_line_install(folder) == []
    assert not folder.exists()


def test_an_old_install_that_wont_all_go_is_still_recognized_for_next_time(tmp_path, monkeypatch):
    """Something holding a file in .venv mustn't leave a gigabyte behind for good: the ghostwriter folder stays, so
    the next start still knows the folder and tries again."""
    folder = tmp_path / "Ghostwriter"
    for name in (".venv", ".python", "ghostwriter"):
        (folder / name).mkdir(parents=True)
    (folder / "ghostwriter" / "__init__.py").write_text("program", encoding="utf-8")
    remove = user_files._remove

    def locked(path):
        if path.name == ".venv":
            raise PermissionError("in use")
        remove(path)

    monkeypatch.setattr(user_files, "_remove", locked)
    assert user_files.remove_one_line_install(folder) == [".venv", "ghostwriter"]
    assert sorted(path.name for path in folder.iterdir()) == [".venv", "ghostwriter"]
    monkeypatch.setattr(user_files, "_remove", remove)
    assert user_files.remove_one_line_install(folder) == []
    assert not folder.exists()


def test_a_setup_install_takes_my_files_from_the_folder_get_ps1_noted(tmp_path):
    """A 1.7.0 copy unzipped somewhere else: get.ps1 writes its folder down, since the new copy can't guess it."""
    environ = {"APPDATA": str(tmp_path / "Roaming")}
    unzipped = tmp_path / "Apps" / "ghostwriter-main"
    (unzipped / "ghostwriter").mkdir(parents=True)
    (unzipped / "ghostwriter" / "__init__.py").write_text('__version__ = "1.7.0"\n', encoding="utf-8")
    note = tmp_path / "Roaming" / "Ghostwriter" / paths.OLD_INSTALL_NOTE
    note.parent.mkdir(parents=True)
    note.write_text("﻿" + str(unzipped) + "\r\n", encoding="utf-8")  # however PowerShell writes it
    assert paths.old_user_dir("win32", True, environ, tmp_path) == unzipped
    assert paths.old_user_dir("win32", False, environ, tmp_path) is None
    (unzipped / ".git").mkdir()  # never someone's own checkout
    assert paths.old_user_dir("win32", True, environ, tmp_path) is None
    note.write_text("ghostwriter-main", encoding="utf-8")  # never a folder relative to wherever it starts
    assert paths.old_user_dir("win32", True, environ, tmp_path) is None


def test_removing_the_old_install_leaves_anything_it_didnt_put_there(tmp_path):
    folder = tmp_path / "Ghostwriter"
    (folder / "ghostwriter").mkdir(parents=True)
    (folder / "install.bat").write_text("program", encoding="utf-8")
    (folder / "my notes.txt").write_text("mine", encoding="utf-8")
    user_files.remove_one_line_install(folder)
    assert [path.name for path in folder.iterdir()] == ["my notes.txt"]

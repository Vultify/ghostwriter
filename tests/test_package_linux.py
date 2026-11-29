"""The files the Arch package puts in the system folders, written with the paths it installs to."""

import os
import sys
from pathlib import Path

import pytest

if sys.platform != "linux":  # skipped here rather than in conftest, so a Linux-only change stays out of shared files
    pytest.skip("Linux only", allow_module_level=True)

from ghostwriter.linux import install, package_files, shortcuts  # noqa: E402
from ghostwriter.paths import PROJECT  # noqa: E402

INSTALL = Path("/opt/ghostwriter-dictation")
PYTHON = INSTALL / "python" / "bin" / "python3"


def test_the_package_command_starts_its_own_python_from_its_own_folder(tmp_path):
    package_files.write(tmp_path, INSTALL, PYTHON)
    command = tmp_path / "usr" / "bin" / "ghostwriter-dictation"
    assert os.access(command, os.X_OK)
    text = command.read_text(encoding="utf-8")
    assert f"cd -- {INSTALL} " in text and f'exec {PYTHON} -m ghostwriter "$@"' in text


def test_omarchys_dictation_commands_start_the_package_by_its_own_name(tmp_path):
    package_files.write(tmp_path, INSTALL, PYTHON)
    for name in ("omarchy-dictation-ghostwriter", "omarchy-install-dictation-ghostwriter"):
        text = (tmp_path / "usr" / "bin" / name).read_text(encoding="utf-8")
        assert "uwsm-app -- ghostwriter-dictation --tray" in text
        assert " ghostwriter --tray" not in text  # the Markdown editor of that name isn't Ghostwriter


def test_the_launcher_entry_and_icons_go_in_the_system_folders(tmp_path):
    package_files.write(tmp_path, INSTALL, PYTHON)
    entry = (tmp_path / "usr" / "share" / "applications" / shortcuts.ENTRY_NAME).read_text(encoding="utf-8")
    assert "Exec=ghostwriter-dictation\n" in entry and "Path=" not in entry
    assert f"Icon={shortcuts.APP_ID}\n" in entry
    for size in shortcuts.ICON_SIZES:
        assert (tmp_path / "usr" / "share" / "icons" / "hicolor" / f"{size}x{size}" / "apps" /
                f"{shortcuts.APP_ID}.png").is_file()


def test_nothing_points_at_the_folder_the_package_was_built_in(tmp_path):
    for path in package_files.write(tmp_path, INSTALL, PYTHON):
        assert str(tmp_path) not in path.read_text(encoding="utf-8"), path


def test_the_package_has_one_name_everywhere():
    pkgbuild = (PROJECT / "packaging" / "arch" / "PKGBUILD").read_text(encoding="utf-8")
    assert f"\npkgname={install.PACKAGE}\n" in pkgbuild
    assert package_files.COMMAND == install.PACKAGE
    assert f'> "$app/{install.PACKAGE_MARKER}"' in pkgbuild

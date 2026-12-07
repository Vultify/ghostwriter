"""Ghostwriter as an AppImage: moving itself into ~/Applications, pointing the launcher entry and Omarchy's commands
at the AppImage file instead of its temporary folder, and updating itself only with a download that matches."""

import hashlib
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

if sys.platform != "linux":
    pytest.skip("the AppImage is Linux only", allow_module_level=True)

from ghostwriter import paths, releases  # noqa: E402
from ghostwriter.linux import appimage, install, omarchy_dictation, shortcuts, tray_icon  # noqa: E402


@pytest.fixture
def downloaded(tmp_path):
    """An AppImage just downloaded into ~/Downloads."""
    file = tmp_path / "Downloads" / "Ghostwriter-x86_64.AppImage"
    file.parent.mkdir()
    file.write_bytes(b"new")
    file.chmod(0o755)
    return file


def test_a_downloaded_appimage_moves_into_applications_over_an_older_copy(downloaded, tmp_path):
    folder = tmp_path / "Applications"
    folder.mkdir()
    (folder / appimage.FILE_NAME).write_bytes(b"old")
    moved = appimage.move_into_place(downloaded, folder)
    assert moved == folder / appimage.FILE_NAME
    assert moved.read_bytes() == b"new" and os.access(moved, os.X_OK)
    assert not downloaded.exists()


def test_one_already_in_applications_stays_put_whatever_its_name(tmp_path):
    folder = tmp_path / "Applications"
    folder.mkdir()
    renamed = folder / "Ghostwriter.AppImage"
    renamed.write_bytes(b"mine")
    assert appimage.move_into_place(renamed, folder) is None
    assert appimage.move_into_place(None, folder) is None  # not an AppImage at all
    assert renamed.exists()


def test_a_folder_it_cant_write_to_leaves_it_running_where_it_is(downloaded, tmp_path, capsys):
    blocked = tmp_path / "blocked"
    blocked.write_text("a file, not a folder")
    assert appimage.move_into_place(downloaded, blocked / "Applications") is None
    assert downloaded.exists() and "couldn't move itself" in capsys.readouterr().err


@pytest.fixture
def as_appimage(monkeypatch, tmp_path):
    """This copy running as ~/Applications/Ghostwriter-x86_64.AppImage."""
    file = tmp_path / "Applications" / appimage.FILE_NAME
    monkeypatch.setattr(paths, "APPIMAGE", file)
    return file


def test_the_launcher_entry_and_start_at_login_run_the_appimage_file(as_appimage, tmp_path):
    entry = shortcuts.make_launcher_entry(tmp_path / "applications", tmp_path / "icons").read_text()
    assert f"Exec={as_appimage}\n" in entry and f"Path={as_appimage.parent}\n" in entry
    shortcuts.set_start_at_login(True, tmp_path / "autostart")
    assert f"Exec={as_appimage} --tray\n" in (tmp_path / "autostart" / shortcuts.ENTRY_NAME).read_text()
    assert shortcuts.starts_at_login(tmp_path / "autostart")


def test_omarchys_commands_start_the_appimage_file_by_the_packages_name(as_appimage, tmp_path):
    added = {path.name for path in omarchy_dictation.add_commands(tmp_path)}
    assert added == {"ghostwriter-dictation", "omarchy-dictation-ghostwriter", "omarchy-install-dictation-ghostwriter"}
    launcher = (tmp_path / "ghostwriter-dictation").read_text()
    assert f"cd -- {as_appimage.parent}" in launcher and f'exec {as_appimage} "$@"' in launcher
    assert "ghostwriter-dictation --tray" in (tmp_path / "omarchy-dictation-ghostwriter").read_text()


def test_the_install_command_and_update_question_are_the_appimages(monkeypatch, as_appimage):
    """Read in a fresh Python, since install.py decides them when it loads."""
    script = ("import os; from pathlib import Path; from ghostwriter import paths; "
              "from ghostwriter.linux import install; print(install.INSTALL_COMMAND); print(install.UPDATE_QUESTION)")
    mount = paths.PROJECT
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True, cwd=mount,
                            env={**os.environ, "APPIMAGE": str(as_appimage), "APPDIR": str(mount)})
    command, question = result.stdout.splitlines()
    assert command.endswith("/releases/latest/download/Ghostwriter-x86_64.AppImage")
    assert question == appimage.UPDATE_QUESTION


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *problem):
        self.close()


def _fake_github(monkeypatch, body: bytes, digest: str | None):
    asset = {"name": appimage.FILE_NAME, "browser_download_url": "https://example.invalid/Ghostwriter-x86_64.AppImage"}
    if digest is not None:
        asset["digest"] = digest
    release = json.dumps({"tag_name": "v9.0.0", "assets": [asset]}).encode()
    monkeypatch.setattr(releases.urllib.request, "urlopen",
                        lambda request, timeout: FakeResponse(release if "api.github" in request.full_url else body))
    monkeypatch.setattr(appimage, "_notify", lambda text: None)


@pytest.mark.parametrize("tray, quits, signal_number", [
    (4321, 4321, appimage.signal.SIGINT),  # from the window or the tray menu: the tray app quits, and the window with it
    (None, "self", appimage.signal.SIGTERM),  # a window open without the tray app ends itself; its GTK loop ignores SIGINT
])
def test_an_update_swaps_in_the_matching_download_then_restarts(monkeypatch, as_appimage, tray, quits, signal_number):
    as_appimage.parent.mkdir(parents=True)
    as_appimage.write_bytes(b"old")
    body = b"the new AppImage"
    _fake_github(monkeypatch, body, "sha256:" + hashlib.sha256(body).hexdigest())
    monkeypatch.setattr(install, "tray_pid", lambda: tray)
    quits = os.getpid() if quits == "self" else quits
    restarted, quit = [], []
    monkeypatch.setattr(appimage, "_restart_after_quitting", lambda file, pid: restarted.append((file, pid)))
    monkeypatch.setattr(appimage.os, "kill", lambda pid, number: quit.append((pid, number)))
    appimage.update(as_appimage)
    assert as_appimage.read_bytes() == body and os.access(as_appimage, os.X_OK)
    assert restarted == [(as_appimage, quits)] and quit == [(quits, signal_number)]
    assert list(as_appimage.parent.iterdir()) == [as_appimage]  # no download left behind


def test_an_update_from_the_window_quits_the_tray_app_and_starts_the_new_one(monkeypatch, as_appimage, tmp_path):
    """The 2.0.0 bug: Update in the window quit only the window, which never quit, so the new version never started."""
    as_appimage.parent.mkdir(parents=True)
    started = tmp_path / "started"
    body = f"#!/bin/sh\necho \"$@\" $(pwd -P) > {started}\n".encode()
    _fake_github(monkeypatch, body, "sha256:" + hashlib.sha256(body).hexdigest())
    monkeypatch.setenv("PATH", "/usr/bin")  # no uwsm-app, so it starts the file directly
    monkeypatch.setattr(tray_icon, "STATUS_PATH", tmp_path / "state" / "status.json")
    tray = subprocess.Popen(["sleep", "30"])  # stands in for the tray app; this test process is the window
    monkeypatch.setattr(install, "tray_pid", lambda: tray.pid)
    try:
        appimage.update(as_appimage)
        assert tray.wait(timeout=5) == -appimage.signal.SIGINT
        for _ in range(50):
            if started.exists():
                break
            time.sleep(0.1)
        assert started.read_text() == f"--tray {Path.home().resolve()}\n"
    finally:
        tray.kill()
        tray.wait()


def test_an_update_still_restarts_when_the_tray_app_quit_meanwhile(monkeypatch, as_appimage):
    as_appimage.parent.mkdir(parents=True)
    body = b"the new AppImage"
    _fake_github(monkeypatch, body, "sha256:" + hashlib.sha256(body).hexdigest())
    monkeypatch.setattr(install, "tray_pid", lambda: 4321)
    restarted = []
    monkeypatch.setattr(appimage, "_restart_after_quitting", lambda file, pid: restarted.append(pid))

    def gone(pid, number):
        raise ProcessLookupError

    monkeypatch.setattr(appimage.os, "kill", gone)
    appimage.update(as_appimage)  # no error shown for an update that worked
    assert restarted == [4321]


@pytest.mark.parametrize("digest", ["sha256:" + "0" * 64, None, "md5:abc"])
def test_an_update_that_doesnt_match_github_s_checksum_is_refused(monkeypatch, as_appimage, digest):
    as_appimage.parent.mkdir(parents=True)
    as_appimage.write_bytes(b"old")
    _fake_github(monkeypatch, b"tampered", digest)
    monkeypatch.setattr(appimage.os, "kill", lambda pid, number: pytest.fail("quit after a refused update"))
    with pytest.raises(RuntimeError):
        appimage.update(as_appimage)
    assert as_appimage.read_bytes() == b"old"
    assert list(as_appimage.parent.iterdir()) == [as_appimage]


def test_the_restart_waits_for_ghostwriter_to_quit_then_starts_the_new_one(monkeypatch, tmp_path):
    started = tmp_path / "started"
    new = tmp_path / appimage.FILE_NAME
    new.write_text(f"#!/bin/sh\necho \"$@\" $(pwd -P) > {started}\n")
    new.chmod(0o755)
    monkeypatch.setenv("PATH", "/usr/bin")  # no uwsm-app, so it starts the file directly
    monkeypatch.setattr(tray_icon, "STATUS_PATH", tmp_path / "state" / "status.json")
    stand_in = subprocess.Popen(["sleep", "30"])
    appimage._restart_after_quitting(new, stand_in.pid)
    assert (tmp_path / "state" / install.STARTING_MARKER).exists()  # Omarchy's keys don't start a copy meanwhile
    time.sleep(0.5)
    assert not started.exists()  # Ghostwriter hasn't quit yet
    stand_in.kill()
    stand_in.wait()
    for _ in range(50):
        if started.exists():
            break
        time.sleep(0.1)
    # from the home folder, never the old copy's AppImage folder, which is gone by then
    assert started.read_text() == f"--tray {Path.home().resolve()}\n"

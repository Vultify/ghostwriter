"""Updating on Linux: the Arch package updates through Omarchy's Update, which closes Ghostwriter first and starts it
again after. The terminal and the commands it runs are stand-ins, so nothing real updates."""

import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

if sys.platform != "linux":  # skipped here rather than in conftest, so a Linux-only change stays out of shared files
    pytest.skip("Linux only", allow_module_level=True)

from ghostwriter.linux import install, tray_icon  # noqa: E402


@pytest.fixture
def package(tmp_path, monkeypatch):
    folder = tmp_path / "opt"
    folder.mkdir()
    (folder / install.PACKAGE_MARKER).write_text("ghostwriter-dictation\n")
    monkeypatch.setattr(tray_icon, "STATUS_PATH", tmp_path / "state" / "status.json")
    return folder


@pytest.fixture
def running_tray(package):
    """A stand-in for the running tray app, started the way Omarchy's adapter recognizes it, with its status file."""
    stand_in = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "-m", "ghostwriter"])
    cmdline = Path(f"/proc/{stand_in.pid}/cmdline")
    for _ in range(50):  # until then it's still pytest's command line, and tray_pid wouldn't recognize it
        if b"-m\0ghostwriter\0" in cmdline.read_bytes():
            break
        time.sleep(0.01)
    tray_icon.STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tray_icon.STATUS_PATH.write_text(json.dumps({"pid": stand_in.pid, "state": "ready"}))
    yield stand_in
    stand_in.kill()
    stand_in.wait()


@pytest.fixture
def stand_ins(tmp_path):
    """Stand-ins for Omarchy's Update and for starting Ghostwriter, which write down what happened."""
    commands = tmp_path / "bin"
    commands.mkdir()
    log = tmp_path / "log"
    marker = tray_icon.STATUS_PATH.parent / install.UPDATING_MARKER

    def update(body: str) -> None:
        (commands / "omarchy-update").write_text(
            f'#!/bin/sh\n[ -e "{marker}" ] && echo "update while marked" >> {log}\n{body}\n')
        (commands / "omarchy-update").chmod(0o755)

    (commands / "setsid").write_text(f'#!/bin/sh\necho "start $*" >> {log}\n')
    (commands / "setsid").chmod(0o755)
    update("exit 0")
    return commands, log, marker, update


def _run(command: str, commands) -> subprocess.CompletedProcess:
    """The update's shell line, run by bash the way Omarchy's terminal runs it."""
    return subprocess.run(["bash", "-c", f"{command}; echo status=$?"], capture_output=True, text=True, timeout=20,
                          env={**os.environ, "PATH": f"{commands}:{os.environ['PATH']}"})


def test_only_the_package_counts_as_one(package, tmp_path):
    assert install.packaged(package)
    assert not install.packaged(tmp_path)


def test_a_copy_that_isnt_the_package_refuses_to_update_itself(tmp_path):
    with pytest.raises(RuntimeError):
        install.start_update(tmp_path)


def test_the_update_opens_in_omarchys_floating_terminal_and_closes_the_tray_app(package, running_tray, monkeypatch):
    started = []
    monkeypatch.setattr(install.subprocess, "Popen", lambda args, **options: started.append(args))
    install.start_update(package)
    terminal, command = started[0]
    assert terminal == "omarchy-launch-floating-terminal-with-presentation"
    assert f"kill -INT {running_tray.pid};" in command


def test_ghostwriter_closes_first_starts_again_after_and_a_failed_update_still_says_so(package, running_tray,
                                                                                         stand_ins):
    commands, log, marker, update = stand_ins
    update("exit 3")
    ran = _run(install.update_command(running_tray.pid), commands)
    running_tray.wait(timeout=5)  # closed, and waited for, before the update began
    assert log.read_text().splitlines() == ["update while marked", "start -f uwsm-app -- ghostwriter-dictation --tray"]
    assert ran.stdout.strip() == "status=3"  # so Omarchy's terminal shows Failed, not Done
    assert not marker.exists()


def test_closing_the_terminal_mid_update_still_starts_ghostwriter_again(package, stand_ins):
    """Like closing the window at the password prompt: the terminal hangs up on the update."""
    commands, log, marker, update = stand_ins
    update("kill -HUP $PPID; sleep 0.2")
    ran = _run(install.update_command(None), commands)
    assert log.read_text().splitlines() == ["update while marked", "start -f uwsm-app -- ghostwriter-dictation --tray"]
    assert ran.returncode == 129 and not marker.exists()


def test_the_package_goes_by_the_version_on_the_aur(monkeypatch):
    monkeypatch.setattr(install, "packaged", lambda folder=None: True)
    answers = iter([{"resultcount": 1, "results": [{"Version": "1.9.0-2"}]}, {"resultcount": 0, "results": []}])
    monkeypatch.setattr(install.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(
        json.dumps(next(answers)).encode()))
    assert install.latest_version(5) == "1.9.0"
    assert install.latest_version(5) == install.__version__  # not on the AUR yet, so nothing newer to install
    monkeypatch.setattr(install, "packaged", lambda folder=None: False)
    assert install.latest_version(5) is None  # GitHub's releases decide for other copies


def test_the_restart_is_marked_as_starting_so_a_dictation_key_starts_no_second_copy(package, stand_ins):
    commands, log, marker, update = stand_ins
    _run(install.update_command(None), commands)
    assert (marker.parent / install.STARTING_MARKER).exists() and not marker.exists()


def test_the_app_window_is_never_taken_for_the_tray_app(package):
    window = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "-m", "ghostwriter.window"])
    try:
        tray_icon.STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tray_icon.STATUS_PATH.write_text(json.dumps({"pid": window.pid, "state": "ready"}))
        assert install.tray_pid() is None
    finally:
        window.kill()
        window.wait()

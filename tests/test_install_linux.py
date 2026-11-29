"""Updating on Linux: the Arch package updates through Omarchy's Update, which closes Ghostwriter first and starts it
again after. The terminal and the commands it runs are stand-ins, so nothing real updates."""

import json
import os
import subprocess
import sys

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
def running_tray(tmp_path):
    """A stand-in for the running tray app, started the way Omarchy's adapter recognizes it, with its status file."""
    stand_in = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "-m", "ghostwriter"])
    tray_icon.STATUS_PATH.parent.mkdir(parents=True)
    tray_icon.STATUS_PATH.write_text(json.dumps({"pid": stand_in.pid, "state": "ready"}))
    yield stand_in
    stand_in.kill()
    stand_in.wait()


def test_only_the_package_counts_as_one(package, tmp_path):
    assert install.packaged(package)
    assert not install.packaged(tmp_path)


def test_a_copy_that_isnt_the_package_refuses_to_update_itself(tmp_path):
    with pytest.raises(RuntimeError):
        install.start_update(tmp_path)


def test_the_update_runs_omarchys_own_update_in_its_floating_terminal(package, running_tray, monkeypatch):
    started = []
    monkeypatch.setattr(install.subprocess, "Popen", lambda args, **options: started.append(args))
    install.start_update(package)
    terminal, command = started[0]
    assert terminal == "omarchy-launch-floating-terminal-with-presentation"
    assert command.startswith(f"kill -INT {running_tray.pid}; omarchy-update;")
    assert "setsid -f uwsm-app -- ghostwriter-dictation --tray" in command


def test_with_nothing_running_the_update_closes_nothing(package, monkeypatch):
    started = []
    monkeypatch.setattr(install.subprocess, "Popen", lambda args, **options: started.append(args))
    install.start_update(package)
    assert started[0][1].startswith("omarchy-update;")


def test_ghostwriter_closes_before_the_update_starts_again_after_and_a_failed_update_still_says_so(
        package, running_tray, monkeypatch, tmp_path):
    """The command run for real by bash, the way Omarchy's terminal runs it, with stand-ins for what it calls."""
    commands = tmp_path / "bin"
    commands.mkdir()
    log = tmp_path / "log"
    for name, body in {"omarchy-update": f"echo update >> {log}; exit 3",
                       "setsid": f'echo "start $*" >> {log}'}.items():
        (commands / name).write_text(f"#!/bin/sh\n{body}\n")
        (commands / name).chmod(0o755)
    started = []
    with monkeypatch.context() as patched:  # Popen is shared, and the run below needs the real one
        patched.setattr(install.subprocess, "Popen", lambda args, **options: started.append(args))
        install.start_update(package)
    ran = subprocess.run(["bash", "-c", f"{started[0][1]}; echo status=$?"], capture_output=True, text=True,
                         env={**os.environ, "PATH": f"{commands}:{os.environ['PATH']}"})
    running_tray.wait(timeout=5)  # closed by the update's first step
    assert log.read_text().splitlines() == ["update", "start -f uwsm-app -- ghostwriter-dictation --tray"]
    assert ran.stdout.strip() == "status=3"  # so Omarchy's terminal shows Failed, not Done

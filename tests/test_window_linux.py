"""The app window on Linux: it starts as its own program, floats on Hyprland at a size that fits the screen, can be
found to close or focus, and its page gets what it needs to look right on Linux."""

import json
import os
import subprocess
import sys
import time

import pytest

from ghostwriter.linux import app_window, desktop, hyprland, shortcuts, volume
from ghostwriter.window import TITLE, Api


def _api(folder):
    return Api(settings_path=folder / "settings.json", dictionary_path=folder / "dictionary.txt",
               history_path=folder / "history.db", startup_path=folder / "startup.json",
               login_folder=folder / "autostart", tier_path=folder / "tier.json")


def test_the_page_lets_the_desktop_draw_the_frame_and_names_the_system(tmp_path):
    state = _api(tmp_path).state()
    assert state["ownFrame"] is False
    assert state["system"] == desktop.NAME and state["appMenu"] == desktop.APP_MENU


def test_settings_recommends_phantom_on_an_nvidia_card_before_the_tray_app_picks(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop, "has_nvidia_card", lambda: True)
    state = _api(tmp_path).state()
    assert (state["recommended"], state["tier"], state["modelSize"]) == ("phantom", "phantom", "1.6 GB")


def test_the_start_at_login_switch_adds_and_removes_the_autostart_entry(tmp_path):
    api = _api(tmp_path)
    assert api.state()["startAtLogin"] is False
    api.set_start_at_login(True)
    assert api.state()["startAtLogin"] is True and (tmp_path / "autostart" / shortcuts.ENTRY_NAME).exists()
    api.set_start_at_login(False)
    assert api.state()["startAtLogin"] is False


def test_the_window_starts_as_its_own_program_with_its_crashes_in_its_log(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(app_window.hyprland, "running", lambda: False)
    monkeypatch.setattr(app_window, "WINDOW_LOG_PATH", tmp_path / "logs" / "window.log")
    monkeypatch.setattr(app_window.subprocess, "Popen", lambda args, **options: started.append((args, options)))
    app_window.open_window()
    args, options = started[0]
    assert args == [sys.executable, "-m", "ghostwriter.window"]
    assert options["cwd"] == app_window.PROJECT and options["start_new_session"]
    assert options["stderr"].name == str(tmp_path / "logs" / "window.log")


def test_on_nvidia_under_wayland_webkit_draws_without_dma_buf_unless_told_otherwise(tmp_path):
    driver = tmp_path / "version"
    wayland = {"WAYLAND_DISPLAY": "wayland-1"}
    named = dict([volume.OWN_SOUNDS_SETTING])  # its sounds are Ghostwriter's, whatever the graphics
    assert app_window.window_environment(wayland, driver) == {**wayland, **named}  # other graphics keep the faster way
    driver.write_text("NVRM version: 615.78.08")
    assert app_window.window_environment(wayland, driver) == {**wayland, **named,
                                                              "WEBKIT_DISABLE_DMABUF_RENDERER": "1"}
    assert app_window.window_environment({}, driver) == named  # X11 sessions don't have the problem
    chosen = {**wayland, "WEBKIT_DISABLE_DMABUF_RENDERER": "0"}
    assert app_window.window_environment(chosen, driver) == {**chosen, **named}
    assert "WEBKIT_DISABLE_DMABUF_RENDERER" not in wayland  # the tray's own environment stays as it was


def test_the_window_still_starts_when_its_log_cant_be_written_and_a_full_log_starts_over(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(app_window.hyprland, "running", lambda: False)
    monkeypatch.setattr(app_window.subprocess, "Popen", lambda args, **options: started.append(options))
    blocked = tmp_path / "a file, not a folder"
    blocked.write_text("")
    monkeypatch.setattr(app_window, "WINDOW_LOG_PATH", blocked / "window.log")
    app_window.open_window()
    assert started[-1]["stderr"] == app_window.subprocess.DEVNULL
    full = tmp_path / "window.log"
    full.write_bytes(b"x" * (app_window._LOG_LIMIT_BYTES + 1))
    monkeypatch.setattr(app_window, "WINDOW_LOG_PATH", full)
    app_window.open_window()
    assert full.stat().st_size == 0


@pytest.mark.skipif(not hyprland.running(), reason="checks the window on Hyprland")
def test_the_real_window_opens_and_stays_open(monkeypatch, tmp_path):
    """The page really shows, which on NVIDIA needs WebKit's DMA-BUF drawing off."""
    def windows():
        return [window for window in json.loads(hyprland.request("j/clients")) if window["class"] == shortcuts.APP_ID]

    def showing():
        ours = app_window._window_processes()
        return bool(ours) and any(window["pid"] in ours for window in windows())

    if windows():
        pytest.skip("a Ghostwriter window is already open")
    monkeypatch.setattr(app_window, "WINDOW_LOG_PATH", tmp_path / "window.log")
    app_window.open_window()
    try:
        for _ in range(100):
            if showing():
                break
            time.sleep(0.1)
        else:
            pytest.fail("the window never showed")
        time.sleep(2)  # a window WebKit can't draw shows for a moment before it ends
        assert showing(), (tmp_path / "window.log").read_text(errors="replace")
    finally:
        app_window.close_window(TITLE)


def test_on_hyprland_it_floats_centered_and_shrinks_to_fit_a_small_screen(monkeypatch):
    sent = []
    screen = {"focused": True, "width": 1366, "height": 768, "scale": 1, "reserved": [0, 24, 0, 0]}

    def request(command):
        sent.append(command)
        return json.dumps([screen]) if command == "j/monitors" else "ok"

    monkeypatch.setattr(app_window.hyprland, "request", request)
    app_window._float_on_hyprland()
    rule = sent[-1]
    assert rule.startswith("eval ") and "float = true, center = true" in rule
    assert "size = { 1286, 664 }" in rule  # the width and height that fit inside the margins and under the bar
    assert '"^io\\\\.github\\\\.vultify\\\\.Ghostwriter$"' in rule
    assert 'title = "^Ghostwriter$"' in rule  # only the main window
    assert 'title = "^(Open|Save) file$" },\n  float = true, center = true, size = { 875, 600 }' in rule  # its dialogs
    assert "set_enabled(false)" in rule  # replaces the last launch's rule instead of piling up


def test_on_a_tiny_screen_it_never_goes_below_the_size_the_page_needs(monkeypatch):
    sent = []
    screen = {"focused": True, "width": 960, "height": 600, "scale": 1, "reserved": [0, 26, 0, 0]}
    monkeypatch.setattr(app_window.hyprland, "request",
                        lambda command: sent.append(command) or (json.dumps([screen]) if command == "j/monitors" else "ok"))
    app_window._float_on_hyprland()
    assert f"size = {{ {app_window.MIN_WIDTH}, {app_window.MIN_HEIGHT} }}" in sent[-1]
    assert "size = { 875, 494 }" in sent[-1]  # the file dialogs, shrunk to fit too


def test_the_float_rule_matches_the_windows_own_title():
    assert app_window.TITLE == TITLE


def test_opening_again_leaves_the_open_windows_rule_alone(monkeypatch):
    floated = []
    monkeypatch.setattr(app_window.hyprland, "running", lambda: True)
    monkeypatch.setattr(app_window, "_float_on_hyprland", lambda: floated.append(True))
    monkeypatch.setattr(app_window.subprocess, "Popen", lambda args, **options: None)
    monkeypatch.setattr(app_window, "_window_processes", lambda: [4242])
    app_window.open_window()
    assert not floated
    monkeypatch.setattr(app_window, "_window_processes", lambda: [])
    app_window.open_window()
    assert floated


def test_closing_finds_a_window_another_start_of_the_same_appimage_opened(monkeypatch, tmp_path):
    """Each start of the AppImage has its own temporary folder, so a window opened by a second start (the launcher,
    while the tray app runs) is still closed when the tray app quits, as it does for an update."""
    appimage = tmp_path / "Applications" / "Ghostwriter-x86_64.AppImage"
    monkeypatch.setattr(app_window, "PROJECT", tmp_path / "mount-of-the-tray-app")
    monkeypatch.setattr(app_window, "APPIMAGE", appimage)
    window = [sys.executable, "-c", "import time; time.sleep(30)", "-m", "ghostwriter.window"]
    same = subprocess.Popen(window, cwd=tmp_path, env={**os.environ, "APPIMAGE": str(appimage)})
    other = subprocess.Popen(window, cwd=tmp_path, env={**os.environ, "APPIMAGE": str(tmp_path / "Other.AppImage")})
    try:
        time.sleep(0.3)
        assert app_window._window_processes() == [same.pid]
        app_window.close_window("Ghostwriter")
        assert same.wait(timeout=5) is not None
        assert other.poll() is None  # another AppImage's window stays open
    finally:
        for process in (same, other):
            process.kill()
            process.wait()


def test_closing_finds_the_window_by_its_command_and_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(app_window, "PROJECT", tmp_path)  # so a real open window is never touched
    stand_in = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "-m", "ghostwriter.window"],
                                cwd=tmp_path)
    elsewhere = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "-m", "ghostwriter.window"])
    try:
        time.sleep(0.3)
        assert app_window._window_processes() == [stand_in.pid]
        app_window.close_window("Ghostwriter")
        assert stand_in.wait(timeout=5) is not None
        assert elsewhere.poll() is None  # another install's window stays open
    finally:
        for process in (stand_in, elsewhere):
            process.kill()
            process.wait()

"""Shared test helpers: a real text box to paste into, fake key presses, and a guard for the user's clipboard."""

from __future__ import annotations

import atexit
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path

import pytest
import sounddevice

# Settings, dictionary, history, and logs go in a throwaway folder, set before Ghostwriter's paths are read, so a test
# run never touches my real files. Programs the tests start get it too.
_USER_DIR = tempfile.mkdtemp(prefix="ghostwriter-tests-")
os.environ["GHOSTWRITER_USER_DIR"] = _USER_DIR
atexit.register(shutil.rmtree, _USER_DIR, ignore_errors=True)

from ghostwriter import models
from ghostwriter.dictionary import DictionaryFile

WINDOWS = sys.platform == "win32"
TEST_DICTIONARY = Path(__file__).resolve().parent / "dictionary.txt"


def _has_device(kind: str) -> bool:
    try:
        sounddevice.query_devices(kind=kind)
        return True
    except (sounddevice.PortAudioError, ValueError):
        return False


# GitHub's test machines have no sound card, so tests that need one skip there instead of failing.
HAS_MIC = _has_device("input")
needs_mic = pytest.mark.skipif(not HAS_MIC, reason="this PC has no microphone")
needs_speakers = pytest.mark.skipif(not _has_device("output"), reason="this PC has no speakers")

if WINDOWS:
    from ghostwriter.windows import win32
    from ghostwriter.windows.clipboard import Clipboard, Snapshot
    from ghostwriter.windows.paster import Paster
    from ghostwriter.windows.win32 import kernel32, user32

    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]

    collect_ignore = ["test_apps_linux.py", "test_desktop_linux.py", "test_hotkey_linux.py", "test_paste_linux.py",
                      "test_tray_linux.py", "test_volume_linux.py", "test_window_linux.py"]
else:
    from ghostwriter.linux import hyprland
    from ghostwriter.linux.clipboard import Clipboard

    # Tests for parts that only exist on Windows so far. Each one joins in once its Linux version lands.
    collect_ignore = [
        "test_clipboard.py", "test_hotkey.py", "test_install_windows.py", "test_paste_and_loop.py",
        "test_settings.py", "test_shortcuts.py", "test_status.py", "test_window.py",
    ]


@pytest.fixture(scope="session", autouse=True)
def keep_users_clipboard():
    """Tests overwrite the clipboard, so put back whatever was on it before the run."""
    if not WINDOWS and not hyprland.running():  # the clipboard tests only run on Hyprland
        yield
        return
    clipboard = Clipboard()
    saved = clipboard.snapshot()
    yield
    if WINDOWS:
        clipboard.restore(saved, user32.GetClipboardSequenceNumber())
    else:
        clipboard.replace(saved)


@pytest.fixture(scope="session")
def transcriber():
    """The strongest tier already on this PC, run by whisper.cpp. Loaded once, and before any test window opens, so
    a window never sits frozen while Whisper loads."""
    from ghostwriter.whisper_cpp import WhisperCpp, model_paths

    tier = next((tier for tier in models.TIERS if models.downloaded(tier.name)), None)
    if not models.whisper_cpp_installed() or tier is None:
        pytest.skip("whisper.cpp or a speech model isn't on this PC")
    model = WhisperCpp(*model_paths(tier.model))
    model.warm_up()
    yield model
    model.close()


def fixed_dictionary() -> DictionaryFile:
    """The fixed word list the tests use, instead of the user's own dictionary.txt."""
    return DictionaryFile(TEST_DICTIONARY, starter=None)


@pytest.fixture
def text_box():
    """A small window with a focused text box, brought to the front so Ctrl+V lands in it."""
    root = _new_tk()
    root.title("Ghostwriter test")
    root.geometry("420x160+80+80")
    root.attributes("-topmost", True)
    box = tk.Text(root)
    box.pack(fill="both", expand=True)
    root.update()
    window = int(root.wm_frame(), 16)
    _bring_to_front(window)
    box.focus_force()
    root.update()
    if user32.GetForegroundWindow() != window:
        root.destroy()
        pytest.skip("Windows would not let the test window come to the front")
    root.test_window = window
    yield root, box
    root.destroy()


if WINDOWS:
    class GuardedPaster(Paster):
        """A Paster that refuses to paste unless the test window is in front, so tests never type into the user's
        apps."""

        def __init__(self, window: int) -> None:
            super().__init__()
            self.window = window

        def paste(self, text: str) -> bool:
            if user32.GetForegroundWindow() != self.window:
                raise RuntimeError("The test window lost focus, so the paste was skipped")
            return super().paste(text)


def _new_tk(attempts: int = 3) -> tk.Tk:
    # Tk now and then fails to read its own startup files on this machine; a retry always works.
    for attempt in range(attempts):
        try:
            return tk.Tk()
        except tk.TclError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.2)


def _bring_to_front(window: int) -> None:
    # Windows only lets the app that owns the front window hand over focus, so borrow its input queue.
    front_thread = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    our_thread = kernel32.GetCurrentThreadId()
    user32.AttachThreadInput(our_thread, front_thread, True)
    user32.SetForegroundWindow(window)
    user32.AttachThreadInput(our_thread, front_thread, False)


def pump_until(root: tk.Tk, done, timeout: float = 15.0) -> None:
    """Keep the test window responsive while the code under test runs on another thread."""
    deadline = time.perf_counter() + timeout
    while not done() and time.perf_counter() < deadline:
        root.update()
        time.sleep(0.01)
    root.update()


def run_in_thread(target) -> threading.Thread:
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    return thread


def press_key(vk: int, release: bool = False) -> None:
    event = win32.INPUT(type=win32.INPUT_KEYBOARD)
    event.ki.wVk = vk
    event.ki.dwFlags = win32.KEYEVENTF_KEYUP if release else 0
    user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(win32.INPUT))


def text_of(snapshot: Snapshot) -> str | None:
    for fmt, data in snapshot:
        if fmt == win32.CF_UNICODETEXT:
            return data.decode("utf-16-le").split("\0", 1)[0]
    return None


def speak_to_wav(text: str, path: Path) -> None:
    """Save a sentence as a WAV, spoken by the built-in Windows voice at 16 kHz, or by espeak-ng on Linux."""
    if not WINDOWS:
        subprocess.run(["espeak-ng", "-w", str(path), text], check=True)
        return
    text = text.replace("'", "''")  # PowerShell's escape for a quote inside a quoted string
    script = (
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono');"
        f"$s.SetOutputToWaveFile('{path}', $f);"
        f"$s.Speak('{text}');"
        "$s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)

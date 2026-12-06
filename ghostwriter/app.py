"""Hold Right Alt, talk, let go: Ghostwriter pastes what you said wherever the cursor is."""

import logging
import os
import queue
import sqlite3
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from enum import Enum
from pathlib import Path
from logging.handlers import RotatingFileHandler

import numpy as np

from ghostwriter import __version__, app_icons, models, sounds, startup, updates, user_files
from ghostwriter.audio import SAMPLE_RATE, read_wav, wav_bytes
from ghostwriter.dictionary import DICTIONARY_PATH, DictionaryFile
from ghostwriter.history import History
from ghostwriter.indicator import Indicator
from ghostwriter.other_sounds import OtherSounds
from ghostwriter.paths import (APPIMAGE, LOG_PATH, OLD_INSTALL_NOTE, RECORDINGS_DIR, SETUP_INSTALL, SPEED_TEST_CLIP,
                               USER_DIR)
from ghostwriter.recorder import Recorder, list_microphones
from ghostwriter.settings import Settings
from ghostwriter.speech import SpeechEngine
from ghostwriter.state import State
from ghostwriter.system import desktop, install
from ghostwriter.system import hotkey as system_hotkey
from ghostwriter.system import paster as system_paster
from ghostwriter.tiers import TierPicker
from ghostwriter.tray import Tray
from ghostwriter.whisper_cpp import PROCESSOR
from ghostwriter.window import close_window, open_window

HOTKEY = system_hotkey.HOTKEYS["Right Alt"]
INSTANCE_NAME = "Ghostwriter"
TRAY_ONLY_FLAG = "--tray"  # start in the tray without opening the window
# With this set, every dictation's audio is also saved in recordings\, for scripts\compare_engines.py.
KEEP_RECORDINGS_VARIABLE = "GHOSTWRITER_KEEP_RECORDINGS"
NO_ENGINE_MESSAGE = (
    "Ghostwriter couldn't find its speech engine. Install Ghostwriter again to get it:\n\n"
    + install.INSTALL_COMMAND
)
TOO_WEAK_MESSAGE = (
    "This PC's graphics couldn't run even Wisp, Ghostwriter's lightest speech model, so Ghostwriter can't dictate "
    "here. Updating your graphics drivers may fix it."
)
DOWNLOAD_MESSAGE = (
    "Downloading the speech model (about {size}). This only happens once and can take a few minutes. "
    "I'll let you know when it's ready."
)
# A later download from a tray-only start, like one after an update: no Ready notice follows it, so none is promised.
DOWNLOAD_AGAIN_MESSAGE = ("Downloading the speech model (about {size}). It can take a few minutes, and dictation "
                          "works once it's done.")
SLOW_MESSAGE = (
    "Ghostwriter couldn't find a graphics card it can use, so it's running on the processor. Each dictation can "
    "take 10 seconds or more. Updating your graphics drivers may fix it."
)
# No keyboard ever sends this key, so with it as the hotkey the real key works normally again.
NO_HOTKEY = 0
# A release sooner than this is a tap, not a hold. A lone tap is thrown away as accidental.
TAP_SECONDS = 0.3
# A second press this soon after a tap locks recording on, hands free.
DOUBLE_TAP_SECONDS = 0.4
# Recording stops on its own after this long, in case lock mode gets left on.
MAX_RECORDING_SECONDS = 15 * 60

log = logging.getLogger("ghostwriter")


class _Key(Enum):
    PRESS = "press"
    RELEASE = "release"
    TIMEOUT = "timeout"
    TOGGLE = "toggle"  # a desktop's own hands-free key, like Omarchy's Alt + Space
    OFF = "off"  # dictation was turned off


class _Mode(Enum):
    IDLE = "idle"
    HOLDING = "holding"  # key down, recording
    TAPPED = "tapped"  # quick release; still recording in case a second press locks it on
    LOCKED = "locked"  # recording hands free until the next press
    RELEASING = "releasing"  # recording handed off; waiting for the key to come back up


class Dictation:
    """Turns hotkey presses into recordings, and recordings into pasted text.

    Hold to talk, or double tap to lock recording on and tap again to stop. Recording runs on
    one thread and transcribing plus pasting on another, so a new press can start recording
    while the last dictation is still being typed out.
    """

    def __init__(
        self,
        transcriber: SpeechEngine,  # or anything else with transcribe(audio, prompt=), like a test stand-in
        recorder: Recorder,
        paster: system_paster.Paster,
        hotkey: int = HOTKEY,
        allow_injected: bool = False,
        on_state: Callable[[State], None] = lambda state: None,
        dictionary: DictionaryFile | None = None,
        history: History | None = None,
    ) -> None:
        self.transcriber = transcriber
        self.recorder = recorder
        self.paster = paster
        self.on_state = on_state
        self.dictionary = dictionary or DictionaryFile()
        self.history = history  # None saves nothing, like when history is turned off
        self.keep_recordings = False
        self.max_recording_seconds = MAX_RECORDING_SECONDS
        self.hands_free = True  # with this off, a double tap is just two ignored taps
        self._key_events: queue.Queue[_Key | None] = queue.Queue()
        self._clips: queue.Queue[np.ndarray | None] = queue.Queue()
        self._mode = _Mode.IDLE
        self._recording_started = 0.0
        self._tapped_at = 0.0
        self._unfinished = 0  # finished recordings not yet typed out
        self._state = State.READY
        self._state_lock = threading.Lock()
        self._hook = system_hotkey.KeyHook(
            hotkey,
            on_press=lambda: self._key_events.put(_Key.PRESS),
            on_release=lambda: self._key_events.put(_Key.RELEASE),
            on_toggle=lambda: self._key_events.put(_Key.TOGGLE),
            allow_injected=allow_injected,
        )

    def start(self) -> None:
        threading.Thread(target=self._handle_key_events, name="Recording", daemon=True).start()
        threading.Thread(target=self._handle_clips, name="Typing", daemon=True).start()
        self._hook.start()

    def stop(self) -> None:
        self._hook.stop()
        self._key_events.put(None)
        self._clips.put(None)

    def set_hotkey(self, key_code: int | None) -> None:
        """Listen for this key, or for none while dictation is off. A recording in progress gets typed out."""
        self._hook.set_key(NO_HOTKEY if key_code is None else key_code)
        if key_code is None:
            self._key_events.put(_Key.OFF)

    def _update_state(self, unfinished_change: int = 0) -> None:
        with self._state_lock:
            self._unfinished += unfinished_change
            if self._mode in (_Mode.HOLDING, _Mode.TAPPED):
                state = State.LISTENING
            elif self._mode is _Mode.LOCKED:
                state = State.LOCKED
            else:
                state = State.WORKING if self._unfinished else State.READY
            if state is not self._state:
                self._state = state
                self.on_state(state)

    def _handle_key_events(self) -> None:
        while True:
            try:
                key = self._key_events.get(timeout=self._seconds_until_timeout())
            except queue.Empty:
                key = _Key.TIMEOUT
            if key is None:
                return
            try:
                self._on_key(key)
            except Exception:
                self._set_mode(_Mode.IDLE)
                log.exception("Recording failed")

    def _seconds_until_timeout(self) -> float | None:
        """How long to wait for a key before acting on our own, or None to wait as long as it takes."""
        now = time.perf_counter()
        if self._mode is _Mode.TAPPED:
            return max(0.0, self._tapped_at + DOUBLE_TAP_SECONDS - now)
        if self._mode in (_Mode.HOLDING, _Mode.LOCKED):
            return max(0.0, self._recording_started + self.max_recording_seconds - now)
        return None

    def _on_key(self, key: _Key) -> None:
        mode = self._mode
        if key is _Key.PRESS:
            if mode is _Mode.IDLE:
                self._start_recording()
            elif mode is _Mode.TAPPED:
                self._set_mode(_Mode.LOCKED)
                log.info("Locked on, hands free. Tap the hotkey to stop.")
            elif mode is _Mode.LOCKED:
                self._finish_recording(then=_Mode.RELEASING)
        elif key is _Key.RELEASE:
            if mode is _Mode.HOLDING:
                if time.perf_counter() - self._recording_started >= TAP_SECONDS:
                    self._finish_recording(then=_Mode.IDLE)
                elif not self.hands_free:
                    self._discard_recording()
                else:
                    self._tapped_at = time.perf_counter()
                    self._set_mode(_Mode.TAPPED)
            elif mode is _Mode.RELEASING:
                self._set_mode(_Mode.IDLE)
        elif key is _Key.TOGGLE:
            # Starts hands free, stops it, or locks on a hold in progress, like a double tap would.
            if mode in (_Mode.IDLE, _Mode.RELEASING):
                self._start_recording(_Mode.LOCKED)
            elif mode in (_Mode.HOLDING, _Mode.TAPPED):
                self._set_mode(_Mode.LOCKED)
            else:
                self._finish_recording(then=_Mode.IDLE)
            if self._mode is _Mode.LOCKED:
                log.info("Locked on, hands free. Press the hands-free key again to stop.")
        elif key is _Key.OFF:
            if mode in (_Mode.HOLDING, _Mode.LOCKED):
                self._finish_recording(then=_Mode.IDLE)
            elif mode is _Mode.TAPPED:
                self._discard_recording()
            elif mode is _Mode.RELEASING:
                self._set_mode(_Mode.IDLE)
        elif mode is _Mode.TAPPED:
            self._discard_recording()
        elif mode in (_Mode.HOLDING, _Mode.LOCKED):
            log.info("Recording hit the %d minute limit", self.max_recording_seconds // 60)
            self._finish_recording(then=_Mode.RELEASING if mode is _Mode.HOLDING else _Mode.IDLE)

    def _set_mode(self, mode: _Mode) -> None:
        self._mode = mode
        self._update_state()

    def _start_recording(self, mode: _Mode = _Mode.HOLDING) -> None:
        self.recorder.start()
        self._recording_started = time.perf_counter()
        self._set_mode(mode)
        log.info("Listening (mic opened in %.0f ms)", self.recorder.open_ms)

    def _finish_recording(self, then: _Mode) -> None:
        self._mode = then
        self._update_state(+1)  # show "typing" right away while the mic records its short tail
        self._clips.put(self.recorder.stop())

    def _discard_recording(self) -> None:
        self._set_mode(_Mode.IDLE)
        self.recorder.stop()
        log.info("Tap too short, ignored")

    def _handle_clips(self) -> None:
        while (audio := self._clips.get()) is not None:
            try:
                self._type_out(audio)
            except Exception:
                log.exception("Dictation failed")
            finally:
                self._update_state(-1)

    def _type_out(self, audio: np.ndarray) -> None:
        if self.keep_recordings:
            RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
            (RECORDINGS_DIR / f"{datetime.now():%Y-%m-%d %H-%M-%S}.wav").write_bytes(wav_bytes(audio))
        dictionary = self.dictionary.current()
        started = time.perf_counter()
        text = dictionary.apply(self.transcriber.transcribe(audio, prompt=dictionary.prompt))
        elapsed = time.perf_counter() - started
        if not text:
            log.info("Heard nothing")
            return
        seconds = len(audio) / SAMPLE_RATE
        program = system_paster.foreground_app()
        # Only the length goes in the log: the words themselves stay in History, which can be turned off or cleared.
        log.info("%.1fs of audio, transcribed in %.2fs, pasting %d words into %s",
                 seconds, elapsed, len(text.split()), program.name if program else "an unknown app")
        try:
            # The trailing space keeps back to back dictations from running together.
            if not self.paster.paste(text + " "):
                log.info("Clipboard changed during the paste, so it was left as is")
        finally:
            # Saved even when the paste fails, so the words can still be copied from History.
            if history := self.history:
                self._save(history, text, program, seconds)

    @staticmethod
    def _save(history: History, text: str, program: system_paster.App | None, seconds: float) -> None:
        name = system_paster.app_name(program)
        app_icons.remember(name, program)  # first, so the window never sees the dictation before its app's icon
        try:
            history.add(text, name, seconds)
        except sqlite3.Error:
            log.exception("Couldn't save the dictation to history")


class StatusDisplay:
    """Shows each state change in the tray and the listening pill, with a sound when listening starts and stops,
    and turns other apps' sound down while listening."""

    def __init__(self, tray: Tray, indicator: Indicator, settings: Settings, other_sounds: OtherSounds) -> None:
        self.tray = tray
        self.indicator = indicator
        self.settings = settings
        self.other_sounds = other_sounds
        self._state = State.READY

    def __call__(self, state: State) -> None:
        # Locking on plays the start sound a second time, so a double tap is heard as two blips.
        if self.settings.sounds:
            if state.is_recording:
                sounds.play_start(self.settings.sound)
            elif self._state.is_recording:
                sounds.play_stop(self.settings.sound)
        if state.is_recording and self.settings.other_sounds < 100:
            self.other_sounds.lower(self.settings.other_sounds / 100)
        elif not state.is_recording and self._state.is_recording:
            self.other_sounds.restore()  # even if they're set to keep playing now, in case that changed mid dictation
        self._state = state
        self.tray.set_state(state)
        self.indicator.show(state if state is not State.READY and self.settings.pill else None)


def main() -> None:
    if APPIMAGE:  # an AppImage run from anywhere else moves into ~/Applications first, and starts again from there
        from ghostwriter.linux import appimage
        if moved_to := appimage.move_into_place():
            appimage.restart_from(moved_to)
    claimed = claim_single_instance()
    # Only the copy that runs moves my files, and before its log opens in their new folder.
    moved, left, error = _move_user_files() if claimed else ([], [], None)
    _set_up_logging()
    _log_move(moved, left, error)
    # With personal files left behind (the new folder already had its own), the old program stays, so they aren't
    # stranded in a folder nothing can open.
    if (claimed and SETUP_INSTALL and user_files.OLD_USER_DIR and not error
            and not set(left) & set(user_files.PERSONAL)):
        # Its own thread, since a gigabyte of small files takes a while to delete.
        threading.Thread(target=_remove_one_line_install, args=(user_files.OLD_USER_DIR,), name="Old install",
                         daemon=True).start()
    if not claimed:
        window = open_window()  # starting it again, like from the Start menu, just opens the window
        if APPIMAGE and window:
            window.wait()  # the window runs from this copy's AppImage folder, which goes away when this copy ends
        return
    try:
        _run()
    except Exception as error:
        log.exception("Ghostwriter stopped because of an error")
        desktop.show_error(f"Ghostwriter stopped because of an error:\n\n{error}\n\nDetails are in {LOG_PATH}")


def _run() -> None:
    desktop.prepare()
    if not models.whisper_cpp_installed():
        log.error("whisper.cpp isn't installed")
        desktop.show_error(NO_ENGINE_MESSAGE)
        return
    settings = Settings.load()
    quitting = threading.Event()
    files = {"Edit dictionary": DICTIONARY_PATH}
    if sys.platform == "win32":  # on Linux the log is only in the app window
        files["Open log"] = LOG_PATH
    tray = Tray(settings, list_microphones(), on_quit=quitting.set, files=files,
                on_check_updates=lambda: threading.Thread(target=check_for_updates, args=(tray,), daemon=True).start(),
                on_open=open_window)
    tray.start()  # the ghost shows up right away while Whisper loads
    picker = TierPicker()
    tier = settings.tier if settings.tier != models.AUTO else picker.start(desktop.has_nvidia_card())
    # The first run is a new install's first download. Any later tier's first download is a switch.
    first_run = not models.used_before()
    last_device = startup.read().get("device")  # from the last run, before this run's status replaces it
    # Written before the window opens, so on the first run it opens on the welcome and shows the download.
    startup.write(model="loading" if models.downloaded(tier) else "downloading", tier=tier, first_run=first_run)
    show_window = TRAY_ONLY_FLAG not in sys.argv
    if show_window:
        open_window()
    if not models.downloaded(tier):
        log.info("Downloading %s's speech model", models.tier(tier).label)
        if not show_window:  # like a model downloaded again after an update, with no window to show it in
            message = DOWNLOAD_MESSAGE if first_run else DOWNLOAD_AGAIN_MESSAGE
            tray.notify(message.format(size=models.tier(tier).size))

    speech = SpeechEngine()
    tier = _load_first_tier(speech, tier, first_run, picker if settings.tier == models.AUTO else None)
    recorder = Recorder(microphone=settings.microphone)
    dictionary = DictionaryFile()
    dictionary.current()
    history = History()
    indicator = Indicator(level=lambda: recorder.level)
    other_sounds = OtherSounds()
    dictation = Dictation(
        speech, recorder, system_paster.Paster(), hotkey=settings.hotkey_code,
        on_state=StatusDisplay(tray, indicator, settings, other_sounds), dictionary=dictionary,
    )

    applying = threading.Lock()  # the tray menu and the main loop can both apply settings

    def apply_settings() -> None:
        with applying:
            _apply_settings()

    def _apply_settings() -> None:
        dictation.set_hotkey(settings.hotkey_code if tray.dictation_on else None)
        dictation.hands_free = settings.hands_free
        dictation.max_recording_seconds = settings.hands_free_minutes * 60
        dictation.history = history if settings.history else None
        recorder.microphone = settings.microphone
        if settings.tier != tier_setting[0]:  # only a real change, so an automatic step in progress isn't undone
            tier_setting[0] = settings.tier
            if settings.tier == models.AUTO:
                speech.switch_to(picker.picked or speech.name)
                if not picker.settled:
                    check_tier()
            else:
                speech.switch_to(settings.tier)
        tray.refresh()
        log.info("Settings: dictation %s, hotkey %s, mic %s, sounds %s, pill %s, other sounds %s, hands free %s, "
                 "history %s, speech model %s", "on" if tray.dictation_on else "off", settings.hotkey,
                 settings.microphone or f"{desktop.NAME} default",
                 settings.sound if settings.sounds else "off", "on" if settings.pill else "off",
                 {100: "keep playing", 0: "muted"}.get(settings.other_sounds, f"at {settings.other_sounds}%"),
                 f"on, up to {settings.hands_free_minutes} min" if settings.hands_free else "off",
                 "on" if settings.history else "off", settings.tier)

    tier_setting = [settings.tier]  # the tier setting last applied
    check_tier = _automatic_tiers(speech, picker, lambda: settings.tier == models.AUTO, tray)
    dictation.keep_recordings = KEEP_RECORDINGS_VARIABLE in os.environ
    if dictation.keep_recordings:
        log.info("Saving every dictation's audio in %s", RECORDINGS_DIR)
    tray.on_change = apply_settings
    apply_settings()
    indicator.start()
    if sys.platform == "linux":
        # Its panel in Omarchy's bar and its row in Omarchy's menu, in the background. Before the hotkey, which on a
        # new install can't work until Ghostwriter is picked from that row.
        from ghostwriter.linux import appimage, omarchy_setup

        def set_up() -> None:
            if APPIMAGE:
                appimage.set_up()  # first, since Omarchy's menu row only shows once its commands are there
            omarchy_setup.set_up()

        threading.Thread(target=set_up, name="Omarchy setup", daemon=True).start()
    dictation.start()
    tray.set_state(State.READY)
    startup.write(model="ready", tier=speech.name, device=speech.device)
    if settings.tier == models.AUTO:
        picker.ready(speech.name, speech.device)
        if not picker.settled:
            check_tier()
    log.info("Ready. Hold %s to talk, or double tap it for hands free.", settings.hotkey)
    notice = ready_notice(settings.hotkey, first_run, speech.device, last_device, system_hotkey.start_notice())
    if notice:
        tray.notify(notice)
    desktop_keys = system_hotkey.desktop_keys()
    try:
        while not quitting.wait(0.5):
            if settings.reload_if_changed():  # saved by the app window
                apply_settings()
            elif (keys := system_hotkey.desktop_keys()) != desktop_keys:  # picked or unpicked in the desktop's menu
                desktop_keys = keys
                tray.refresh()
    except KeyboardInterrupt:
        pass
    finally:
        close_window()
        dictation.stop()
        other_sounds.close()  # after dictation stops, so nothing lowers them again
        speech.close()
        indicator.stop()
        tray.stop()
        log.info("Stopped.")


def _load_first_tier(speech: SpeechEngine, tier: str, first_run: bool, picker: TierPicker | None) -> str:
    """Load a tier at startup, falling back a tier at a time when one fails. picker is there when Ghostwriter picks
    the tier itself, and remembers the failure so that tier isn't tried again on these graphics."""
    while True:
        log.info("Loading %s...", models.tier(tier).label)
        try:
            speech.load(tier, first_run)
            return tier
        except Exception:
            log.exception("Couldn't load %s", models.tier(tier).label)
            fallback = picker.failed(tier) if picker else models.lower(tier)
            if fallback is None:
                startup.write(model="failed", tier=tier, first_run=first_run)
                raise RuntimeError(TOO_WEAK_MESSAGE) from None
            tier = fallback


def _automatic_tiers(speech: SpeechEngine, picker: TierPicker, automatic: Callable[[], bool],
                     tray: Tray) -> Callable[[], None]:
    """Moves between tiers in the background while the tier setting is auto: times the tier in use on the bundled
    clip and steps up or down as tiers.py decides, again after each step, until it settles. Returns what starts a
    check."""
    clip = read_wav(SPEED_TEST_CLIP)
    checking = threading.Lock()

    def check() -> None:
        if not automatic() or speech.switching or not checking.acquire(blocking=False):
            return
        try:
            try:
                tier, seconds = speech.time_clip(clip)
            except Exception:  # the graphics couldn't run it after all
                log.exception("%s failed the speed test", models.tier(speech.name).label)
                step = picker.failed(speech.name)
                if step is None:
                    tray.notify(TOO_WEAK_MESSAGE)
            else:
                step = picker.timed(tier, seconds)
        finally:
            checking.release()  # before switching, since the switch's own check can start as soon as it ends
        if step:
            speech.switch_to(step)

    def start_check() -> None:
        threading.Thread(target=check, name="Tier check", daemon=True).start()

    def switched(tier: str, worked: bool) -> None:
        if not automatic():
            return
        if worked:
            picker.ready(tier, speech.device)
        else:
            picker.failed(tier)
        if not picker.settled:
            start_check()

    speech.on_switched = switched
    return start_check


def ready_notice(hotkey: str, first_run: bool, device: str, last_device: str | None,
                 hotkey_notice: str | None = None) -> str | None:
    """What to pop up once Whisper is ready: a welcome after the first download, or the hotkey's own notice while it
    can't work yet, and a warning the first time Ghostwriter has to run on the processor. It's one notification
    because a second would replace the first."""
    notices = []
    if hotkey_notice:
        notices.append(hotkey_notice)
    elif first_run:
        notices.append(f"Ready! Hold {hotkey} to talk, or double tap it for hands free.")
    if device == PROCESSOR and last_device != PROCESSOR:
        notices.append(SLOW_MESSAGE)
    return " ".join(notices) or None


def check_for_updates(tray: Tray) -> None:
    """Ask GitHub for the latest release and offer to install it. Runs on its own thread, since it goes online."""
    if updates.is_git_checkout():
        tray.notify("This copy of Ghostwriter is a git checkout, so update it with git pull instead.")
        return
    try:
        latest = updates.latest_version()
    except Exception as error:
        log.warning("Couldn't check for updates: %s", error)
        tray.notify("Couldn't check for updates. Check your internet connection and try again.")
        return
    if not updates.is_newer(latest):
        tray.notify(f"You're up to date (version {__version__}).")
        return
    question = f"Ghostwriter {latest} is available (you have {__version__}).\n\n{install.UPDATE_QUESTION}"
    if desktop.ask_yes_no(question):
        log.info("Updating to %s", latest)
        # The setup downloads before anything shows. The AppImage, and get.ps1 for a copy the setup didn't install,
        # say so themselves.
        if sys.platform == "win32" and SETUP_INSTALL:
            tray.notify("Downloading the new version of Ghostwriter. It starts again when it's done.")
        try:
            updates.start_update()
        except Exception as error:
            log.exception("Couldn't start the update")
            tray.notify(f"Couldn't start the update: {error}")


def _move_user_files() -> tuple[list[str], list[str], OSError | None]:
    try:
        return *user_files.move_into_place(), None
    except OSError as error:  # Ghostwriter still starts, on whatever made it across
        return [], [], error


def _log_move(moved: list[str], left: list[str], error: OSError | None) -> None:
    if moved:
        log.info("Moved %s into %s", ", ".join(moved), USER_DIR)
    if left:
        log.warning("Left %s in %s, since %s already has its own", ", ".join(left), user_files.OLD_USER_DIR, USER_DIR)
    if error:
        log.error("Couldn't move my files into %s: %s", USER_DIR, error)


def _remove_one_line_install(folder: Path) -> None:
    if stuck := user_files.remove_one_line_install(folder):
        log.warning("Couldn't remove %s from the old install in %s yet", ", ".join(stuck), folder)
    else:
        log.info("Removed the old install's program files from %s", folder)
        (USER_DIR / OLD_INSTALL_NOTE).unlink(missing_ok=True)  # get.ps1's note of where it was, done with now


def claim_single_instance(name: str = INSTANCE_NAME) -> bool:
    """Return False if another copy of Ghostwriter is already running."""
    return desktop.claim_single_instance(name)


def _set_up_logging() -> None:
    """Log to logs/ghostwriter.log, and to the terminal too when there is one."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding="utf-8")]
    if sys.stderr is None:
        # Started with no terminal: give libraries that print progress (like the model download) somewhere to write.
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    else:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s  %(message)s", datefmt="%Y-%m-%d %H:%M:%S",
                        handlers=handlers)
    log.setLevel(logging.INFO)


"""The speech model Ghostwriter dictates with: one of the tiers in models.py, run by whisper.cpp on the graphics card.

Settings (or the automatic pick in tiers.py) can switch tiers while Ghostwriter runs. The new one loads in the
background while the old one keeps working, so dictation never stops, and startup.json keeps the app window up to
date on the download.
"""

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ghostwriter import models, startup, whisper_cpp
from ghostwriter.models import DownloadProgress
from ghostwriter.paths import STARTUP_PATH
from ghostwriter.whisper_cpp import WhisperCpp

log = logging.getLogger("ghostwriter")


class SpeechEngine:
    def __init__(self, status_path: Path = STARTUP_PATH) -> None:
        self.status_path = status_path  # startup.json, where the window follows a switch
        self.name = ""  # the tier dictating now
        # Called with a tier and whether switching to it worked, once a switch in the background ends.
        self.on_switched: Callable[[str, bool], None] | None = None
        self._engine: WhisperCpp | None = None
        self._wanted = ""
        self._failed = ""  # a tier that couldn't load isn't retried until it's picked again
        self._switching = False
        self._lock = threading.Lock()  # guards the switch bookkeeping
        self._in_use = threading.Lock()  # held while transcribing, so a model is never closed mid dictation

    @property
    def device(self) -> str:
        """The graphics whisper.cpp runs on."""
        return getattr(self._engine, "device", "")

    @property
    def switching(self) -> bool:
        return self._switching

    def load(self, tier: str, first_run: bool = False) -> None:
        """Load a tier and wait until it's ready, for startup."""
        self._engine = load_tier(tier, first_run, self.status_path)
        self.name = self._wanted = tier
        self._failed = ""

    def transcribe(self, audio: np.ndarray, prompt: str | None = None) -> str:
        with self._in_use:
            return self._engine.transcribe(audio, prompt=prompt)

    def time_clip(self, audio: np.ndarray, passes: int = 2) -> tuple[str, float]:
        """How long the tier in use takes to hear a clip, the fastest of a few passes, for picking a tier. Returns
        the tier timed with its time."""
        times = []
        for _ in range(passes):
            with self._in_use:  # one pass at a time, so a real dictation never waits long
                tier = self.name
                started = time.perf_counter()
                self._engine.transcribe(audio, skip_silence=False)
                times.append(time.perf_counter() - started)
        return tier, min(times)

    def switch_to(self, tier: str) -> None:
        """Start using another tier. It loads in the background; asking for the running one does nothing."""
        with self._lock:
            if tier == self._failed:
                return  # asked again with nothing else picked in between, like by another settings change
            self._failed = ""  # any other pick means a later pick of the failed tier is a real retry
            self._wanted = tier
            if tier == self.name or self._switching:
                return
            self._switching = True
        threading.Thread(target=self._switch, name="Tier switch", daemon=True).start()

    def close(self) -> None:
        """Close the model for quitting. whisper.cpp stops at once, even mid dictation."""
        if self._engine:
            self._engine.interrupt()
        waited = self._in_use.acquire(timeout=5)
        try:
            if self._engine:
                self._engine.close()
        finally:
            if waited:
                self._in_use.release()

    def _switch(self) -> None:
        while True:
            with self._lock:
                tier = self._wanted
                if tier == self.name:
                    self._switching = False
                    return
            log.info("Switching to %s", models.tier(tier).label)
            try:
                new = load_tier(tier, path=self.status_path, running=self.name)
            except Exception:
                log.exception("Couldn't switch to %s", models.tier(tier).label)
                startup.write(self.status_path, model="failed", tier=tier, running=self.name, device=self.device)
                with self._lock:
                    picked_another = self._wanted != tier  # while it loaded, which still gets its turn
                    if not picked_another:
                        self._failed = tier  # with another pick made since, picking it again is a real retry
                        self._switching = False
                if self.on_switched:
                    self.on_switched(tier, False)
                if picked_another:
                    continue
                return
            with self._in_use:
                old, self._engine, self.name = self._engine, new, tier
            old.close()
            startup.write(self.status_path, model="ready", tier=tier, device=self.device)
            log.info("Now dictating with %s", models.tier(tier).label)
            with self._lock:
                done = self._wanted == tier
                if done:
                    self._switching = False
            if done:
                if self.on_switched:
                    self.on_switched(tier, True)
                return


def load_tier(tier: str, first_run: bool = False, path: Path = STARTUP_PATH, running: str = "") -> WhisperCpp:
    """Download the tier's model if needed, load it onto the graphics card, and warm it up. While switching, running
    names the tier that keeps dictating meanwhile, so the window doesn't say Ghostwriter isn't ready."""
    status = {"tier": tier, "first_run": first_run}
    if running:
        status["running"] = running
    startup.write(path, model="loading" if models.downloaded(tier) else "downloading", **status)
    report = _download_reporter(status, path)
    model, vad = whisper_cpp.model_paths(models.tier(tier).model, report)
    startup.write(path, model="loading", **status)
    loaded = WhisperCpp(model, vad)
    try:
        loaded.warm_up()
    except Exception:
        loaded.close()
        raise
    return loaded


def _download_reporter(status: dict, path: Path = STARTUP_PATH, every: float = 0.25) -> DownloadProgress:
    """Save a model download's progress for the window, a few times a second at most."""
    lock = threading.Lock()
    last = float("-inf")

    def report(done: int, total: int) -> None:
        nonlocal last
        with lock:  # the download reports from several threads
            if time.perf_counter() - last >= every or done >= total:
                last = time.perf_counter()
                startup.write(path, model="downloading", done=done, total=total, **status)

    return report

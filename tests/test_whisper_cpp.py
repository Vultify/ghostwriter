"""whisper.cpp, the speech engine on every graphics card: picking the graphics, transcribing, closing with
Ghostwriter, and switching tiers while Ghostwriter runs."""

import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from conftest import fixed_dictionary, speak_to_wav

from ghostwriter import models, speech, startup
from ghostwriter.audio import read_wav
from ghostwriter.paths import PROJECT
from ghostwriter.speech import SpeechEngine
from ghostwriter.whisper_cpp import PROCESSOR, WhisperCpp, model_paths, pick_device

NVIDIA = "ggml_vulkan: {} = NVIDIA GeForce RTX 4090 (NVIDIA) | uma: 0 | fp16: 1 | warp size: 32"
INTEL = "ggml_vulkan: {} = Intel(R) UHD Graphics 770 (Intel Corporation) | uma: 1 | fp16: 1 | warp size: 32"
# Spirit is the tier these use: big enough to hear the test sentence right, and quicker to load than Phantom.
needs_whisper_cpp = pytest.mark.skipif(not (models.whisper_cpp_installed() and models.downloaded(models.SPIRIT.name)),
                                       reason="whisper.cpp or Spirit's model isn't on this PC")


def test_a_real_graphics_card_wins_over_a_built_in_chip():
    log = "ggml_vulkan: Found 2 Vulkan devices:\n" + INTEL.format(0) + "\n" + NVIDIA.format(1)
    assert pick_device(log) == (1, "NVIDIA GeForce RTX 4090")
    assert pick_device(NVIDIA.format(0) + "\n" + INTEL.format(1)) == (0, "NVIDIA GeForce RTX 4090")
    assert pick_device(INTEL.format(0)) == (0, "Intel(R) UHD Graphics 770")
    assert pick_device("whisper_backend_init_gpu: no GPU found") is None


def test_the_tiers_go_from_the_full_model_down_to_a_small_one():
    assert [tier.model for tier in models.TIERS] == [
        "ggml-large-v3-turbo.bin", "ggml-large-v3-turbo-q5_0.bin", "ggml-base.en.bin"]
    assert [tier.size for tier in models.TIERS] == ["1.6 GB", "0.6 GB", "0.15 GB"]
    assert models.lower("phantom") == "spirit" and models.lower("wisp") is None
    assert models.higher("wisp") == "spirit" and models.higher("phantom") is None
    assert models.TIER_SETTINGS == ("auto", "phantom", "spirit", "wisp")


@pytest.fixture(scope="module")
def spoken():
    clip = Path(tempfile.gettempdir()) / "ghostwriter_whisper_cpp_test.wav"
    speak_to_wav("Deploy the my sequel backup tonight and send the link to Brightwater Detailing.", clip)
    audio = read_wav(clip)
    clip.unlink(missing_ok=True)
    return audio


@needs_whisper_cpp
def test_whisper_cpp_transcribes_with_the_word_list_and_closes(spoken):
    engine = WhisperCpp(*model_paths(models.SPIRIT.model))
    try:
        dictionary = fixed_dictionary().current()
        engine.warm_up()
        text = dictionary.apply(engine.transcribe(spoken, prompt=dictionary.prompt))
        server = engine._server
        with pytest.raises(urllib.error.HTTPError):  # anything not using the secret path gets nothing
            urllib.request.urlopen(f"http://127.0.0.1:{engine._port}/load", data=b"", timeout=5)
    finally:
        engine.close()
    assert text == "Deploy the MySQL backup tonight and send the link to Brightwater Detailing."
    assert engine.device != "the processor"
    assert server.poll() is not None


@needs_whisper_cpp
def test_warming_up_runs_the_model_and_the_silence_detector(monkeypatch):
    """Noise alone is dropped as silence, which would leave the model's first real run for the first dictation."""
    sent = []
    post = WhisperCpp._post

    def recording_post(self, fields, *rest):
        sent.append(fields["vad"])
        return {"error": "device lost"} if fields["vad"] == "false" and failing else post(self, fields, *rest)

    monkeypatch.setattr(WhisperCpp, "_post", recording_post)
    engine = WhisperCpp(*model_paths(models.SPIRIT.model))
    try:
        failing = False
        engine.warm_up()
        assert sent == ["false", "true"]
        failing = True  # graphics that can't run the model still let Ghostwriter start
        sent.clear()
        engine.warm_up()
        assert sent == ["false", "true"]
        engine.device = PROCESSOR  # nothing to warm up there, so no slow extra pass
        sent.clear()
        engine.warm_up()
        assert sent == ["true"]
    finally:
        engine.close()


@needs_whisper_cpp
def test_the_server_closes_when_ghostwriter_is_killed():
    """Even a crash or a forced quit takes whisper.cpp down with it, so it never sits in graphics memory."""
    script = ("import sys, time; sys.path.insert(0, r'%s'); from ghostwriter.whisper_cpp import WhisperCpp, "
              "model_paths; engine = WhisperCpp(*model_paths('%s')); print(engine._server.pid, flush=True); "
              "time.sleep(60)") % (PROJECT, models.SPIRIT.model)
    owner = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
    server = int(owner.stdout.readline())
    owner.kill()  # a forced quit: TerminateProcess on Windows, SIGKILL on Linux
    owner.wait()
    deadline = time.perf_counter() + 10
    while time.perf_counter() < deadline and _running(server):
        time.sleep(0.2)
    assert not _running(server)


def _running(process_id: int) -> bool:
    if sys.platform != "win32":
        try:
            state = Path(f"/proc/{process_id}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except FileNotFoundError:
            return False
        return state != "Z"  # a finished program waiting to be cleaned up counts as gone
    found = subprocess.run(["tasklist", "/FI", f"PID eq {process_id}", "/NH"], capture_output=True, text=True).stdout
    return str(process_id) in found


class FakeEngine:
    def __init__(self, name: str) -> None:
        self.name = name
        self.closed = False
        self.device = "Fake graphics"

    def transcribe(self, audio, prompt=None, skip_silence=True) -> str:
        return self.name

    def interrupt(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


def _wait_for(check, timeout: float = 5.0) -> None:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline and not check():
        time.sleep(0.02)


def test_switching_tiers_keeps_dictating_and_closes_the_old_one(monkeypatch, tmp_path):
    monkeypatch.setattr(speech.startup, "write", lambda *args, **status: None)
    loading = threading.Event()

    def load_tier(name, first_run=False, path=None, running=""):
        if name == models.PHANTOM.name:
            loading.wait(5)  # a slow download
        return FakeEngine(name)

    monkeypatch.setattr(speech, "load_tier", load_tier)
    engine = SpeechEngine()
    switched = []
    engine.on_switched = lambda tier, worked: switched.append((tier, worked))
    engine.load(models.WISP.name)
    first = engine._engine
    engine.switch_to(models.PHANTOM.name)
    assert engine.transcribe(None) == models.WISP.name  # still dictating while the other one loads
    loading.set()
    _wait_for(lambda: engine.name == models.PHANTOM.name and switched)
    assert engine.transcribe(None) == models.PHANTOM.name
    assert first.closed
    assert switched == [(models.PHANTOM.name, True)]


def test_a_tier_that_fails_to_load_leaves_the_old_one_running(monkeypatch):
    monkeypatch.setattr(speech.startup, "write", lambda *args, **status: None)
    attempts = []

    def load_tier(name, first_run=False, path=None, running=""):
        attempts.append(name)
        if name == models.PHANTOM.name:
            raise OSError("no internet")
        return FakeEngine(name)

    monkeypatch.setattr(speech, "load_tier", load_tier)
    engine = SpeechEngine()
    switched = []
    engine.on_switched = lambda tier, worked: switched.append((tier, worked))
    engine.load(models.SPIRIT.name)
    engine.switch_to(models.PHANTOM.name)
    _wait_for(lambda: not engine.switching)
    engine.switch_to(models.PHANTOM.name)  # another settings change doesn't retry the download
    time.sleep(0.2)
    assert engine.name == models.SPIRIT.name and engine.transcribe(None) == models.SPIRIT.name
    assert attempts == [models.SPIRIT.name, models.PHANTOM.name]
    assert switched == [(models.PHANTOM.name, False)]
    engine.switch_to(models.SPIRIT.name)  # picking it again later does retry
    engine.switch_to(models.PHANTOM.name)
    _wait_for(lambda: not engine.switching)
    assert attempts.count(models.PHANTOM.name) == 2


def test_a_failed_tier_is_retried_after_picking_another_one_in_between(monkeypatch):
    """Running Phantom, Wisp fails, Spirit is picked, then Wisp again: the second Wisp pick tries again instead of
    being ignored without a word."""
    monkeypatch.setattr(speech.startup, "write", lambda *args, **status: None)
    attempts = []

    def load_tier(name, first_run=False, path=None, running=""):
        attempts.append(name)
        if name == models.WISP.name and attempts.count(name) == 1:
            raise OSError("whisper.cpp stopped while starting")
        return FakeEngine(name)

    monkeypatch.setattr(speech, "load_tier", load_tier)
    engine = SpeechEngine()
    engine.load(models.PHANTOM.name)
    for tier in (models.WISP.name, models.SPIRIT.name, models.WISP.name):
        engine.switch_to(tier)
        _wait_for(lambda: not engine.switching)
    assert engine.name == models.WISP.name
    assert attempts == [models.PHANTOM.name, models.WISP.name, models.SPIRIT.name, models.WISP.name]


def test_a_pick_made_while_a_tier_loads_still_happens_when_that_load_fails(monkeypatch):
    """Running Phantom, Wisp is picked, then Spirit while Wisp is still loading; Wisp fails, and Spirit loads next."""
    switched = _fail_wisp_while(monkeypatch, [models.SPIRIT.name])
    assert switched == [(models.WISP.name, False), (models.SPIRIT.name, True)]


def test_picking_a_failed_tier_again_while_another_loads_retries_it(monkeypatch):
    """Wisp fails while Spirit is picked; picking Wisp again during Spirit's load is a real retry, not ignored."""
    switched = _fail_wisp_while(monkeypatch, [models.SPIRIT.name], then=[models.WISP.name], wisp_fails_once=True)
    assert switched == [(models.WISP.name, False), (models.WISP.name, True)]  # Spirit, passed through, isn't reported


def _fail_wisp_while(monkeypatch, picks, then=(), wisp_fails_once=False):
    """Runs Phantom, picks Wisp, and makes the picks while Wisp loads, which then fails; makes the `then` picks while
    the next one loads. Returns what was reported, once every switch is done."""
    monkeypatch.setattr(speech.startup, "write", lambda *args, **status: None)
    loading, release = threading.Event(), threading.Event()
    next_loading, next_release = threading.Event(), threading.Event()
    wisp_tries = []

    def load_tier(name, first_run=False, path=None, running=""):
        if name == models.WISP.name and not (wisp_fails_once and wisp_tries):
            wisp_tries.append(name)
            loading.set()
            release.wait(5)
            raise OSError("whisper.cpp stopped while starting")
        next_loading.set()
        next_release.wait(5)
        return FakeEngine(name)

    monkeypatch.setattr(speech, "load_tier", lambda name, *rest, **options: FakeEngine(name))
    engine = SpeechEngine()
    engine.load(models.PHANTOM.name)
    monkeypatch.setattr(speech, "load_tier", load_tier)
    switched = []
    engine.on_switched = lambda tier, worked: switched.append((tier, worked))
    engine.switch_to(models.WISP.name)
    assert loading.wait(5)  # Wisp is loading before anything else is picked
    for tier in picks:
        engine.switch_to(tier)
    release.set()
    assert next_loading.wait(5)
    for tier in then:
        engine.switch_to(tier)
    next_release.set()
    _wait_for(lambda: not engine.switching)
    return switched


def test_the_speed_test_times_the_tier_in_use(monkeypatch):
    monkeypatch.setattr(speech, "load_tier", lambda name, first_run=False, path=None, running="": FakeEngine(name))
    engine = SpeechEngine()
    engine.load(models.WISP.name)
    tier, seconds = engine.time_clip(None)
    assert tier == models.WISP.name and 0 <= seconds < 1


@needs_whisper_cpp
@pytest.mark.skipif(not models.downloaded(models.WISP.name), reason="Wisp's model isn't on this PC")
def test_switching_real_tiers_back_and_forth(spoken, tmp_path):
    status = tmp_path / "startup.json"
    engine = SpeechEngine(status_path=status)
    dictionary = fixed_dictionary().current()
    heard, reported = [], []
    try:
        engine.load(models.SPIRIT.name)
        heard.append(dictionary.apply(engine.transcribe(spoken, prompt=dictionary.prompt)))
        for target in (models.WISP.name, models.SPIRIT.name):
            engine.switch_to(target)
            _wait_for(lambda: engine.name == target and not engine.switching, timeout=60)
            heard.append(dictionary.apply(engine.transcribe(spoken, prompt=dictionary.prompt)))
            reported.append((startup.read(status)["tier"], startup.read(status)["model"]))
    finally:
        engine.close()
    assert heard[0] == heard[2] == "Deploy the MySQL backup tonight and send the link to Brightwater Detailing."
    # Wisp hears the robot voice less well (once "Diploipa, my seek will mark up tonight...", and "send a link" on
    # 2026-12-06), but it does hear it.
    assert "link to brightwater detailing" in heard[1].lower()
    assert reported == [(models.WISP.name, "ready"), (models.SPIRIT.name, "ready")]

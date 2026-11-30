"""Starting up on a new PC: the GPU check, the one time model download and its progress, and passing that progress
to the app window."""

import inspect
import json
import sys

import pytest

from ghostwriter import models, startup
from ghostwriter.app import SLOW_MESSAGE, ready_notice
from ghostwriter.settings import HOTKEYS
from ghostwriter.speech import _download_reporter, nvidia_available
from ghostwriter.transcriber import gpu_available, model_path
from ghostwriter.whisper_cpp import PROCESSOR

# These two check the Windows NVIDIA PC Ghostwriter was built on; every other PC uses whisper.cpp instead.
needs_nvidia = pytest.mark.skipif(not gpu_available(), reason="faster-whisper only runs on Windows NVIDIA PCs")


@needs_nvidia
def test_this_pc_has_a_gpu_whisper_can_use():
    assert gpu_available()


@needs_nvidia
def test_this_pc_already_has_the_speech_model():
    assert models.downloaded(models.FASTER_WHISPER, has_nvidia=True)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows PCs with an NVIDIA card use faster-whisper")
def test_linux_dictates_with_whisper_cpp_even_on_an_nvidia_card(monkeypatch):
    import ctranslate2
    monkeypatch.setattr(ctranslate2, "get_cuda_device_count", lambda: 1)
    assert not nvidia_available()
    assert models.resolve("auto", nvidia_available()) == models.WHISPER_CPP


def _fake_hub(monkeypatch, downloaded: bool) -> list[bool]:
    """Stands in for huggingface_hub, reporting progress the way it does: bytes received, plus a bar counting files."""
    calls = []

    def snapshot_download(repo, allow_patterns, local_files_only=False, tqdm_class=None, revision=None):
        calls.append(local_files_only)
        if local_files_only and not downloaded:
            raise FileNotFoundError("not downloaded yet")
        if tqdm_class:
            received = tqdm_class(total=0, name="huggingface_hub.snapshot_download.transfer", disable=True)
            received.total = 300  # the total grows as each file starts
            files = tqdm_class(total=5, name="huggingface_hub.snapshot_download", disable=True)
            for _ in range(3):
                received.update(100)
            files.update(5)
        return "models/turbo"

    monkeypatch.setattr(models, "snapshot_download", snapshot_download)
    return calls


def test_the_first_run_downloads_and_reports_the_bytes_received(monkeypatch):
    calls = _fake_hub(monkeypatch, downloaded=False)
    progress = []
    assert model_path(on_progress=lambda done, total: progress.append((done, total))) == "models/turbo"
    assert calls == [True, True, False]  # looked on disk first, at the tested version and then any version
    assert progress == [(100, 300), (200, 300), (300, 300)]


def test_an_already_downloaded_model_starts_offline(monkeypatch):
    calls = _fake_hub(monkeypatch, downloaded=True)
    progress = []
    assert model_path(on_progress=lambda done, total: progress.append(done)) == "models/turbo"
    assert calls == [True]
    assert progress == []


def test_the_window_reads_what_the_tray_app_writes(tmp_path):
    path = tmp_path / "startup.json"
    assert startup.read(path) == {}
    startup.write(path, model="downloading", done=5, total=10)
    assert startup.read(path) == {"model": "downloading", "done": 5, "total": 10}
    path.write_text('{"model": "downl', encoding="utf-8")  # caught halfway through a write
    assert startup.read(path) == {}


def test_the_ready_notice_welcomes_new_installs_and_warns_once_about_the_processor():
    assert ready_notice("Right Alt", first_run=False, device="NVIDIA GeForce RTX 4090", last_device=None) is None
    assert ready_notice("Right Alt", first_run=True, device="", last_device=None).startswith("Ready! Hold Right Alt")
    assert ready_notice("Right Alt", first_run=False, device=PROCESSOR, last_device="Intel(R) UHD Graphics 770") == SLOW_MESSAGE
    assert ready_notice("Right Alt", first_run=False, device=PROCESSOR, last_device=PROCESSOR) is None  # warned before
    both = ready_notice(max(HOTKEYS, key=len), first_run=True, device=PROCESSOR, last_device=None)
    assert both.startswith("Ready!") and both.endswith(SLOW_MESSAGE)
    assert len(both) < 256  # the most a Windows notification holds


def test_the_ready_notice_says_how_to_get_the_hotkey_working_instead_of_welcoming():
    pick = "Pick Ghostwriter in Omarchy's menu."
    assert ready_notice("Right Alt", first_run=True, device="", last_device=None, hotkey_notice=pick) == pick
    assert ready_notice("Right Alt", first_run=False, device="", last_device=None, hotkey_notice=pick) == pick
    slow = ready_notice("Right Alt", first_run=True, device=PROCESSOR, last_device=None, hotkey_notice=pick)
    assert slow == f"{pick} {SLOW_MESSAGE}"


def test_download_progress_is_saved_a_few_times_a_second_and_always_at_the_end(tmp_path):
    path = tmp_path / "startup.json"
    report = _download_reporter({"engine": "whisper.cpp", "first_run": True}, path, every=60)
    report(1, 10)
    report(2, 10)  # too soon after the last one
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert (saved["done"], saved["engine"], saved["first_run"]) == (1, "whisper.cpp", True)
    report(10, 10)
    assert json.loads(path.read_text(encoding="utf-8"))["done"] == 10


def test_huggingface_hub_still_names_the_bar_that_counts_downloaded_bytes():
    """The welcome screen's progress listens for this bar by name. The other download tests fake the bar, so this
    checks the installed library itself, and an upgrade that renames it fails here instead of on a new install."""
    from huggingface_hub import _snapshot_download

    assert '"huggingface_hub.snapshot_download.transfer"' in inspect.getsource(_snapshot_download)


def test_a_model_already_on_disk_at_another_version_isnt_downloaded_again(monkeypatch):
    calls = []

    def snapshot_download(repo, allow_patterns, local_files_only=False, tqdm_class=None, revision=None):
        calls.append((revision, local_files_only))
        if revision is not None and local_files_only:
            raise FileNotFoundError("not on disk at the tested version")
        return "models/older"

    monkeypatch.setattr(models, "snapshot_download", snapshot_download)
    monkeypatch.setattr(models, "try_to_load_from_cache",
                        lambda repo, name, revision=None: None if revision else "models/older/model.bin")
    assert models.fetch(models.VAD_REPO, [models.VAD_MODEL]) == "models/older"
    assert calls == [(models.REVISIONS[models.VAD_REPO], True), (None, True)]  # never went online
    assert models.downloaded(models.WHISPER_CPP, has_nvidia=False)

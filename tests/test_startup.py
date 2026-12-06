"""Starting up on a new PC: the one time model download and its progress, and passing that progress to the app
window."""

import inspect
import json
import sys
from pathlib import Path

import pytest

from ghostwriter import models, startup
from ghostwriter.app import SLOW_MESSAGE, ready_notice
from ghostwriter.settings import HOTKEYS
from ghostwriter.speech import _download_reporter
from ghostwriter.whisper_cpp import PROCESSOR

def _fake_hub(monkeypatch, cached: dict[str | None, str] | None = None) -> list[dict]:
    """Stands in for huggingface_hub: a download reports progress the way it does (bytes received, plus a bar
    counting files) and writes the file into the folder it's given. cached is what its own cache already holds, by
    version."""
    calls = []

    def snapshot_download(repo, revision, allow_patterns, local_dir, tqdm_class=None):
        calls.append({"repo": repo, "revision": revision, "files": allow_patterns, "folder": Path(local_dir)})
        received = tqdm_class(total=0, name="huggingface_hub.snapshot_download.transfer", disable=True)
        received.total = 300  # the total grows as each file starts
        files = tqdm_class(total=5, name="huggingface_hub.snapshot_download", disable=True)
        for _ in range(3):
            received.update(100)
        files.update(5)
        Path(local_dir).mkdir(parents=True, exist_ok=True)
        for name in allow_patterns:
            (Path(local_dir) / name).write_bytes(b"model")
        return str(local_dir)

    monkeypatch.setattr(models, "snapshot_download", snapshot_download)
    monkeypatch.setattr(models, "try_to_load_from_cache",
                        lambda repo, name, revision=None: (cached or {}).get(revision))
    return calls


def test_the_first_run_downloads_a_plain_file_into_the_models_folder(monkeypatch, tmp_path):
    calls = _fake_hub(monkeypatch)
    progress = []
    path = models.model_file(models.WHISPER_CPP_REPO, models.WISP.model, lambda done, total: progress.append((done, total)),
                             folder=tmp_path)
    assert path == tmp_path / "ggerganov--whisper.cpp" / models.WISP.model and path.read_bytes() == b"model"
    assert calls == [{"repo": models.WHISPER_CPP_REPO, "revision": models.REVISIONS[models.WHISPER_CPP_REPO],
                      "files": [models.WISP.model], "folder": path.parent}]  # at the tested version
    assert progress == [(100, 300), (200, 300), (300, 300)]


def test_a_model_already_in_the_models_folder_starts_offline(monkeypatch, tmp_path):
    calls = _fake_hub(monkeypatch)
    first = models.model_file(models.VAD_REPO, models.VAD_MODEL, folder=tmp_path)
    assert models.model_file(models.VAD_REPO, models.VAD_MODEL, folder=tmp_path) == first
    assert len(calls) == 1


def test_a_plain_file_from_an_older_version_in_the_huggingface_cache_isnt_downloaded_again(monkeypatch, tmp_path):
    older = tmp_path / "hub" / "ggml-large-v3-turbo.bin"
    older.parent.mkdir()
    older.write_bytes(b"model")
    calls = _fake_hub(monkeypatch, cached={None: str(older)})  # not at the tested version, but on disk
    assert models.model_file(models.WHISPER_CPP_REPO, models.PHANTOM.model, folder=tmp_path / "models") == older
    assert calls == []


@pytest.mark.skipif(sys.platform != "win32", reason="Linux follows the cache's links")
def test_a_model_behind_the_huggingface_caches_links_is_downloaded_again_on_windows(monkeypatch, tmp_path):
    """The cache's newer downloads are links to links. Ghostwriter on Windows once couldn't open one that every other
    program could (2026-12-06), so it gets its own plain copy instead."""
    blob = tmp_path / "hub" / "blob"
    blob.parent.mkdir()
    blob.write_bytes(b"model")
    link = tmp_path / "hub" / "ggml-base.en.bin"
    try:
        link.symlink_to(blob)
    except OSError:
        pytest.skip("this PC can't make links (needs Developer Mode)")
    calls = _fake_hub(monkeypatch, cached={models.REVISIONS[models.WHISPER_CPP_REPO]: str(link)})
    path = models.model_file(models.WHISPER_CPP_REPO, models.WISP.model, folder=tmp_path / "models")
    assert path == tmp_path / "models" / "ggerganov--whisper.cpp" / models.WISP.model and not path.is_symlink()
    assert len(calls) == 1


def test_a_model_in_the_old_cache_means_it_isnt_a_first_run(monkeypatch, tmp_path):
    """Even one behind links Ghostwriter can't follow: the cache's entry is enough, so an update doesn't open the
    welcome as if Ghostwriter were new on this PC."""
    monkeypatch.setattr(models, "try_to_load_from_cache", lambda repo, name, revision=None: None)
    cache = tmp_path / "hub"
    assert not models.used_before(tmp_path / "models", cache)
    snapshot = cache / "models--ggerganov--whisper.cpp" / "snapshots" / "abc123"
    snapshot.mkdir(parents=True)
    try:
        (snapshot / models.WISP.model).symlink_to(tmp_path / "gone")  # a link that leads nowhere
    except OSError:
        pytest.skip("this PC can't make links (needs Developer Mode)")
    assert models.used_before(tmp_path / "models", cache)


def test_the_faster_whisper_model_from_before_2_0_0_means_it_isnt_a_first_run(monkeypatch, tmp_path):
    """NVIDIA PCs used faster-whisper before the tiers, so they may have none of the tiers' models."""
    monkeypatch.setattr(models, "try_to_load_from_cache", lambda repo, name, revision=None: None)
    snapshot = tmp_path / "hub" / "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo" / "snapshots" / "abc123"
    snapshot.mkdir(parents=True)
    (snapshot / "model.bin").write_bytes(b"model")
    assert models.used_before(tmp_path / "models", tmp_path / "hub")


def test_a_tier_counts_as_downloaded_only_with_the_silence_detector_too(monkeypatch, tmp_path):
    monkeypatch.setattr(models, "try_to_load_from_cache", lambda repo, name, revision=None: None)
    (tmp_path / "ggerganov--whisper.cpp").mkdir()
    (tmp_path / "ggerganov--whisper.cpp" / models.WISP.model).write_bytes(b"model")
    assert not models.downloaded(models.WISP.name, tmp_path)
    (tmp_path / "ggml-org--whisper-vad").mkdir()
    (tmp_path / "ggml-org--whisper-vad" / models.VAD_MODEL).write_bytes(b"model")
    assert models.downloaded(models.WISP.name, tmp_path)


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
    report = _download_reporter({"tier": "wisp", "first_run": True}, path, every=60)
    report(1, 10)
    report(2, 10)  # too soon after the last one
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert (saved["done"], saved["tier"], saved["first_run"]) == (1, "wisp", True)
    report(10, 10)
    assert json.loads(path.read_text(encoding="utf-8"))["done"] == 10


def test_huggingface_hub_still_names_the_bar_that_counts_downloaded_bytes():
    """The welcome screen's progress listens for this bar by name. The other download tests fake the bar, so this
    checks the installed library itself, and an upgrade that renames it fails here instead of on a new install."""
    from huggingface_hub import _snapshot_download

    assert '"huggingface_hub.snapshot_download.transfer"' in inspect.getsource(_snapshot_download)

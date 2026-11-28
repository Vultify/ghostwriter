"""The two speech engines and where their models come from, kept light so the app window can ask without loading
either engine.

faster-whisper runs on NVIDIA cards through CUDA, on Windows only. whisper.cpp runs on any graphics card through
Vulkan (AMD, Intel, and NVIDIA too), so it's what every other PC uses, Linux included.
"""

import sys
from collections.abc import Callable

from huggingface_hub import snapshot_download, try_to_load_from_cache
from huggingface_hub.utils import tqdm as hf_tqdm

from ghostwriter.paths import WHISPER_SERVER

DownloadProgress = Callable[[int, int], None]  # bytes downloaded so far, and the total

FASTER_WHISPER = "faster-whisper"
WHISPER_CPP = "whisper.cpp"
ENGINES = (FASTER_WHISPER, WHISPER_CPP)
ENGINE_SETTINGS = ("auto", *ENGINES)  # auto: faster-whisper on Windows NVIDIA cards, whisper.cpp everywhere else
# Only Windows installs ship the CUDA libraries faster-whisper needs; Linux runs whisper.cpp on every card.
FASTER_WHISPER_SYSTEM = sys.platform == "win32"

# Whisper large-v3-turbo in each engine's format. whisper.cpp comes full size and compressed (q5_0).
FASTER_WHISPER_REPO = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
FASTER_WHISPER_FILES = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]
WHISPER_CPP_REPO = "ggerganov/whisper.cpp"
WHISPER_CPP_FULL = "ggml-large-v3-turbo.bin"
WHISPER_CPP_COMPRESSED = "ggml-large-v3-turbo-q5_0.bin"
VAD_REPO = "ggml-org/whisper-vad"
VAD_MODEL = "ggml-silero-v5.1.2.bin"  # skips silence, like faster-whisper's built in filter
# The exact version of each model repo Ghostwriter was tested with, so a change upstream never reaches an install
# untested. Bump one on purpose, after testing it.
REVISIONS = {
    FASTER_WHISPER_REPO: "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
    WHISPER_CPP_REPO: "5359861c739e955e79d9a303bcbc70fb988958b1",
    VAD_REPO: "9ffd54a1e1ee413ddf265af9913beaf518d1639b",
}


def whisper_cpp_model(has_nvidia: bool) -> str:
    """NVIDIA cards have the memory for the full model, which came closest to faster-whisper in my test. Other
    graphics get the compressed one: a third of the download, and faster on chips built into the processor."""
    return WHISPER_CPP_FULL if has_nvidia else WHISPER_CPP_COMPRESSED


def compressed(engine: str, has_nvidia: bool) -> bool:
    """Whether this PC runs the compressed model."""
    return engine == WHISPER_CPP and whisper_cpp_model(has_nvidia) == WHISPER_CPP_COMPRESSED


def size(engine: str, has_nvidia: bool) -> str:
    return "0.6 GB" if compressed(engine, has_nvidia) else "1.6 GB"


def whisper_cpp_installed() -> bool:
    return WHISPER_SERVER.exists()


def available(has_nvidia: bool) -> list[str]:
    """The engines this PC can run."""
    return [engine for engine, usable in ((FASTER_WHISPER, has_nvidia), (WHISPER_CPP, whisper_cpp_installed()))
            if usable]


def resolve(setting: str, has_nvidia: bool) -> str:
    """The engine a setting means on this PC: the one picked if it can run here, otherwise the best one that can."""
    usable = available(has_nvidia)
    if setting in usable:
        return setting
    return FASTER_WHISPER if FASTER_WHISPER in usable else WHISPER_CPP


def downloaded(engine: str, has_nvidia: bool) -> bool:
    files = [(FASTER_WHISPER_REPO, "model.bin")] if engine == FASTER_WHISPER else [
        (WHISPER_CPP_REPO, whisper_cpp_model(has_nvidia)), (VAD_REPO, VAD_MODEL)]
    return all(any(isinstance(try_to_load_from_cache(repo, name, revision=revision), str)
                   for revision in (REVISIONS[repo], None))  # None: whatever version is already on disk
               for repo, name in files)


def fetch(repo: str, patterns: list[str], on_progress: DownloadProgress = lambda done, total: None) -> str:
    """A model's folder on disk, found offline so startup never goes online. Only its first use downloads it,
    at the tested version; a copy downloaded earlier at another version keeps working."""
    for revision in (REVISIONS[repo], None):
        try:
            return snapshot_download(repo, revision=revision, allow_patterns=patterns, local_files_only=True)
        except Exception:  # not on disk at this version
            continue
    return snapshot_download(repo, revision=REVISIONS[repo], allow_patterns=patterns,
                             tqdm_class=_progress_bars(on_progress))


def _progress_bars(on_progress: DownloadProgress) -> type[hf_tqdm]:
    """Progress bars for the download that pass the byte count to on_progress. The bar for bytes received
    moves steadily; the others count files or only move when a file finishes."""

    class ProgressBar(hf_tqdm):
        def __init__(self, *args, **kwargs) -> None:
            self._counts_bytes = kwargs.get("name") == "huggingface_hub.snapshot_download.transfer"
            self._received = 0
            super().__init__(*args, **kwargs)

        def update(self, n=1):
            if self._counts_bytes and n:
                self._received += n  # counted here because a hidden bar skips its own count
                on_progress(min(self._received, self.total or 0), self.total or 0)
            return super().update(n)

    return ProgressBar

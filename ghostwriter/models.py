"""The speech model tiers and where their models come from, kept light so the app window can ask without loading
the speech engine.

Every PC dictates with whisper.cpp, which runs on any graphics card through Vulkan (NVIDIA, AMD, and Intel). The
tiers are named by how strong a PC they're for, and Ghostwriter picks one on its own (see tiers.py).
"""

from collections.abc import Callable
from dataclasses import dataclass

from huggingface_hub import snapshot_download, try_to_load_from_cache
from huggingface_hub.utils import tqdm as hf_tqdm

from ghostwriter.paths import WHISPER_SERVER

DownloadProgress = Callable[[int, int], None]  # bytes downloaded so far, and the total

WHISPER_CPP_REPO = "ggerganov/whisper.cpp"
VAD_REPO = "ggml-org/whisper-vad"
VAD_MODEL = "ggml-silero-v5.1.2.bin"  # skips silence, so quiet stretches aren't heard as words
# The exact version of each model repo Ghostwriter was tested with, so a change upstream never reaches an install
# untested. Bump one on purpose, after testing it.
REVISIONS = {
    WHISPER_CPP_REPO: "5359861c739e955e79d9a303bcbc70fb988958b1",
    VAD_REPO: "9ffd54a1e1ee413ddf265af9913beaf518d1639b",
}


@dataclass(frozen=True)
class Tier:
    name: str  # what settings.json saves
    label: str
    model: str  # the file in WHISPER_CPP_REPO
    model_label: str
    size: str  # the download, as people read it
    description: str


PHANTOM = Tier("phantom", "Phantom", "ggml-large-v3-turbo.bin", "Whisper large-v3-turbo", "1.6 GB",
               "For high-end PCs. Best accuracy.")
SPIRIT = Tier("spirit", "Spirit", "ggml-large-v3-turbo-q5_0.bin", "Whisper large-v3-turbo, compressed", "0.6 GB",
              "For laptops and mid-range PCs. Almost as accurate, lighter and faster.")
WISP = Tier("wisp", "Wisp", "ggml-base.en.bin", "Whisper base.en", "0.15 GB",
            "For older or low-power PCs. Fastest, a bit less accurate.")
TIERS = (PHANTOM, SPIRIT, WISP)  # strongest first
BY_NAME = {tier.name: tier for tier in TIERS}
AUTO = "auto"  # the setting that lets Ghostwriter pick
TIER_SETTINGS = (AUTO, *BY_NAME)


def tier(name: str) -> Tier:
    return BY_NAME[name]


def lower(name: str) -> str | None:
    """The next lighter tier, or None below Wisp."""
    index = TIERS.index(BY_NAME[name])
    return TIERS[index + 1].name if index + 1 < len(TIERS) else None


def higher(name: str) -> str | None:
    """The next stronger tier, or None above Phantom."""
    index = TIERS.index(BY_NAME[name])
    return TIERS[index - 1].name if index else None


def whisper_cpp_installed() -> bool:
    return WHISPER_SERVER.exists()


def downloaded(name: str) -> bool:
    """Whether a tier's model and the silence detector are both on this PC."""
    files = [(WHISPER_CPP_REPO, BY_NAME[name].model), (VAD_REPO, VAD_MODEL)]
    return all(any(isinstance(try_to_load_from_cache(repo, file, revision=revision), str)
                   for revision in (REVISIONS[repo], None))  # None: whatever version is already on disk
               for repo, file in files)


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

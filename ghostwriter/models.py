"""The speech model tiers and where their models come from, kept light so the app window can ask without loading
the speech engine.

Every PC dictates with whisper.cpp, which runs on any graphics card through Vulkan (NVIDIA, AMD, and Intel). The
tiers are named by how strong a PC they're for, and Ghostwriter picks one on its own (see tiers.py).
"""

import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from huggingface_hub import snapshot_download, try_to_load_from_cache
from huggingface_hub.constants import HF_HUB_CACHE
from huggingface_hub.utils import tqdm as hf_tqdm

from ghostwriter.paths import MODELS_DIR, WHISPER_SERVER

DownloadProgress = Callable[[int, int], None]  # bytes downloaded so far, and the total
log = logging.getLogger("ghostwriter")

WHISPER_CPP_REPO = "ggerganov/whisper.cpp"
VAD_REPO = "ggml-org/whisper-vad"
_FASTER_WHISPER_REPO = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"  # before 2.0.0, only to tell it isn't new here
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


def downloaded(name: str, folder: Path = MODELS_DIR) -> bool:
    """Whether a tier's model and the silence detector are both on this PC, ready to load."""
    files = ((WHISPER_CPP_REPO, BY_NAME[name].model), (VAD_REPO, VAD_MODEL))
    return all(on_disk(repo, file, folder) for repo, file in files)


def used_before(folder: Path = MODELS_DIR, cache: Path | None = None) -> bool:
    """Whether Ghostwriter downloaded a speech model on this PC before, so it isn't a first run. That counts one the
    Hugging Face cache keeps behind links on Windows, which is downloaded again before it's used, and is judged by
    the cache's own entry without following its links, which Ghostwriter couldn't always do."""
    if any(downloaded(each.name, folder) for each in TIERS):
        return True
    # The tiers' models, and the faster-whisper model NVIDIA PCs used before 2.0.0.
    earlier = [(WHISPER_CPP_REPO, each.model) for each in TIERS] + [(_FASTER_WHISPER_REPO, "model.bin")]
    for repo, file in earlier:
        snapshots = Path(cache or HF_HUB_CACHE) / f"models--{repo.replace('/', '--')}" / "snapshots"
        try:
            versions = [version for version in snapshots.iterdir() if version.is_dir()]
        except OSError:
            continue
        # lexists: the entry itself, whether or not its links can be followed
        if any(os.path.lexists(version / file) for version in versions):
            return True
    return False


def model_file(repo: str, file: str, on_progress: DownloadProgress = lambda done, total: None,
               folder: Path = MODELS_DIR) -> Path:
    """A model file on disk, found offline so startup never goes online. Only its first use downloads it, at the
    tested version, into Ghostwriter's own models folder as a plain file."""
    if found := on_disk(repo, file, folder):
        return found
    target = folder / repo.replace("/", "--")
    log.info("Downloading %s from %s", file, repo)
    snapshot_download(repo, revision=REVISIONS[repo], allow_patterns=[file], local_dir=target,
                      tqdm_class=_progress_bars(on_progress))
    if not (target / file).is_file():
        raise FileNotFoundError(f"{file} didn't arrive from {repo}")
    return target / file


def on_disk(repo: str, file: str, folder: Path = MODELS_DIR) -> Path | None:
    """Where a model file already is: Ghostwriter's own models folder, or the Hugging Face library's cache, where
    versions before 2.0.0 downloaded them, at any version, so nothing already downloaded is downloaded again."""
    own = folder / repo.replace("/", "--") / file
    if own.is_file():
        return own
    for revision in (REVISIONS[repo], None):  # None: whatever version is already on disk
        cached = try_to_load_from_cache(repo, file, revision=revision)
        if isinstance(cached, str) and _usable(Path(cached)):
            return Path(cached)
    return None


def _usable(path: Path) -> bool:
    """The cache's newer downloads reach each file through two links. On Windows, Ghostwriter sometimes couldn't
    follow them while every other program could (2026-12-06, a Wisp model that wouldn't load), so there only a plain
    file counts, and one behind links is downloaded again into the models folder."""
    if sys.platform == "win32":
        return path.is_file() and not path.is_symlink()
    return path.is_file()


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

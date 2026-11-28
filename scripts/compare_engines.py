"""Run the same recordings through each speech model, to see which one hears best and how fast.

Start Ghostwriter with GHOSTWRITER_KEEP_RECORDINGS set so it saves each dictation in recordings/, and dictate. Then
write down what was really said in each one, in a text file named after it ("2026-11-28 13-02-11.txt" beside
"2026-11-28 13-02-11.wav"). To start from a draft to correct instead of typing it all:

    .venv/bin/python scripts/compare_engines.py --draft

That writes the full-size model's text for every recording without one. Fix the mistakes, then run:

    .venv/bin/python scripts/compare_engines.py --download

It uses every checked recording in recordings/ (or just the files named after it) with your dictionary, shows each
model's text, the words it got wrong, and how long it took, and saves the same report as recordings/comparison.txt.
Without --download it only runs the models already on this PC; with it, it downloads the rest (about 2 GB in all).
On Windows the commands start with .venv\\Scripts\\python instead.
"""

import difflib
import re
import sys
import time
import wave
from pathlib import Path

import numpy as np

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from ghostwriter.audio import SAMPLE_RATE  # noqa: E402
from ghostwriter.dictionary import DictionaryFile  # noqa: E402
from huggingface_hub import try_to_load_from_cache  # noqa: E402

from ghostwriter.models import (  # noqa: E402
    FASTER_WHISPER_SYSTEM, REVISIONS, WHISPER_CPP_COMPRESSED, WHISPER_CPP_FULL, WHISPER_CPP_REPO)
from ghostwriter.paths import RECORDINGS_DIR  # noqa: E402
from ghostwriter.whisper_cpp import WhisperCpp, model_paths  # noqa: E402

DRAFT_MODEL = "large-v3-turbo"

# The candidates for each speech model tier: Phantom (full size), Spirit (q8_0), the q5_0 used today, and the small
# models that might become Wisp. Loaded one at a time, so only one sits on the graphics card.
WHISPER_CPP_MODELS = {
    DRAFT_MODEL: WHISPER_CPP_FULL,
    "large-v3-turbo q8_0": "ggml-large-v3-turbo-q8_0.bin",
    "large-v3-turbo q5_0": WHISPER_CPP_COMPRESSED,
    "small": "ggml-small.bin",
    "small.en": "ggml-small.en.bin",
    "base": "ggml-base.bin",
    "base.en": "ggml-base.en.bin",
}


def whisper_cpp_engine(file: str):
    return lambda: WhisperCpp(*model_paths(file))


def downloaded(file: str) -> bool:
    return isinstance(try_to_load_from_cache(WHISPER_CPP_REPO, file, revision=REVISIONS[WHISPER_CPP_REPO]), str)


def engines(download: bool) -> dict:
    missing = [name for name, file in WHISPER_CPP_MODELS.items() if not downloaded(file)]
    if missing and not download:
        print(f"Skipping models that aren't on this PC yet: {', '.join(missing)} (--download gets them).")
    found = {name: whisper_cpp_engine(file) for name, file in WHISPER_CPP_MODELS.items()
             if download or name not in missing}
    if FASTER_WHISPER_SYSTEM:
        from ghostwriter.transcriber import Transcriber, gpu_available
        if gpu_available():
            found["faster-whisper"] = Transcriber
    return found


def read_wav(path: Path) -> np.ndarray:
    """A recording Ghostwriter saved: 16 kHz mono, 16 bit."""
    with wave.open(str(path), "rb") as file:
        if (file.getnchannels(), file.getsampwidth(), file.getframerate()) != (1, 2, SAMPLE_RATE):
            raise ValueError(f"{path.name} isn't a 16 kHz mono 16 bit WAV like the ones Ghostwriter saves")
        frames = file.readframes(file.getnframes())
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32767


def words(text: str) -> list[str]:
    """Words to compare, ignoring case, punctuation, and how a few things are written, so "Okay." and "okay",
    "8.5%" and "8.5 percent", and "2:30 PM" and "2.30 p.m." count as the same."""
    text = re.sub(r"\b([ap])\.m\.", r"\1m", text.lower()).replace("%", " percent")
    return re.findall(r"[\w']+", text)


def mistakes(said: str, heard: str) -> tuple[int, list[str]]:
    """How many words were wrong, missing, or extra, and each stretch that differs, like "sea whiz -> CIWS"."""
    before, after = words(said), words(heard)
    count, changes = 0, []
    for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(a=before, b=after, autojunk=False).get_opcodes():
        if tag != "equal":
            count += max(a2 - a1, b2 - b1)
            changes.append(f"{' '.join(before[a1:a2]) or '(nothing)'} -> {' '.join(after[b1:b2]) or '(nothing)'}")
    return count, changes


def transcribe_all(name: str, load, clips: dict[str, np.ndarray], dictionary) -> dict[str, tuple[str, float]]:
    print(f"Running {name}...", flush=True)
    engine = load()
    try:
        engine.warm_up()
        results = {}
        for clip, audio in clips.items():
            started = time.perf_counter()
            text = dictionary.apply(engine.transcribe(audio, prompt=dictionary.prompt))
            results[clip] = text, time.perf_counter() - started
        return results
    finally:
        engine.close()


def draft(files: list[Path], dictionary) -> None:
    missing = [path for path in files if not path.with_suffix(".txt").exists()]
    if not missing:
        print("Every recording already has its transcript.")
        return
    clips = {path.name: read_wav(path) for path in missing}
    results = transcribe_all(DRAFT_MODEL, whisper_cpp_engine(WHISPER_CPP_MODELS[DRAFT_MODEL]), clips, dictionary)
    for path in missing:
        path.with_suffix(".txt").write_text(results[path.name][0] + "\n", encoding="utf-8")
    folders = ", ".join(sorted({str(path.parent) for path in missing}))
    print(f"Wrote {len(missing)} {'draft' if len(missing) == 1 else 'drafts'} in {folders}. Correct them to what was "
          "really said, then run this again without --draft.")


def compare(files: list[Path], dictionary, download: bool) -> None:
    checked = [path for path in files if path.with_suffix(".txt").exists()]
    if unchecked := len(files) - len(checked):
        print(f"Skipping {unchecked} {'recording' if unchecked == 1 else 'recordings'} without a transcript "
              "(--draft writes them).")
    if not checked:
        sys.exit("No recordings have a transcript yet.")
    clips = {path.name: read_wav(path) for path in checked}
    said = {path.name: path.with_suffix(".txt").read_text(encoding="utf-8").strip() for path in checked}
    results, failed = {}, []
    for name, load in engines(download).items():
        try:
            results[name] = transcribe_all(name, load, clips, dictionary)
        except Exception as error:  # one model that can't run shouldn't lose the others' results
            print(f"{name} failed: {error}")
            failed.append(name)
    if not results:
        sys.exit("No model could run.")

    audio_seconds = sum(len(audio) for audio in clips.values()) / SAMPLE_RATE
    total_words = sum(len(words(text)) for text in said.values())
    report = [f"{len(clips)} {'recording' if len(clips) == 1 else 'recordings'}, {audio_seconds:.0f} s of audio, "
              f"{total_words} words.", "",
              *([f"Couldn't run: {', '.join(failed)}", ""] if failed else []),
              f"{'Model':<22}{'Wrong words':>12}{'Error rate':>12}{'Total time':>12}{'Slowest':>10}"]
    for name, heard in results.items():
        wrong = sum(mistakes(said[clip], text)[0] for clip, (text, _) in heard.items())
        seconds = [elapsed for _, elapsed in heard.values()]
        report.append(f"{name:<22}{wrong:>12}{wrong / max(total_words, 1):>12.1%}{sum(seconds):>11.2f}s"
                      f"{max(seconds):>9.2f}s")
    for clip, audio in clips.items():
        report.append(f"\n== {clip} ({len(audio) / SAMPLE_RATE:.1f} s of audio)\nSaid: {said[clip]}")
        for name, heard in results.items():
            text, elapsed = heard[clip]
            _, changes = mistakes(said[clip], text)
            report.append(f"  {name}, {elapsed:.2f} s: " + ("every word right" if not changes else "; ".join(changes)))
    print("\n".join(report))
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    (RECORDINGS_DIR / "comparison.txt").write_text("\n".join(report) + "\n", encoding="utf-8")


def main() -> None:
    flags = {"--draft", "--download"}
    arguments = [argument for argument in sys.argv[1:] if argument not in flags]
    files = [Path(name) for name in arguments] or sorted(RECORDINGS_DIR.glob("*.wav"))
    if not files:
        sys.exit(f"No recordings in {RECORDINGS_DIR}. Start Ghostwriter with GHOSTWRITER_KEEP_RECORDINGS set and dictate.")
    dictionary = DictionaryFile().current()
    if "--draft" in sys.argv[1:]:
        draft(files, dictionary)
    else:
        compare(files, dictionary, download="--download" in sys.argv[1:])


if __name__ == "__main__":
    main()

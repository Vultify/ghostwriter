"""Record a few seconds from the default mic and print what Phantom heard, raw and with the word list."""

import sys
import time
from pathlib import Path

import sounddevice as sd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ghostwriter import models  # noqa: E402
from ghostwriter.audio import SAMPLE_RATE  # noqa: E402
from ghostwriter.whisper_cpp import WhisperCpp, model_paths  # noqa: E402

SECONDS = 8
VOCABULARY = "Ghostwriter, Gloucester, Brightwater Detailing, Supabase, Claude Code."


def main() -> None:
    transcriber = WhisperCpp(*model_paths(models.PHANTOM.model))
    try:
        transcriber.warm_up()
        print(f"Mic: {sd.query_devices(kind='input')['name']}")
        input(f"Press Enter, then talk for {SECONDS} seconds...")
        print("Recording...")
        audio = sd.rec(SECONDS * SAMPLE_RATE, samplerate=SAMPLE_RATE, channels=1, dtype="float32")
        sd.wait()
        audio = audio.flatten()

        start = time.perf_counter()
        raw = transcriber.transcribe(audio)
        elapsed = time.perf_counter() - start
        print(f"Raw:       {raw}")
        print(f"With list: {transcriber.transcribe(audio, prompt=VOCABULARY)}")
        print(f"Took {elapsed:.2f}s")
    finally:
        transcriber.close()


if __name__ == "__main__":
    main()

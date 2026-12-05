# Plan: speech model tiers (Phantom, Spirit, Wisp)

Planned 2026-11-18. Tiers settled 2026-12-05 after the measurements below: Phantom full size, Spirit q5_0, Wisp base.en. This comes before the setup .exe and AppImage (plans/installers.md), since dropping faster-whisper makes those much smaller. Most of the building and testing happens on my Windows PC, since it needs real graphics cards. Ghostwriter has no outside users yet, so there's nothing to migrate and no old setup to protect.

## Goal

Settings > Speech model stops asking people to pick an engine (the faster-whisper and whisper.cpp choice, plus the Model, Runs on, and Size list). Instead it offers three tiers named by how strong the PC is. Ghostwriter picks the right one on its own, and most people never change it.

## Decisions

- **One engine: whisper.cpp everywhere**, on Windows and Linux, NVIDIA cards included. It matched faster-whisper's accuracy and speed on my RTX 4090 (0.06 to 0.24 s), and I've dictated with it daily.
- **faster-whisper goes away completely**, with no hidden fallback: `transcriber.py`, the engine switch, `requirements-nvidia.txt` and its lock file, and the NVIDIA step in `install.bat`. New installs stop downloading about 1.3 GB of NVIDIA-only files. My own copy gets switched over by hand.
- **Three tiers**, all from the `ggerganov/whisper.cpp` repo and pinned in `models.REVISIONS` like the models today:

  | Tier | For | Model | Size |
  |---|---|---|---|
  | **Phantom** | High-end PCs | `ggml-large-v3-turbo.bin` (full size) | 1.6 GB |
  | **Spirit** | Laptops and mid-range PCs | `ggml-large-v3-turbo-q5_0.bin` (compressed) | 574 MB |
  | **Wisp** | Older or low-power PCs | `ggml-base.en.bin` (English only) | 148 MB |

- **Spirit stays q5_0, today's compressed model.** On my 4090 tests q8_0 made exactly the same mistakes as q5_0 while being bigger and slower, so it buys nothing. On built-in graphics (Intel UHD 770) q5_0 still took about 6 s per clip, so most built-in graphics will land on Wisp; Spirit is for real graphics cards that aren't fast enough for Phantom.
- **Wisp is base.en**: about 0.8 s per clip on the UHD 770, with 7 wrong words over the 11 clips, one more than small and small.en. English only, like Ghostwriter today.
- **No processor-only mode.** A PC that can't run Wisp on its graphics gets a clear message that it's too weak for Ghostwriter. My Omarchy laptop (UHD 600) is in that group, and it isn't a target.
- **Settings save the tier, not the model:** `"tier": "auto" | "phantom" | "spirit" | "wisp"`. Swapping a tier's model later updates everyone on that tier. The `engine` setting is removed; an old settings file just loads with defaults for what it doesn't recognize.

## Picking a tier on first run

The first dictation should work within a minute, so a new PC starts small and moves up instead of downloading a big model it might not keep.

1. **NVIDIA card:** straight to Phantom, with no speed test.
2. **Any other PC:** download Wisp, and dictation works as soon as it loads.
3. **Speed test:** time Wisp on a short bundled clip, warmed up, as a share of the clip's length (a 2 second clip and a 30 second ramble take very different times). If Wisp is fast enough that Spirit would still feel quick, download Spirit in the background and switch over live. The existing engine switching already keeps the old model dictating until the new one is ready. A very fast card without NVIDIA (a high-end AMD) can step up to Phantom the same way.
4. **Failures:** if a run fails (the graphics chip resets, or the server errors), stay on or drop to the tier below. Never retry the same tier. If Wisp itself fails, show the too-weak message.
5. **Thresholds:** set from measurements, with the reasoning in a comment. The target is that a 10 second dictation types out in about a second.

The welcome screen says what it picked, for example "Picked Spirit for this PC."

## Check first, before building

- **q8_0 on built-in graphics** (done 2026-11-28; it led to Spirit staying q5_0). The Intel UHD 770 in my desktop already took about 4 s with q5_0, and q8 is bigger. Run `scripts/compare_engines.py` with q8_0 there. If it's too slow for the laptops Spirit is meant for, rethink Spirit (keep q5_0, or move the split) before building anything.
- **Wisp's model** (done 2026-11-28: base.en). Try `small`, `base`, and their `.en` versions on built-in graphics, and pick the best balance of speed and accuracy.
- **Accuracy against what I actually said.** `compare_engines.py` compares engines with faster-whisper, which shows agreement, not accuracy. Hand-check the transcripts of a few of my saved recordings (in `recordings\`) and measure every tier against those.
  - First run, 2026-11-28 on Omarchy with the RTX 4090: 11 clips of me reading test scripts (154 s, 332 words), with `compare_engines.py` now measuring against hand-checked transcripts. Full size, q8_0, and q5_0 made the exact same mistakes, and the only real one was "Claude" heard as "Cloud" (a dictionary word). small and small.en got that one right; their only slip was writing 784629 as "784 629". base was a little worse. Every model took 0.1 to 0.3 s per clip on the 4090.
  - Built-in graphics, the same 11 clips on the Intel UHD 770 under Linux (2026-11-28): full size 10.9 s per clip on average, q8_0 7.0 s, q5_0 6.3 s, small and small.en 2.5 s (all with the same 6 wrong words), base.en 0.8 s (7 wrong), base 0.8 s (9 wrong). So no large-v3-turbo model is usable on built-in graphics, and Spirit as q8_0 for those laptops doesn't work. I first suggested Spirit small.en and Wisp base.en; on 2026-12-05 I chose Spirit q5_0 and Wisp base.en instead.
  - So far q8_0 buys nothing over q5_0, which would make Spirit simply q5_0, and small.en looks like a good Wisp. This was clear reading in a quiet room, though; check against a longer stretch of normal talking before deciding, and the speed on built-in graphics still decides the split.

## Settings page

- Show the three tiers as choices, with a one-line description under each one that's visible without hovering. The names alone don't say which is stronger.
  - **Phantom:** For high-end PCs. Best accuracy.
  - **Spirit:** For laptops and mid-range PCs. Almost as accurate, lighter and faster.
  - **Wisp:** For older or low-power PCs. Fastest, a bit less accurate.
- Mark the tier Ghostwriter picked as **Recommended**.
- Built 2026-12-05 without the ⓘ: the Model, Runs on, and Size list stays below the choices, for the tier in use, which shows the same facts without hovering. Add the ⓘ later if I want the list gone.
- An **ⓘ** beside the choices (it opens on hover, tap, and keyboard focus) shows each tier's model, that it runs on whisper.cpp, and its size, plus "Running on: [graphics card]".
- Live switching and download progress keep working, worded by tier ("Downloading Spirit... 0.3 of 0.9 GB", "Switching to Wisp...").
- Remove the "faster-whisper is built for NVIDIA cards" hint and the Model, Runs on, and Size list.

## Testing

- My RTX 4090 desktop picks Phantom. A laptop or built-in graphics picks Spirit or Wisp, depending on the speed test. My Omarchy laptop gets the too-weak message.
- If a friend has an older NVIDIA card (a laptop GPU or GTX 10 series), dictate on it once, since faster-whisper won't be there to fall back on.
- Tests for picking a tier, the speed test's choice, dropping a tier after a failure, and old settings files loading cleanly.

## Docs

README (install sizes, the Settings section, the engine paragraph), CHANGELOG, and ROADMAP.

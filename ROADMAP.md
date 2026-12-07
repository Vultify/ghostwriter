# Ghostwriter roadmap

My build order. I check items off as I go.

## Phase 1: foundation
- [x] Python 3.11 kept inside the project (`.python`), venv in `.venv`
- [x] Install faster-whisper with GPU support
- [x] Smoke test: transcribe a short recording on the 4090 and print the time it took (0.16s warm)
- [x] Mic test with my real voice (`scripts/mic_test.py`): 0.40s, every word right with the word list
- **Checkpoint 1 passed 2026-10-23:** my voice comes back as correct text in under half a second

## Phase 2: design
- [x] Pasting: clipboard and Ctrl+V, with the old clipboard put back afterward
- [x] Hotkey: telling a hold from a double tap, and keeping the key away from the app underneath
- [x] Mic: starting fast enough that the first word is not cut off
- [x] Knowing which app is in front
- **Checkpoint 2 passed 2026-10-24:** mic opens on press, single key hotkey, clipboard put back after pasting

## Phase 3: core dictation loop
- [x] Pick a single key hotkey: Right Alt (not Ctrl+Win, that is Wispr; not Ctrl+Alt+J, that is Jarvis)
- [x] Global hotkey: hold to talk, with the key swallowed so the app in front never sees it
- [x] Open the mic on key press and record until release, plus a short tail; measure how fast it opens (first audio in 35 to 55 ms)
- [x] Transcribe with the model kept warm in memory
- [x] Paste the text where the cursor is, then put the old clipboard back
- **Checkpoint 3 passed 2026-10-24:** my dictations landed correctly; mic opens in 10 to 18 ms, transcription takes 0.13 to 0.18s

## Phase 4: tray, indicator, and sound
Moved ahead of lock mode, because lock mode keeps recording after you let go and you need to see that.
- [x] Ghost icon in the system tray that turns red while listening, with Quit
- [x] Listening pill at the bottom center of the screen with a live mic level, then "typing" dots; never takes focus and lets clicks through
- [x] Soft sound when listening starts and stops
- **Checkpoint 4 passed 2026-10-24:** tray ghost, listening pill, and sounds all working

## Phase 5: lock mode
- [x] Double tap the hotkey to keep recording hands free; tap again to stop (tap under 0.3s, second press within 0.4s, 15 minute safety limit)
- [x] Pill shows a stop square and the start sound plays twice while locked
- **Checkpoint 5 passed 2026-10-24:** my 66 second ramble came out complete, transcribed in 0.67s

## Phase 6: custom dictionary
Pulled ahead of lock mode on 2026-10-24 so terms that sound different from how they're spelled come out right.
- [x] `dictionary.txt` of words Whisper should know (names, places, and game terms); edits apply without a restart
- [x] Optional find and replace rules for words it still gets wrong (like `my sequel -> MySQL`)
- **Checkpoint 6 passed 2026-10-24:** every dictionary word comes out right in a spoken test run, and a sound-alike game term came out right in my own voice

## Phase 7: settings and launching
- [x] Settings in the tray menu, saved to `settings.json` (hotkey, mic, sounds), plus Edit dictionary and Open log
- [x] Runs with no console window, logs to `logs/ghostwriter.log`, one copy at a time, error box if it can't start
- [x] Start menu shortcut that launches it with no console window (`scripts/make_shortcut.py`, run by hand so it lands in my real Start menu)
- **Checkpoint 7 passed 2026-10-25:** I used it all day on 2026-10-24, including 13 dictations into a game's chat. Felt a little slow to paste while gaming (transcription ~1s with the game on the GPU, vs ~0.2s on the desktop).

## Speed pass (after Checkpoint 7)
- [x] End recording as soon as I go quiet after letting go (tail ~0.08s, was 0.3s)
- [x] Whisper beam size 5 to 1 (88 ms vs 112 ms per short phrase, same text)
- **Check passed 2026-10-25:** it feels faster even on the desktop; transcription 0.09 to 0.15s, no last words clipped

## Version 1.0.0 released 2026-10-25
Phases 1 to 7 plus the speed pass.

## Ready to share (version 1.1.0, released 2026-10-25)
- [x] `install.bat`: download the ZIP, double click, done (own Python and packages inside the folder, Start menu shortcut)
- [x] Personal `dictionary.txt` out of git; new installs start from `dictionary.example.txt`
- [x] Right Ctrl by default on AltGr keyboards
- [x] Clear message on PCs without an NVIDIA GPU
- [x] Notification during the one time model download

## Going public (version 1.2.0, released 2026-10-25)
- [x] One-line install and update (`get.ps1`), plus Check for updates in the tray
- [x] Starter dictionary with common app names
- [x] Private notes out of the repo
- [x] Clean old private files out of the git history
- [ ] Make the GitHub repo public, then try the one-line install on a second PC

## Phase 8: the app window
Built from my design (dark and light themes, mint accent, Geist font), shown in a real window through the web engine built into Windows (pywebview).
- [x] Window with its own title bar and a sidebar: Home, Dictionary, Settings, the version, and Check for updates (History joins in Phase 9)
- [x] Closing the window keeps Ghostwriter running in the tray; the tray menu gets Open Ghostwriter (also a left click on the ghost)
- [x] Home: ready card showing the hotkey, a box to try dictating, and quick switches
- [x] Settings: hotkey, hands free on/off and its auto-stop time, mic, sounds, speech model info, theme (system, light, dark), open log and folder
- [x] Dictionary editor for words and fixes, saved to `dictionary.txt`
- [x] The window is its own small program: closing it frees its memory, and settings it saves reach the running app within half a second
- [x] Each Dictionary tab explains what a word or a fix does
- **Checkpoint 8 passed 2026-10-28:** I changed settings and dictionary words from the window, and my next dictations used them

## Phase 9: history
- [x] Save each dictation on this PC (`history.db`), with an on/off switch and Clear history
- [x] History page: search, filter by app, copy
- [x] Home: recent dictations and word counts
- **Checkpoint 9:** a day of dictations shows up in History and on Home

## Phase 10: first run
- [x] A 3 step welcome: speech model download with a progress bar, pick a hotkey, try it
- **Checkpoint 10 passed 2026-10-28:** a first run with an empty model folder downloaded the real model (1.6 GB in about 90 seconds) with live progress, and I walked through the welcome and dictated into it

## Version 1.3.0 released 2026-10-30
Phases 8 to 10: the app window, history, and the first run welcome.

## Phase 11: pill and polish
- [x] Pill on/off (it stays at the bottom center, no position setting)
- [x] Start with Windows
- [x] Mic test meter in Settings
- [x] Six sound styles to pick from (from my sound sheet, added 2026-10-30)
- **Checkpoint 11:** I use each one for a day

## Version 1.4.0 released 2026-10-30
Phase 11: sound styles, pill on/off, Start with Windows, and the mic test.

## Any graphics card (whisper.cpp)
Added 2026-10-31: AMD and Intel cards, and graphics built into the processor, run whisper.cpp through Vulkan. There's no separate CPU-only mode: a PC with no usable graphics falls back to the processor, which is slow.
- [x] Build whisper.cpp with Vulkan ourselves (`scripts/build_whisper_cpp.ps1`); whisper.cpp publishes no Vulkan build for Windows
- [x] Measure it: same words as faster-whisper on every test sentence, 0.06 to 0.24 s on the RTX 4090, about 4 s on the Intel UHD 770 built into the i9
- [x] Compare on my own voice (`scripts/compare_engines.py`, same recordings through every engine): the full-size model differed from faster-whisper by one word in 90 seconds, so NVIDIA cards get the full-size model and other graphics the compressed one
- [x] whisper.cpp engine in Ghostwriter, picking a real graphics card over a built-in chip
- [x] Switch engines in Settings on NVIDIA PCs, live
- [x] Installer: no more NVIDIA-only refusal; non-NVIDIA PCs skip the NVIDIA files and get whisper.cpp
- [x] I dictate with whisper.cpp on my 4090 for a few days: it felt just like faster-whisper, so both stay, and NVIDIA PCs keep faster-whisper as the default (decided 2026-11-12)
- [x] A one-time notice when there's no usable graphics and Ghostwriter runs on the processor, which is slow, and Settings says so too
- [ ] A friend's AMD or Intel PC runs the one-line install
- [ ] Build whisper.cpp for Windows the way the Linux build does it, once per processor generation, so PCs without AVX (budget Celerons and Pentiums) don't crash

## Version 1.5.0 released 2026-10-31
Any graphics card: whisper.cpp for AMD, Intel, and built-in graphics, and an engine switch on NVIDIA PCs.

## Lower other sounds while dictating
Added 2026-11-12: music and videos get in the way of talking and thinking.
- [x] Other apps fade to 10% of their own volume while Ghostwriter listens, and back after (Windows volume mixer, every speaker and headset)
- [x] A choice in Settings: keep playing, 50%, 30%, 10% (the default), or mute
- [x] Hands off an app whose volume I change mid dictation; volumes left down by a crash go back on the next start
- Linux version: done as Phase 13
- **Checkpoint:** I dictate over music and videos for a day

## Version 1.6.0 released 2026-11-16
Lower other sounds while dictating, safer installs and updates (exact tested packages, checked downloads, a setup that finishes if it stopped partway), no dictated text in the log, and the groundwork for Linux.

## UI polish
Added 2026-11-17: my mockups for each page, to make the window more eye catching without reinventing it.
- [x] Home: a glowing hotkey card with a mic test, stat cards with icons, Recent with each app's icon
- [x] History: totals, a card per day, one row per dictation, filters with app icons, deleting one dictation, Ctrl+F
- [x] Dictionary: cards for adding words and fixes, a searchable, sortable table with dates, changing entries in place, import and export
- [x] Settings: labeled cards with icons, larger controls, both columns ending together
- [x] Brighter cards and a deeper green, read from the mockups; a larger window
- [x] Linux: read app icons from launcher entries
- [ ] Linux: check every page there

## Speech model tiers (Phantom, Spirit, Wisp)
Planned 2026-11-18, tiers settled 2026-12-05; the full plan is in [plans/model-tiers.md](plans/model-tiers.md). Next up, before the installers below. Three tiers named by how strong the PC is replace the engine picker, Ghostwriter picks one on its own, and whisper.cpp becomes the only engine.
- [x] Check first: q8_0 on built-in graphics, the best small model for Wisp, and accuracy against hand-checked transcripts of my own recordings (2026-11-28)
- [x] whisper.cpp everywhere: remove faster-whisper and the NVIDIA-only downloads
- [x] Tiers saved in settings (`tier`), with Phantom (full size), Spirit (q5_0), and Wisp (base.en)
- [x] First run: NVIDIA goes straight to Phantom; other PCs start on Wisp, take a speed test, and move up in the background when they're fast enough; a failed run drops a tier, and a PC too weak for Wisp says so
- [x] Settings shows the three tiers with a line each and Recommended on the picked one (the Model, Runs on, and Size list stays, for the tier in use, instead of an ⓘ)
- **Checkpoint:** the 4090 picks Phantom, built-in graphics (my i9's UHD 770) picks Wisp, and dictation feels instant on both

## Real installers (setup .exe and AppImage), then 2.0.0
Planned 2026-12-05; the full plan is in [plans/installers.md](plans/installers.md). Ghostwriter installs like a normal app from one prebuilt release: a setup .exe on Windows and an AppImage on Linux, with winget and the AUR as the command-line ways in later.
- [x] Windows setup .exe (Inno Setup, per user, no admin), my files in `%APPDATA%\Ghostwriter`, listed in Installed apps with Uninstall
- [x] Check for updates on Windows runs the newest setup .exe; `get.ps1` becomes a bridge for 1.7.0 copies (checked with test builds under a newer version)
- [x] `install.bat` becomes a developer-only setup; the README drops the one-line command
- [x] Omarchy AppImage (newer runtime, no fuse2): moves itself into `~/Applications`, installs with one pasted line, and Check for updates swaps in the new file. Built 2026-12-05 and checked on my main PC (launcher, bar panel Start, Right Alt dictation)
- [ ] Try the AppImage on a fresh Omarchy install
- [x] Release 2.0.0: the Linux port, the tiers, and both installers, after my Windows check (2026-12-06)
- [ ] After 2.0.0 is out: Check for updates from one real release to the next on both systems, and a real 1.7.0 copy updating through `get.ps1`
- [ ] Later: `ghostwriter-dictation-bin` on the AUR once registration reopens, and winget if I want it
- [ ] Stretch goal: Ghostwriter in Omarchy's own dictation menu, next to Superwhisper and Voxtype
- **Checkpoint:** a fresh install from each download works, and Check for updates moves each to a newer build

## Version 2.0.1 released 2026-12-06
Update in the app window on Omarchy closes Ghostwriter and starts the new version, instead of hanging.

## Version 2.0.0 released 2026-12-06
Linux on Omarchy, the three speech model tiers, and real installers: `Ghostwriter-Setup.exe` on Windows and `Ghostwriter-x86_64.AppImage` on Omarchy, both from one GitHub release.

## Version 1.7.0 released 2026-11-22
The fresh app window from my mockups, app icons, totals and single deletes in History, an editable Dictionary with import and export, and settings that no longer reset or lose changes.

## Phase 12: local AI cleanup (on/off switch, its own page in the app)
- [ ] Small local model on the GPU removes filler words, formats lists, and fixes punctuation
- [ ] Voice commands ("new line", "scratch that")
- [ ] Style by app (raw, casual, or polished per app)
- [ ] Measure the delay against raw mode
- **Checkpoint 12:** I try both and pick my default

## Phase 13: Linux (Omarchy, Hyprland on Wayland)
Added 2026-11-03. Built on my Omarchy laptop (Intel UHD 600, too slow for Whisper). Since 2026-11-28 my main PC dual boots Omarchy too, so real dictation is tested there on the RTX 4090, and the laptop stays my check for weak hardware. Windows must keep working exactly as it does now.
- [x] Split the Windows-only code from the shared code behind a platform layer (also step one for macOS): `ghostwriter/windows`, picked by `ghostwriter/system.py`
- [x] whisper.cpp built for Linux with Vulkan (`scripts/build_whisper_cpp.sh`). It runs on my laptop, but the UHD 600 is too slow for Whisper: Linux resets the chip mid dictation, so speed waits for a stronger laptop
- [x] Hold-to-talk hotkey by reading the keyboard directly (`/dev/input`, user in the `input` group). I tried Hyprland's global shortcuts first: they reported presses but never releases, and binding Right Alt there locked up my typing. Unlike on Windows, apps still see the key
- [x] Paste: Hyprland presses Ctrl+V (Ctrl+Shift+V in terminals), and `wl-clipboard` saves and restores the clipboard, kept out of clipboard history. I tried `wtype` first, but its keys came out scrambled in older X11 apps like games and once left a key stuck. Only one clipboard format comes back, so formatted text returns as plain text
- [x] Knowing which app is in front for History (Hyprland's active window). The name comes from the app's launcher entry, web apps are matched by their address (WhatsApp, YouTube), and Steam games by their window title
- [x] Tray ghost in the desktop's tray, talking to the bar directly over D-Bus, so a left click opens the menu (Omarchy's bar folds tray icons behind its arrow unless they're pinned). Message boxes, light and dark mode, the sounds, and one copy at a time work too, so Ghostwriter starts on Linux. The app window, pill, start at login, and updates are stand-ins until their own steps
- [x] Ghostwriter panel for Omarchy's bar, built from Omarchy's own parts: the ghost turns red while listening, and a click opens a Dictation switch, switches for sounds, the pill, lowering other sounds, and history, and the hotkey. Right click opens the app. It replaces the tray icon on Omarchy, set up by Ghostwriter itself when it starts
- [x] Pick a mic on Linux, from the tray menu, Omarchy's panel, or Settings. Recordings go through PulseAudio's client library (which PipeWire serves too), the way browsers and chat apps pick a mic, so the names match the desktop's sound settings and the mic opens in about 45 ms instead of 200 on my laptop. A mic that's unplugged falls back to the system default
- [x] App window through WebKitGTK (`webkit2gtk-4.1`). The desktop draws the frame, so the page's Windows-style title bar is hidden; on Hyprland it floats centered at its full size (fitted to small screens), the way Omarchy floats LocalSend, and opening it again brings it to the front
- [x] Listening pill as a Wayland overlay layer (`gtk4-layer-shell`), drawn by its own small program since GTK 4 can't share a process with GTK 3. It shows at the bottom center of the screen in use, never takes the keyboard, and lets clicks through. GNOME has no overlay layers, so there it doesn't show yet
- [x] Start at login and an app launcher entry, as standard desktop entries: the launcher entry (with the ghost icon) puts Ghostwriter in Omarchy's app launcher and GNOME's and KDE's menus, and Start at login adds a copy to the autostart folder, which Omarchy, GNOME, and KDE all start when you log in. A git checkout adds its entry with `python -m ghostwriter.linux.shortcuts`
- [x] Ghostwriter as Omarchy's dictation app, picked in Omarchy's menu (Setup > Defaults > Dictation): Omarchy's own keys (hold Right Alt, Alt + Space for hands free) reach Ghostwriter as signals through its adapter command, with no `input` group needed, and a press starts Ghostwriter in the bar when it isn't running
- [x] Linux dictates with whisper.cpp on every graphics card, NVIDIA included (faster-whisper is Windows only)
- [x] The app window opens on NVIDIA under Wayland
- [x] Lower other sounds while dictating, through PipeWire (`pactl`), the same as on Windows
- **Checkpoint 13:** I dictate into apps for a day on Omarchy on my main PC, from the package below (passed 2026-11-29)

## Linux package (ghostwriter-dictation)
Decided 2026-11-28, in place of a one-line `get.sh`: Ghostwriter installs on Omarchy as a real Arch package, the way Omarchy's own dictation apps do (Superwhisper and Voxtype come from packages), so Omarchy's Update keeps it up to date. Everything people see stays named Ghostwriter; only the package needs its own name, since Arch's official repos already have a `ghostwriter` (a Markdown editor).
- [x] My files move out of the program folder on Linux, into `~/.local/share/ghostwriter` (settings, dictionary, history, logs, app icons), since a package's folder can't be written to. A copy run from a git checkout moves its files there once. Windows keeps them where they are
- [x] A PKGBUILD for `ghostwriter-dictation`: Ghostwriter in `/opt/ghostwriter-dictation` with its own Python and the exact tested packages, whisper.cpp built with Vulkan, the launcher entry and icon, a `ghostwriter-dictation` command, and Omarchy's dictation commands. pacman installs the system packages it needs
- [x] On first start, Ghostwriter adds its bar panel and its row in Omarchy's dictation menu (a package can't write into my home folder)
- [x] Check for updates on a package install points to Omarchy's Update instead of downloading over it
- [x] Build and install the package here with `makepkg -si`, then use it for Checkpoint 13
- [x] Check the Windows build still works on my PC before release (the file move touches shared code). Passed 2026-11-29: the tests, a 1.7.0 install updated with a copy of my real files, and a round of real dictation
- [ ] ~~Release 1.8.0 through the AUR~~ Postponed 2026-12-05: AUR registration is still closed, so the Linux port ships in 2.0.0 with the AppImage, and the AUR gets a `-bin` package later (see Real installers above). `scripts/prepare_aur.sh` and the `GHOSTWRITER_AS_VERSION` trick still apply then
- **Checkpoint:** a fresh install with `yay -S ghostwriter-dictation` works, and Omarchy's Update brings it up to date

## Version 1.8.0 (never released)
Linux on Omarchy: the Linux port (Phase 13) and the package. Rolled into 2.0.0 on 2026-12-05.

## Later for Linux
Linux means Omarchy only (decided 2026-12-05); other distros and desktops aren't planned.
- Transcribe while I talk, so NVIDIA's slow wake-up on Linux (about 0.2 s) is hidden

## Later
- macOS (Apple chips only): needs a Mac to test on, and Apple's $99 a year developer program to avoid "unidentified developer" warnings. Shares the window, dictionary, history, sounds, and whisper.cpp (Metal); rebuilds the hotkey (Fn/Globe works on Mac), paste, pill, menu bar icon, start at login, installer, and permission prompts. Step one, doable on Windows: split the Windows-only code from the shared code (done in Phase 13).

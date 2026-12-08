# Ghostwriter

I built Ghostwriter because I dictate a lot, and the popular dictation apps cap how many words you can use before you have to pay. Ghostwriter runs speech to text entirely on my own PC, so there are no limits and nothing leaves the machine.

Hold a hotkey, talk, let go, and the text appears wherever the cursor is.

## Status

Version 2.0.1, for Windows and for Linux on Omarchy. It's what I use every day instead of Wispr Flow. See [CHANGELOG.md](CHANGELOG.md) for what's in it and [ROADMAP.md](ROADMAP.md) for what's next.

## Install

### Windows

Download **[Ghostwriter-Setup.exe](https://github.com/Vultify/ghostwriter/releases/latest/download/Ghostwriter-Setup.exe)** and run it. It installs just for you, with no admin prompt, adds Ghostwriter to the Start menu, and starts it. The first start opens a short welcome: it downloads the speech model picked for your PC (0.15 to 1.6 GB, one time only) with a progress bar, then lets you pick your hotkey and try it out.

The setup isn't signed yet, so Windows may say it protected your PC. Click **More info**, then **Run anyway**.

**Updating:** right click the ghost in the tray and choose **Check for updates**, or use the button at the bottom of the window's sidebar. It downloads the new setup, checks it against the release's checksum, and installs it, and Ghostwriter starts again in the tray. Your dictionary, settings, and history are kept.

**Uninstalling:** Settings > Apps > Installed apps > Ghostwriter > Uninstall. It asks whether to remove your files and the speech model too, or keep them for a later install.

**Installed with the old PowerShell command?** Check for updates moves you to the setup by itself. Your files come along, and the old `Ghostwriter` folder in your user folder is removed.

Ghostwriter runs on any graphics card (NVIDIA, AMD, Intel, and graphics built into the processor) with whisper.cpp, and picks a speech model tier to match it:

| Tier | For | Model | Download |
|---|---|---|---|
| **Phantom** | High-end PCs | Whisper large-v3-turbo | 1.6 GB |
| **Spirit** | Laptops and mid-range PCs | Whisper large-v3-turbo, compressed | 0.6 GB |
| **Wisp** | Older or low-power PCs | Whisper base.en | 0.15 GB |

PCs with an NVIDIA card start on Phantom. Everything else starts on Wisp, so the first dictation works within a minute, then times itself on a short clip and moves up in the background while the next tier would still feel quick. You can pick a tier yourself in Settings.

### Omarchy (Linux)

Ghostwriter on Linux is made for Omarchy. Paste this into a terminal:

```
mkdir -p ~/Applications && curl -fLo ~/Applications/Ghostwriter-x86_64.AppImage https://github.com/Vultify/ghostwriter/releases/latest/download/Ghostwriter-x86_64.AppImage && chmod +x ~/Applications/Ghostwriter-x86_64.AppImage && setsid -f ~/Applications/Ghostwriter-x86_64.AppImage
```

That downloads Ghostwriter as one file into `~/Applications`, lets it run, and starts it on its own, so the terminal can be closed. The first start adds Ghostwriter to Omarchy's app launcher, downloads the speech model picked for your PC (0.15 to 1.6 GB, one time only), puts its panel in the bar, and adds Ghostwriter to Omarchy's dictation menu. Pick it there, under **Setup > Defaults > Dictation**, and Omarchy's own keys run it: hold Right Alt to talk, or press Alt + Space to start and stop hands free.

**Updating:** click **Check for updates** in Ghostwriter's menu. It downloads the new AppImage, checks it against the release's checksum, and starts again. It dictates with whisper.cpp on every graphics card, and your settings, dictionary, and history live in `~/.local/share/ghostwriter`. The rest of this page is written for Windows. The features are the same on Omarchy; where it says Start menu or tray, think app launcher and bar.

## Usage

Open the Start menu, type **Ghostwriter**, and press Enter. The Ghostwriter window opens, and the ghost in the system tray means it's running. Closing the window keeps Ghostwriter running in the tray; click the ghost to open the window again. Only one copy runs at a time; starting it again just opens the window.

Hold the hotkey, talk, and let go. The text is pasted where your cursor is, and whatever was on your clipboard is put back right after. The hotkey is **Right Alt**, or **Right Ctrl** on keyboards where Right Alt is AltGr (it types characters like @ and € there), and you can change it in Settings.

For longer stretches, **double tap the hotkey** to lock recording on and talk hands free. Tap it once more to stop and paste. A quick single tap on its own does nothing, and recording stops by itself after 15 minutes (you can pick 5, 15, or 30) in case it gets left on. Hands free can be turned off in Settings.

- A ghost icon in the system tray shows Ghostwriter is running, and turns red while it listens.
- A small pill at the bottom of the screen shows a live mic level while you talk, then dots while it types. In hands free mode its red dot becomes a stop square.
- A short sound plays when listening starts and stops (pick Soft, Glass, Bubble, Wood, Tap, or Chime in Settings). Locking on plays it twice.
- While it listens, other apps' sound (music, videos, games, calls) drops to 10% of its volume and comes back when you stop, so nothing talks over you. In Settings you can pick 50% or 30% instead, mute it, or keep it playing.

## The window

- **Home:** your hotkey with a mic test, your word and dictation counts, your latest dictations, and quick switches for sounds, hands free, and the mic
- **History:** everything you've dictated, grouped by day, with search, a filter for each app you use most, and a copy button on each one
- **Dictionary:** add and remove words and fixes
- **Settings:** hotkey, hands free and when it stops, microphone with a live test meter, speech model tier (Phantom, Spirit, or Wisp, with the one Ghostwriter picked for your PC marked Recommended), light or dark theme (or follow Windows), six sound styles to pick from (or no sound), the listening pill on or off, how loud other sounds play while you talk (keep playing, 50%, 30%, 10%, or mute), start with Windows, saving history on or off, and buttons to open the log and the folder
- **Check for updates** at the bottom of the sidebar

The tray menu (right click the ghost) has the hotkey, mic, and sounds too, plus Quit. Changes apply right away and are saved to `settings.json`. The log is at `logs/ghostwriter.log`; it records how long each dictation took, never what you said. These files, your dictionary, and your history live in `%APPDATA%\Ghostwriter` on Windows, and in `~/.local/share/ghostwriter` on Linux.

History is saved in `history.db` with your other files and never leaves your PC. Turn it off in Settings to stop saving new dictations, and **Clear history** on the History page deletes everything saved so far.

The window uses Microsoft WebView2, which comes with Windows 11 and Microsoft Edge.

## Dictionary

`dictionary.txt` is your own list of names and terms for Ghostwriter to spell right. It starts as a copy of `dictionary.example.txt`, which has common app names like GitHub and VS Code, and from there it's yours to edit; updates never touch it. Edit it on the window's Dictionary page, or as a text file with **Edit as text**; changes apply to the next dictation, no restart needed.

```
Your Business Name
Jayson
my sequel -> MySQL
```

A plain line is a word to spell right. A line with `->` is a fix: what Whisper hears on the left (several versions split by commas), what you want on the right. Fixes ignore capital letters and work with or without spaces, hyphens, or commas between the words.

## Working on Ghostwriter

In a git checkout on Windows, run `install.bat` once. It sets up Python, the exact tested packages, and whisper.cpp inside the checkout. Then start Ghostwriter from there, with the log printed as you go (add `--tray` to start without the window):

```
.venv\Scripts\python -m ghostwriter
```

Quit an installed Ghostwriter first, since only one copy runs at a time. A checkout keeps its settings, dictionary, and history in its own folder, apart from an installed copy's, and updates with `git pull`.

## Tests

The test tools aren't part of the app, so add them once (and again after running `install.bat`, which keeps only the packages Ghostwriter itself needs):

```
.tools\uv.exe pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
```

Then run the tests:

```
.venv\Scripts\python -m pytest tests
```

The tests briefly use the clipboard (and put it back) and pop up a small test window to paste into. Leave the PC alone for the minute or so they take; if another window grabs focus, the paste tests fail on purpose rather than type into it.

## Building the Windows setup

```
powershell -ExecutionPolicy Bypass -File scripts\build_setup.ps1
```

That builds `Ghostwriter-Setup.exe` in `.tools\setup`, with its own Python, the exact tested packages, and whisper.cpp. It needs uv, and downloads [Inno Setup](https://jrsoftware.org/isinfo.php) into `.tools\` by itself. Build releases from a clean checkout.

## Building the AppImage

`JOBS=4 scripts/build_appimage.sh` builds `Ghostwriter-x86_64.AppImage` in `.tools/appimage`, with its own Python, the exact tested packages, and whisper.cpp built with Vulkan. It runs on Omarchy's own GTK, WebKitGTK, PipeWire, and graphics drivers, which every Omarchy install has. Build releases from a clean checkout.

## Building whisper.cpp

whisper.cpp doesn't publish a Vulkan build for Windows, so I build it myself and attach it to a GitHub release, where the setup build and `install.bat` download it from. Building needs CMake, the Visual Studio C++ build tools, and the [Vulkan SDK](https://vulkan.lunarg.com/sdk/home):

```
powershell -ExecutionPolicy Bypass -File scripts\build_whisper_cpp.ps1
```

That puts the server in `.whisper-cpp\` and a zip in `.tools\`, which goes on the GitHub prerelease named after the whisper.cpp version (like `whisper-cpp-v1.9.5`). A new build also needs its version and the zip's SHA-256 updated in `install.bat`, which checks every download against it.

## Package versions

Installs get the exact package versions the tests passed with, from `requirements-windows.lock`, each package checked against its checksum. To move to newer packages, update the workshop's `.venv`, run the tests, then write a new lock file from it:

```
powershell -ExecutionPolicy Bypass -File scripts\lock_requirements.ps1
```

## How it works

- Speech to text: Whisper models (large-v3-turbo full size or compressed, or base.en, depending on the tier), run by [whisper.cpp](https://github.com/ggml-org/whisper.cpp) through Vulkan on any graphics card. whisper.cpp runs as a small local server that closes with Ghostwriter.
- A low level keyboard hook catches the hotkey (Right Alt by default) and hides it from the app in front
- Pastes with the clipboard and Ctrl+V, then restores your clipboard and keeps dictations out of Win+V history
- The mic only opens while you're dictating, and recording ends as soon as you go quiet after letting go
- A custom dictionary teaches it names and words it would otherwise miss
- The window is its own small program built with [pywebview](https://pywebview.flowrl.com/), so closing it frees its memory and it can never interrupt dictation
- Nothing goes online after the first model download, except when you choose Check for updates

## Requirements

- Windows 10 or 11
- A graphics card: NVIDIA (built and tested on an RTX 4090), or AMD or Intel with Vulkan drivers. Graphics built into the processor work too, on Wisp: about 0.6 s for a 6 second dictation on a basic Intel UHD 770. Without any usable graphics, Ghostwriter falls back to the processor and lets you know, but each dictation takes 10 seconds or more.
- On Windows: a processor with AVX2 (most from 2013 on), which the whisper.cpp engine needs
- Disk: about 0.2 GB for Ghostwriter plus the speech model, 0.15 to 1.6 GB depending on the tier

## License

MIT. See [LICENSE](LICENSE).

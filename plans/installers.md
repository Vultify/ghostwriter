# Plan: real installers (setup .exe and AppImage)

Planned 2026-12-05, not started. Comes after the speech model tiers (plans/model-tiers.md), because dropping faster-whisper takes about 1.3 GB of NVIDIA files out of what has to ship.

## Goal

Ghostwriter installs like a normal app on both systems, from one prebuilt release, with two ways in:

| | Windows | Linux (Omarchy) |
|---|---|---|
| Download from my site or GitHub | `Ghostwriter-Setup.exe` | `Ghostwriter-x86_64.AppImage` |
| Install by command | winget (later, optional) | `yay -S ghostwriter-dictation-bin` (once AUR registration reopens) |

The one-line PowerShell command and `install.bat` stop being how people install: they look like a developer setup, and they leave a developer-style folder behind.

## Decisions

- **Version 2.0.0** carries the Linux port, the tiers, and both installers. The AUR publish follows whenever registration reopens.
- **Unsigned for now.** New users see Windows' SmartScreen warning (More info, Run anyway). Signing can be added later without changing anything else.
- **The speech model still downloads on first run**, since the tier depends on the PC.
- **Built on my own machines by scripts**, like whisper.cpp: the .exe on my Windows PC, the AppImage on Omarchy. Never in GitHub Actions.
- vultify.dev's download buttons link to GitHub's `releases/latest/download/Ghostwriter-Setup.exe` and `.../Ghostwriter-x86_64.AppImage`, which always serve the newest release. The buttons are built in the vultify.dev project.

## Windows: setup .exe

- Made with **Inno Setup** (free, the standard tool), from a script in `scripts/`.
- The file names carry no version (decided 2026-12-05), so `releases/latest/download/Ghostwriter-Setup.exe` is one link that always works. The version lives inside: the .exe's file properties, the setup screens, and Installed apps.
- Inside: Python 3.11, the exact packages from `requirements-windows.lock`, Ghostwriter, and whisper.cpp. Size to be measured (a guess is 100 to 200 MB).
- Installs **per user, no admin prompt**, into `%LOCALAPPDATA%\Programs\Ghostwriter` (like VS Code and Discord).
- My files (settings, dictionary, history, logs, app icons) move to `%APPDATA%\Ghostwriter`, the way Linux moved them to `~/.local/share/ghostwriter`. Reuse `user_files.move_into_place`.
- Shows up in **Settings > Apps > Installed apps** with Uninstall; uninstalling asks whether to keep my files.
- Start menu entry and Start with Windows keep working.
- **Check for updates** downloads the newest setup .exe from the latest GitHub release and runs it silently after Ghostwriter quits, then starts it again.
- **`get.ps1` becomes a bridge**, not deleted: copies installed with 1.7.0 run it from Check for updates. It downloads the setup .exe, runs it, and moves the old `~\Ghostwriter` files across. Remove it once nobody can be on 1.7.0 anymore.
- `install.bat` turns into a developer setup script for the workshop folder only; the README stops mentioning it for normal installs.
- Copies started from Claude on Windows write into a sandbox, so the real install checks are mine to run.

## Linux: AppImage

- Uses the newer AppImage runtime, which doesn't need `fuse2` (Omarchy ships only `fuse3`).
- Inside: Python 3.11, the exact packages, Ghostwriter, and whisper.cpp built with Vulkan.
- Packing WebKitGTK (the app window) and gtk4-layer-shell (the pill) is the hard part: WebKitGTK is large and tied to the graphics driver, where NVIDIA already crashed once. Plan: try packing them; if that's fragile, leave them to the system and have Ghostwriter show the one `pacman` line it needs when one is missing.
- First start adds the launcher entry, bar panel, and Omarchy dictation commands itself (in `~/.local/share` and `~/.local/bin`), as the git checkout already does.
- Check for updates downloads the new AppImage and swaps it in over the old one.
- Test on a fresh Omarchy install, not only my set-up PCs.

## AUR, later

When registration reopens, publish `ghostwriter-dictation-bin`, which installs the same prebuilt release instead of compiling whisper.cpp on the user's machine (about 30 minutes on my laptop). That's how Omarchy's Superwhisper and Voxtype packages work. Omarchy's Update keeps it current from then on.

## Testing

- Windows: fresh install on my PC, the 1.7.0 copy updating through the `get.ps1` bridge with a copy of my real files, uninstall (keep and don't keep my files), Check for updates from one build to a newer one.
- Linux: the AppImage on a fresh Omarchy install, on my main PC with NVIDIA and again forced onto its built-in Intel graphics.
- A friend's AMD or Intel PC still needs a try.

## Docs

README (both installs, no more one-line command), CHANGELOG, ROADMAP, and the project notes.

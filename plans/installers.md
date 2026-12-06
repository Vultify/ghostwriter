# Plan: real installers (setup .exe and AppImage)

Planned 2026-12-05, not started. Comes after the speech model tiers (plans/model-tiers.md), because dropping faster-whisper takes about 1.3 GB of NVIDIA files out of what has to ship.

## Goal

Ghostwriter installs like a normal app on both systems, from one prebuilt release, with two ways in:

| | Windows | Linux (Omarchy) |
|---|---|---|
| Download from my site or GitHub | `Ghostwriter-Setup.exe` | `Ghostwriter-x86_64.AppImage` |
| Install by command | winget (later, optional) | One pasted line now; `yay -S ghostwriter-dictation-bin` once AUR registration reopens |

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

## Linux means Omarchy

Decided 2026-12-05: Ghostwriter on Linux is for Omarchy only, with no plans for other distros or desktops. I can't test them, and Ghostwriter leans on Omarchy's parts (Hyprland for pasting, its bar, its dictation keys). The built AppImage also needs Arch's current system libraries (glibc 2.43), so it wouldn't start on Ubuntu or Fedora anyway.

Three ways in, in order:

1. **Now: the AppImage.** One pasted line downloads it into `~/Applications`, makes it runnable, and starts it. No password, and Check for updates in the app keeps it current.
2. **Later: the AUR.** `yay -S ghostwriter-dictation-bin` once AUR registration reopens, installing the same prebuilt release. Omarchy's Update then keeps it current with the rest of the system.
3. **Stretch goal: Omarchy's own dictation menu.** Ask Omarchy's maintainers to list Ghostwriter next to Superwhisper and Voxtype (`omarchy-install-dictation-ghostwriter` and a package in Omarchy's repo), so it installs with one click.

Double-clicking a downloaded AppImage doesn't work on Omarchy: browsers save it without permission to run, and Omarchy's file manager (Folio) doesn't open AppImages. That's why the install is a pasted line.

## Linux: AppImage

Built 2026-12-05 (`scripts/build_appimage.sh`, about 89 MB).

- Uses the newer AppImage runtime, which needs only `fusermount3` (Omarchy has `fuse3`, not `fuse2`).
- Inside: Python 3.11, the exact packages, Ghostwriter, and whisper.cpp built with Vulkan. GTK, WebKitGTK, gtk4-layer-shell, PortAudio, PipeWire, and Vulkan come from Omarchy, which has them all on a fresh install (Aether, the share picker, and ffmpeg pull them in).
- The first start from anywhere else moves it into `~/Applications` and starts again from there. Every start points the launcher entry, Start at login, `ghostwriter-dictation` and Omarchy's dictation commands (in `~/.local/bin`), and the bar panel's Start at that file, since the folder it runs from is temporary.
- A second start while one is running opens the window and waits for it to close, since the window runs from that second copy's temporary folder.
- Check for updates downloads the new AppImage beside it, checks it against the checksum GitHub publishes for release files, swaps it in, and starts it again.
- Omarchy's bar keeps the panel code it loaded at login, so an update that changes the panel restarts the bar once.
- Test on a fresh Omarchy install, not only my set-up PCs.

## AUR, later

When registration reopens, publish `ghostwriter-dictation-bin`, which installs the same prebuilt release instead of compiling whisper.cpp on the user's machine (about 30 minutes on my laptop). That's how Omarchy's Superwhisper and Voxtype packages work. Omarchy's Update keeps it current from then on.

## Testing

- Windows: fresh install on my PC, the 1.7.0 copy updating through the `get.ps1` bridge with a copy of my real files, uninstall (keep and don't keep my files), Check for updates from one build to a newer one.
- Linux: the AppImage on a fresh Omarchy install, on my main PC with NVIDIA and again forced onto its built-in Intel graphics.
- A friend's AMD or Intel PC still needs a try.

## Docs

README (both installs, no more one-line command), CHANGELOG, ROADMAP, and the project notes.

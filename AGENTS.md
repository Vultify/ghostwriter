# Ghostwriter

Shared notes for coding assistants working on this repository.

Merge mode: hands-off

Pull requests merge on their own once the test check passes and the review is clean. Anything that needs a live check by voice still waits for my check before it merges. Hands-off doesn't cover the long-running pull requests that hand work between my Windows and Omarchy machines, or releases: those wait for my yes.

Tests: `python -m pytest tests`. CI runs them on Windows; tests that need an NVIDIA card or the whisper.cpp server skip themselves there. Don't run them while Ghostwriter is in use: their keyboard hooks take over the dictation hotkey and they borrow the clipboard.

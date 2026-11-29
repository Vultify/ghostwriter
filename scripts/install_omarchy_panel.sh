#!/usr/bin/env bash
# Links this checkout's panel into Omarchy's bar in place of whatever panel is there, just after the tray, and hides
# Ghostwriter's own tray icon there. Ghostwriter sets its panel up by itself when it starts (omarchy_setup.py); this is
# for a developer who wants this checkout's panel over another copy's. Other desktops keep the tray icon.
set -euo pipefail

project=$(cd "$(dirname "$0")/.." && pwd)
cd "$project"
exec .venv/bin/python -m ghostwriter.linux.omarchy_setup --link

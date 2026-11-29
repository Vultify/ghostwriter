#!/usr/bin/env bash
# Writes requirements-linux.lock, which the Arch package installs from: the exact versions, with checksums, of every
# package in requirements.txt. The versions come from this folder's .venv, so a lock only ever holds what the tests
# just passed with. Run it before a release, after updating the venv on purpose:
#
#   scripts/lock_requirements.sh
#
# VENV picks another folder's venv, like the main checkout's when this one is a worktree.

set -euo pipefail

project="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
venv="${VENV:-$project/.venv}"
uv="$project/.tools/uv"
[[ -x $uv ]] || uv=uv
tested=$(mktemp)
trap 'rm -f "$tested"' EXIT

cd "$project"
"$uv" pip freeze --python "$venv/bin/python" > "$tested"
# No notes on where each package came from, since that names a temp file on this PC.
"$uv" pip compile requirements.txt --output-file requirements-linux.lock --python-version 3.11 \
    --python-platform x86_64-unknown-linux-gnu --generate-hashes --constraint "$tested" \
    --custom-compile-command scripts/lock_requirements.sh --no-annotate --quiet
echo "Wrote requirements-linux.lock"

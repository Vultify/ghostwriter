#!/usr/bin/env bash
# Builds Ghostwriter-x86_64.AppImage from this checkout: one file with its own Python, the exact
# tested packages, Ghostwriter, and whisper.cpp built with Vulkan. It goes on each GitHub release under that name.
#
#   JOBS=4 scripts/build_appimage.sh
#
# It builds in .tools/appimage and leaves the AppImage there. Building needs what scripts/build_whisper_cpp.sh needs,
# plus PyGObject's build headers (glib2, cairo, gobject-introspection, gcc, pkgconf), which Arch has already.
# The AppImage runs on Omarchy's own GTK, WebKitGTK, gtk4-layer-shell, PipeWire, and Vulkan, which a fresh Omarchy
# install has, so it doesn't carry them.
#
# GHOSTWRITER_AS_VERSION=1.9.9 builds it calling itself that version, so Check for updates on it finds the real
# release and runs the whole update. JOBS builds whisper.cpp with fewer processor cores.

set -euo pipefail

project="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
build="$project/.tools/appimage"
appdir="$build/AppDir"
output="$build/Ghostwriter-x86_64.AppImage"
# The same Python and whisper.cpp as the Arch package.
python_version=$(sed -n 's/^_python=\([0-9.]*\).*/\1/p' "$project/packaging/arch/PKGBUILD")
whisper_version=v$(sed -n 's/^_whisper=\([0-9.]*\).*/\1/p' "$project/packaging/arch/PKGBUILD")
# AppImage's own tools, pinned and checked. The runtime is the newer one that needs only fusermount3, which Omarchy
# has; older AppImages need fuse2, which it doesn't.
appimagetool_url=https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage
appimagetool_sha256=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
runtime_url=https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64
runtime_sha256=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d
uv="$project/.tools/uv"
[[ -x $uv ]] || uv=uv

fetch() {  # url, sha256, file: downloaded once, and refused unless it matches
  if [[ ! -f $3 ]] || ! echo "$2  $3" | sha256sum --quiet -c - 2>/dev/null; then
    curl -fsSL -o "$3.part" "$1"
    echo "$2  $3.part" | sha256sum --quiet -c - || { rm -f "$3.part"; echo "$1 didn't match its checksum" >&2; exit 1; }
    mv "$3.part" "$3"
  fi
}

mkdir -p "$build"
fetch "$appimagetool_url" "$appimagetool_sha256" "$build/appimagetool"
fetch "$runtime_url" "$runtime_sha256" "$build/runtime-x86_64"
chmod +x "$build/appimagetool"

# Ghostwriter itself: the files git knows about, uncommitted ones included so a change can be tried before it's
# committed. A release must be built from a clean checkout, so this says when it isn't.
rm -rf "$appdir" "$build/source"
mkdir -p "$appdir" "$build/source"
if [[ -n $(git -C "$project" status --porcelain) ]]; then
  echo "Note: building with uncommitted changes. Build a release from a clean checkout." >&2
fi
(cd "$project" && git ls-files -z --cached --others --exclude-standard | xargs -0 -I{} sh -c '[ -e "$1" ] && printf "%s\0" "$1"' _ {} \
  | tar -c --null -T - -f -) | tar -x -C "$build/source"
if [[ -n ${GHOSTWRITER_AS_VERSION:-} ]]; then
  sed -i "s/^__version__ = \".*\"$/__version__ = \"$GHOSTWRITER_AS_VERSION\"/" "$build/source/ghostwriter/__init__.py"
fi
version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$build/source/ghostwriter/__init__.py")
cp -a "$build/source/ghostwriter" "$build/source/dictionary.example.txt" "$build/source/LICENSE" "$appdir/"

# Its own Python, with the exact package versions the tests passed with, each checked against its checksum.
export UV_CACHE_DIR="$build/uv-cache" UV_PYTHON_INSTALL_DIR="$build/uv-python" UV_PYTHON_INSTALL_BIN=0
export PYTHONDONTWRITEBYTECODE=1  # compiled once at the end, with the AppImage's own paths
"$uv" python install --quiet "$python_version"
python_home=$(dirname "$(dirname "$("$uv" python find --managed-python "$python_version")")")
cp -a "$python_home/." "$appdir/python/"
"$uv" pip sync --quiet --python "$appdir/python/bin/python3" --break-system-packages --require-hashes \
  "$build/source/requirements-linux.lock"
# The helper commands pip installed name this build's Python, Python's own tests are never run, and neither is used.
find "$appdir/python/bin" -mindepth 1 ! -name 'python*' -delete
rm -rf "$appdir/python/lib/python3.11/test" "$appdir/python/lib/python3.11/idlelib"

# The speech engine, built for every graphics card through Vulkan, with the same settings as a checkout's.
WHISPER_CPP_OUTPUT="$appdir/.whisper-cpp" bash "$project/scripts/build_whisper_cpp.sh" "$whisper_version"
rm "$appdir/.whisper-cpp/whisper-cli"  # only the server is used

# What starts it: Ghostwriter's own Python, from the AppImage's folder so it finds the ghostwriter package there.
cat > "$appdir/AppRun" <<'EOF'
#!/bin/sh
# Starts Ghostwriter with its own Python. Ghostwriter knows it's an AppImage from the APPIMAGE and APPDIR variables
# the AppImage runtime sets.
here="$(dirname "$(readlink -f "$0")")"
cd "$here" || exit 1
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
exec "$here/python/bin/python3" -m ghostwriter "$@"
EOF
chmod +x "$appdir/AppRun"

# The launcher entry and icon the AppImage format wants at its top. Ghostwriter writes its own entry when it starts.
(cd "$appdir" && ./python/bin/python3 - <<'EOF'
from pathlib import Path
from PIL import Image
from ghostwriter.linux import omarchy_dictation, shortcuts

Path(shortcuts.ENTRY_NAME).write_text(shortcuts.entry_text([omarchy_dictation.INSTALLED_LAUNCHER]), encoding="utf-8")
with Image.open(shortcuts.ICON_PATH) as icon:
    icon.ico.getimage((256, 256)).save(f"{shortcuts.APP_ID}.png")
EOF
)
ln -sf io.github.vultify.Ghostwriter.png "$appdir/.DirIcon"

# Compiled now, since Python can't save compiled files inside a running AppImage. -s and -p record the paths as they
# are inside it.
"$appdir/python/bin/python3" -m compileall -q -f -j 0 -s "$appdir" -p / \
  "$appdir/ghostwriter" "$appdir/python/lib/python3.11"

rm -f "$output"
if ! ARCH=x86_64 VERSION="$version" APPIMAGE_EXTRACT_AND_RUN=1 "$build/appimagetool" --no-appstream \
    --runtime-file "$build/runtime-x86_64" "$appdir" "$output" > "$build/appimagetool.log" 2>&1; then
  cat "$build/appimagetool.log" >&2
  exit 1
fi
echo "Built Ghostwriter $version: $output ($(du -h "$output" | cut -f1))"

#!/usr/bin/env bash
# Gets the package ready for the AUR once a version's tag is on GitHub:
#
#   scripts/prepare_aur.sh [folder]
#
# It downloads the tag's tarball, checks the tag is the version packaging/arch/PKGBUILD names, puts the tarball's
# checksum in place of SKIP in a copy of the PKGBUILD, and writes the .SRCINFO the AUR needs beside it. The folder
# (.tools/aur by default) is the AUR's git repository for the package. It never pushes: the commands to do that are
# printed at the end. GHOSTWRITER_AUR_TARBALL uses a local tarball instead of the download, for tests.

set -euo pipefail

project="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pkgbuild="$project/packaging/arch/PKGBUILD"
pkgname=$(sed -n 's/^pkgname=//p' "$pkgbuild")
pkgver=$(sed -n 's/^pkgver=//p' "$pkgbuild")
url=$(sed -n 's/^url="\(.*\)"$/\1/p' "$pkgbuild")
out="${1:-$project/.tools/aur}"
aur_remote="ssh://aur@aur.archlinux.org/$pkgname.git"

fail() {
  echo "$1" >&2
  exit 1
}

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tarball="$work/$pkgname-$pkgver.tar.gz"
if [[ -n ${GHOSTWRITER_AUR_TARBALL:-} ]]; then
  cp "$GHOSTWRITER_AUR_TARBALL" "$tarball"
else
  curl -fsSL -o "$tarball" "$url/archive/refs/tags/v$pkgver.tar.gz" \
    || fail "Couldn't download the v$pkgver tag from GitHub. Push the tag first."
fi

# The AUR's PKGBUILD must be the one in the tag, and the tag must be the version it names, or Check for updates would
# compare against the wrong number.
tagged="ghostwriter-$pkgver"
tar -xzf "$tarball" -C "$work" "$tagged/ghostwriter/__init__.py" "$tagged/packaging/arch/PKGBUILD" \
  || fail "The tarball has no $tagged folder, so it isn't version $pkgver."
grep -q "^__version__ = \"$pkgver\"$" "$work/$tagged/ghostwriter/__init__.py" \
  || fail "The v$pkgver tag's ghostwriter/__init__.py doesn't say version $pkgver."
cmp -s "$work/$tagged/packaging/arch/PKGBUILD" "$pkgbuild" \
  || fail "packaging/arch/PKGBUILD changed after the v$pkgver tag. Publish the tagged one, or tag again."

checksum=$(sha256sum "$tarball" | cut -d' ' -f1)
mkdir -p "$out"
# The release's checksum line is the first SKIP; whisper.cpp's is already filled in.
sed "0,/'SKIP'/s//'$checksum'/" "$pkgbuild" > "$out/PKGBUILD"
grep -q "'SKIP'" "$out/PKGBUILD" && fail "The PKGBUILD still says SKIP after filling in the checksum."
(cd "$out" && makepkg --printsrcinfo > .SRCINFO)

if [[ ! -d "$out/.git" ]]; then
  git -C "$out" init -q -b master  # the AUR only takes master
  git -C "$out" remote add origin "$aur_remote"
fi

if command -v namcap > /dev/null; then
  echo "namcap's notes on the PKGBUILD (none is best):"
  namcap "$out/PKGBUILD" || true
else
  echo "namcap isn't installed, so the PKGBUILD wasn't checked (sudo pacman -S namcap)."
fi

cat <<EOF

Ready in $out: PKGBUILD and .SRCINFO for $pkgname $pkgver (release checksum $checksum).
To publish it:

  cd $out
  git add PKGBUILD .SRCINFO
  git commit -m "Ghostwriter $pkgver"
  git push origin master
EOF

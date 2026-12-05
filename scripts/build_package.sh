#!/usr/bin/env bash
# Builds the Arch package from this checkout's last commit, to try it before a release:
#
#   scripts/build_package.sh
#   sudo pacman -U <the package file it names>
#
# packaging/arch/PKGBUILD downloads the release from GitHub; here it gets a tarball of HEAD under the same name, with
# that tarball's checksum, so whisper.cpp's download is still checked. It builds in .tools/package.
#
# GHOSTWRITER_AS_VERSION=1.7.9 builds it calling itself that version, app included, so Check for updates on it finds
# the real release on the AUR and runs the whole update. JOBS builds whisper.cpp with fewer processor cores.

set -euo pipefail

project="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
build="$project/.tools/package"
pkgname=$(sed -n 's/^pkgname=//p' "$project/packaging/arch/PKGBUILD")
pkgver=${GHOSTWRITER_AS_VERSION:-$(sed -n 's/^pkgver=//p' "$project/packaging/arch/PKGBUILD")}
tarball="$build/$pkgname-$pkgver.tar.gz"

mkdir -p "$build"
rm -rf "$build/src" "$build/pkg"
if [[ -n ${GHOSTWRITER_AS_VERSION:-} ]]; then
  staging=$(mktemp -d)
  trap 'rm -rf "$staging"' EXIT
  git -C "$project" archive --format=tar --prefix="ghostwriter-$pkgver/" HEAD | tar -x -C "$staging"
  sed -i "s/^__version__ = \".*\"$/__version__ = \"$pkgver\"/" "$staging/ghostwriter-$pkgver/ghostwriter/__init__.py"
  tar -czf "$tarball" -C "$staging" "ghostwriter-$pkgver"
else
  git -C "$project" archive --format=tar.gz --prefix="ghostwriter-$pkgver/" -o "$tarball" HEAD
fi
checksum=$(sha256sum "$tarball" | cut -d' ' -f1)
# The release's checksum line is the first one; this tarball's goes in its place.
sed -e "0,/'SKIP'/s//'$checksum'/" -e "s/^pkgver=.*/pkgver=$pkgver/" "$project/packaging/arch/PKGBUILD" \
  > "$build/PKGBUILD"
cd "$build"
makepkg --force --cleanbuild "$@"
echo "Built $(ls -t "$build"/"$pkgname"-"$pkgver"-*.pkg.tar.zst | head -1)"

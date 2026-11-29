#!/usr/bin/env bash
# Builds the Arch package from this checkout's last commit, to try it before a release:
#
#   scripts/build_package.sh
#   sudo pacman -U <the package file it names>
#
# packaging/arch/PKGBUILD downloads the release from GitHub; here it gets a tarball of HEAD under the same name, with
# that tarball's checksum, so whisper.cpp's download is still checked. It builds in .tools/package.

set -euo pipefail

project="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
build="$project/.tools/package"
pkgname=$(sed -n 's/^pkgname=//p' "$project/packaging/arch/PKGBUILD")
pkgver=$(sed -n 's/^pkgver=//p' "$project/packaging/arch/PKGBUILD")
tarball="$build/$pkgname-$pkgver.tar.gz"

mkdir -p "$build"
rm -rf "$build/src" "$build/pkg"
git -C "$project" archive --format=tar.gz --prefix="ghostwriter-$pkgver/" -o "$tarball" HEAD
checksum=$(sha256sum "$tarball" | cut -d' ' -f1)
# The release's checksum line is the first one; this tarball's goes in its place.
sed "0,/'SKIP'/s//'$checksum'/" "$project/packaging/arch/PKGBUILD" > "$build/PKGBUILD"
cd "$build"
makepkg --force --cleanbuild "$@"
echo "Built $(ls -t "$build"/"$pkgname"-"$pkgver"-*.pkg.tar.zst | head -1)"

"""Getting the package ready for the AUR from a release tag: the tag's checksum in place of SKIP, the .SRCINFO the AUR
needs, and a refusal when the tag isn't the version the PKGBUILD names."""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile

import pytest

if sys.platform != "linux":  # skipped here rather than in conftest, so a Linux-only change stays out of shared files
    pytest.skip("Linux only", allow_module_level=True)

from ghostwriter import __version__  # noqa: E402
from ghostwriter.paths import PROJECT  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("makepkg"), reason="needs Arch's makepkg")

SCRIPT = PROJECT / "scripts" / "prepare_aur.sh"
PKGBUILD = PROJECT / "packaging" / "arch" / "PKGBUILD"
FOLDER = f"ghostwriter-{__version__}"


def _tag_tarball(tmp_path, change=None):
    """A tarball laid out like GitHub's for the release tag, made from this checkout's files, after `change` edits
    the unpacked copy."""
    staging = tmp_path / "staging"
    staging.mkdir()
    subprocess.run(f"git -C '{PROJECT}' archive --format=tar --prefix={FOLDER}/ HEAD | tar -x -C '{staging}'",
                   shell=True, check=True)
    # The working PKGBUILD is what gets published, so the tag's copy is that one.
    shutil.copy(PKGBUILD, staging / FOLDER / "packaging" / "arch" / "PKGBUILD")
    if change:
        change(staging / FOLDER)
    tarball = tmp_path / "tag.tar.gz"
    with tarfile.open(tarball, "w:gz") as archive:
        archive.add(staging / FOLDER, arcname=FOLDER)
    return tarball


def _prepare(tmp_path, tarball):
    environment = {**os.environ, "GHOSTWRITER_AUR_TARBALL": str(tarball)}
    return subprocess.run(["bash", str(SCRIPT), str(tmp_path / "aur")], env=environment, capture_output=True,
                          text=True)


def test_the_aur_gets_the_tags_checksum_and_a_srcinfo(tmp_path):
    tarball = _tag_tarball(tmp_path)
    ran = _prepare(tmp_path, tarball)
    assert ran.returncode == 0, ran.stderr
    aur = tmp_path / "aur"
    checksum = hashlib.sha256(tarball.read_bytes()).hexdigest()
    pkgbuild = (aur / "PKGBUILD").read_text(encoding="utf-8")
    assert f"sha256sums=('{checksum}'" in pkgbuild and "'SKIP'" not in pkgbuild
    srcinfo = (aur / ".SRCINFO").read_text(encoding="utf-8")
    assert f"\tpkgver = {__version__}\n" in srcinfo and f"\tsha256sums = {checksum}\n" in srcinfo
    remote = subprocess.run(["git", "-C", str(aur), "remote", "get-url", "origin"], capture_output=True, text=True)
    assert remote.stdout.strip() == "ssh://aur@aur.archlinux.org/ghostwriter-dictation.git"
    assert "git push origin master" in ran.stdout


def test_a_tag_of_another_version_is_refused(tmp_path):
    def older(folder):
        init = folder / "ghostwriter" / "__init__.py"
        init.write_text(re.sub(r'__version__ = ".*"', '__version__ = "1.7.9"', init.read_text(encoding="utf-8")),
                        encoding="utf-8")

    ran = _prepare(tmp_path, _tag_tarball(tmp_path, older))
    assert ran.returncode != 0 and "doesn't say version" in ran.stderr
    assert not (tmp_path / "aur" / "PKGBUILD").exists()


def test_a_pkgbuild_changed_after_the_tag_is_refused(tmp_path):
    def edited(folder):
        pkgbuild = folder / "packaging" / "arch" / "PKGBUILD"
        pkgbuild.write_text(pkgbuild.read_text(encoding="utf-8").replace("pkgrel=1", "pkgrel=2"), encoding="utf-8")

    ran = _prepare(tmp_path, _tag_tarball(tmp_path, edited))
    assert ran.returncode != 0 and "changed after" in ran.stderr

"""Downloading a file from Ghostwriter's latest GitHub release, checked against the checksum GitHub publishes for it.
Check for updates uses it for the Windows setup .exe and the Linux AppImage."""

import hashlib
import json
import urllib.request
from pathlib import Path

LATEST_RELEASE_URL = "https://api.github.com/repos/Vultify/ghostwriter/releases/latest"
_CHUNK = 1 << 20


def latest_asset(file_name: str, timeout: float) -> tuple[str, str]:
    """The download address and SHA-256 checksum of the latest release's file by this name."""
    request = urllib.request.Request(LATEST_RELEASE_URL, headers={"User-Agent": "Ghostwriter"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        release = json.load(response)
    for asset in release.get("assets", []):
        if asset.get("name") == file_name:
            digest = str(asset.get("digest") or "")
            if not digest.startswith("sha256:"):
                raise RuntimeError("GitHub didn't say the new version's checksum, so it wasn't downloaded")
            return asset["browser_download_url"], digest.removeprefix("sha256:")
    raise RuntimeError(f"The latest release has no {file_name}")


def download(url: str, digest: str, target: Path, timeout: float) -> None:
    """Download to target, raising if it doesn't match the checksum. The caller removes a target left behind."""
    checksum = hashlib.sha256()
    request = urllib.request.Request(url, headers={"User-Agent": "Ghostwriter"})
    with urllib.request.urlopen(request, timeout=timeout) as response, target.open("wb") as file:
        while chunk := response.read(_CHUNK):
            checksum.update(chunk)
            file.write(chunk)
    if checksum.hexdigest() != digest.lower():
        raise RuntimeError("The download didn't match the release's checksum, so it wasn't used")

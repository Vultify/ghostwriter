"""Check for updates on a copy installed by Ghostwriter-Setup.exe, and the setup's script agreeing with the code."""

import hashlib
import io
import json
import re

import pytest

from ghostwriter import models, paths, releases
from ghostwriter.windows import install

SETUP_SCRIPT = paths.PROJECT / "packaging" / "windows" / "ghostwriter.iss"
BUILD_SCRIPT = paths.PROJECT / "scripts" / "build_setup.ps1"


class FakeResponse(io.BytesIO):
    pass


@pytest.fixture
def setup_copy(tmp_path):
    folder = tmp_path / "Programs" / "Ghostwriter"
    folder.mkdir(parents=True)
    (folder / paths.SETUP_MARKER).write_text("2.0.0", encoding="ascii")
    return folder


@pytest.fixture
def github(monkeypatch):
    """A pretend latest release whose setup .exe has this body and checksum, and a record of what gets started."""
    started = []
    monkeypatch.setattr(install.subprocess, "Popen", lambda args, **options: started.append(args))

    def serve(body: bytes, digest: str | None):
        asset = {"name": install.SETUP_FILE, "browser_download_url": "https://example.invalid/Ghostwriter-Setup.exe"}
        if digest is not None:
            asset["digest"] = digest
        release = json.dumps({"tag_name": "v9.0.0", "assets": [asset]}).encode()
        monkeypatch.setattr(releases.urllib.request, "urlopen",
                            lambda request, timeout: FakeResponse(release if "api.github" in request.full_url else body))
        return started

    return serve


def test_an_update_runs_the_matching_setup_silently(github, setup_copy, tmp_path):
    body = b"the new setup"
    started = github(body, "sha256:" + hashlib.sha256(body).hexdigest())
    earlier = tmp_path / "update" / "earlier"
    earlier.mkdir(parents=True)
    (earlier / install.SETUP_FILE).write_bytes(b"the last update's setup")
    install.start_update(setup_copy, download_folder=tmp_path / "update")
    [setup] = (tmp_path / "update").glob(f"*/{install.SETUP_FILE}")  # the earlier one is cleared away
    assert setup.read_bytes() == body
    assert started == [[str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]]


def test_a_download_that_doesnt_match_is_never_run(github, setup_copy, tmp_path):
    started = github(b"something else", "sha256:" + hashlib.sha256(b"the new setup").hexdigest())
    with pytest.raises(RuntimeError, match="checksum"):
        install.start_update(setup_copy, download_folder=tmp_path / "update")
    assert started == [] and not list((tmp_path / "update").glob(f"*/{install.SETUP_FILE}"))


def test_a_release_without_a_checksum_is_never_downloaded(github, setup_copy, tmp_path):
    started = github(b"the new setup", None)
    with pytest.raises(RuntimeError, match="checksum"):
        install.start_update(setup_copy, download_folder=tmp_path / "update")
    assert started == []


def test_a_copy_the_setup_didnt_install_updates_through_the_bridge(monkeypatch, tmp_path):
    """Unzipped and set up with install.bat: get.ps1 closes it, runs the setup, and notes this folder so the setup
    copy takes its files, the same way a 1.7.0 copy moves over."""
    started = []
    monkeypatch.setattr(install.subprocess, "Popen", lambda args, **options: started.append((args, options["env"])))
    monkeypatch.setattr(install.releases, "latest_asset", lambda *args: pytest.fail("the bridge downloads the setup"))
    install.start_update(tmp_path, download_folder=tmp_path / "update")
    [(args, env)] = started
    assert args[0] == "powershell" and f"irm {install.BRIDGE_URL} | iex" in args[-1]
    assert env["GHOSTWRITER_HOME"] == str(tmp_path)
    assert install.BRIDGE_URL.endswith("/main/get.ps1")


def test_the_setup_is_built_the_way_the_code_expects():
    """The setup's name, the file that marks a setup install, and the speech model folders it can remove."""
    script = SETUP_SCRIPT.read_text(encoding="utf-8")
    assert re.search(r"^OutputBaseFilename=\{#AppName\}-Setup$", script, re.M)
    assert '#define AppName "Ghostwriter"' in script and install.SETUP_FILE == "Ghostwriter-Setup.exe"
    assert f"'{paths.SETUP_MARKER}'" in BUILD_SCRIPT.read_text(encoding="utf-8")
    assert f"'{paths.OLD_INSTALL_NOTE}'" in (paths.PROJECT / "get.ps1").read_text(encoding="utf-8")
    assert paths.MODELS_DIR.parent.parent.name.lower() == "local" and paths.MODELS_DIR.parent.name == "Ghostwriter"
    assert r"DelTree(ExpandConstant('{localappdata}\{#AppName}')" in script
    for repo in (models.WHISPER_CPP_REPO, models.VAD_REPO):
        assert f"'models--{repo.replace('/', '--')}'" in script

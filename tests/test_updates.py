"""Check for updates: comparing versions, reading GitHub's answer, and every outcome of the tray menu item."""

import io
import json
import sys

import pytest

from ghostwriter import __version__, app, updates
from ghostwriter.paths import PROJECT


@pytest.mark.parametrize(("latest", "current", "newer"), [
    ("1.2.0", "1.1.0", True),
    ("1.10.0", "1.9.3", True),
    ("2.0.0", "1.99.99", True),
    ("1.1.0", "1.1.0", False),
    ("1.0.9", "1.1.0", False),
])
def test_versions_compare_by_number_not_by_text(latest, current, newer):
    assert updates.is_newer(latest, current) is newer


def test_the_latest_version_comes_from_the_github_release_tag(monkeypatch):
    reply = io.BytesIO(json.dumps({"tag_name": "v1.4.2"}).encode())
    monkeypatch.setattr(updates.urllib.request, "urlopen", lambda request, timeout: reply)
    assert updates.latest_version() == "1.4.2"


class FakeTray:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def notify(self, message: str) -> None:
        self.messages.append(message)


@pytest.fixture
def update_check(monkeypatch):
    """Run the tray's update check against a pretend GitHub and a pretend yes or no answer."""
    started = []
    monkeypatch.setattr(updates, "is_git_checkout", lambda: False)
    monkeypatch.setattr(app, "SETUP_INSTALL", True)
    monkeypatch.setattr(updates, "start_update", lambda: started.append(True))
    monkeypatch.setattr(app, "__version__", "1.1.0")
    monkeypatch.setattr(updates, "__version__", "1.1.0")

    def run(latest, answer=True):
        if isinstance(latest, Exception):
            def fail():
                raise latest
            monkeypatch.setattr(updates, "latest_version", fail)
        else:
            monkeypatch.setattr(updates, "latest_version", lambda: latest)
        monkeypatch.setattr(app.desktop, "ask_yes_no", lambda question: answer)
        tray = FakeTray()
        app.check_for_updates(tray)
        return tray.messages, bool(started)

    return run


def test_up_to_date(update_check):
    assert update_check("1.1.0") == (["You're up to date (version 1.1.0)."], False)


def test_offline_or_unreachable(update_check):
    messages, started = update_check(OSError("no internet"))
    assert messages == ["Couldn't check for updates. Check your internet connection and try again."]
    assert not started


def test_a_newer_version_updates_only_when_you_say_yes(update_check):
    # On Windows the setup downloads before anything shows, so a notice says so; the AppImage says it itself.
    downloading = ["Downloading the new version of Ghostwriter. It starts again when it's done."]
    assert update_check("1.2.0", answer=True) == (downloading if sys.platform == "win32" else [], True)


@pytest.mark.skipif(sys.platform != "win32", reason="the setup .exe is Windows only")
def test_a_windows_copy_the_setup_didnt_install_points_to_the_setup(update_check, monkeypatch):
    """Like a source ZIP set up with install.bat: it can't run the setup, so it says so before asking anything."""
    monkeypatch.setattr(app, "SETUP_INSTALL", False)
    messages, started = update_check("1.2.0")
    assert messages == ["This copy wasn't installed by Ghostwriter-Setup.exe. To update it, download the setup from "
                        "github.com/Vultify/ghostwriter/releases/latest."]
    assert not started


def test_saying_no_leaves_everything_alone(update_check):
    assert update_check("1.2.0", answer=False) == ([], False)


def test_a_git_checkout_is_never_overwritten(monkeypatch):
    monkeypatch.setattr(updates, "is_git_checkout", lambda: True)
    monkeypatch.setattr(updates, "latest_version", lambda: pytest.fail("should not go online"))
    tray = FakeTray()
    app.check_for_updates(tray)
    assert tray.messages == ["This copy of Ghostwriter is a git checkout, so update it with git pull instead."]


def test_every_place_that_states_the_version_agrees():
    """A release bumps these by hand. Check for updates compares the app's version with the package's on the AUR,
    so a package left behind is never offered, and one bumped alone is offered again after every update."""
    assert f"\npkgver={__version__}\n" in (PROJECT / "packaging" / "arch" / "PKGBUILD").read_text(encoding="utf-8")
    assert f"\nVersion {__version__}" in (PROJECT / "README.md").read_text(encoding="utf-8")
    assert f"\n## [{__version__}] - " in (PROJECT / "CHANGELOG.md").read_text(encoding="utf-8")

"""What Ghostwriter sets up in Omarchy for itself when it starts: its panel in the bar and its row in the dictation
menu. Omarchy's commands are stand-ins that write down how they were called, so the real bar never changes."""

import json
import os
import shutil
import sys

import pytest

if sys.platform != "linux":  # skipped here rather than in conftest, so a Linux-only change stays out of shared files
    pytest.skip("Linux only", allow_module_level=True)

from ghostwriter.linux import omarchy_dictation, omarchy_setup  # noqa: E402

STAND_IN = """#!/bin/sh
echo "$(basename "$0") $*" >> {calls}
case "$*" in
  "-q shell listPlugins") ;;  # quiet: the real shell prints nothing either
  "shell listPlugins") echo '[{{"id": "vultify.ghostwriter", "enabled": false}}]' ;;
  "bar get omarchy.tray pinned") echo '["Ghostwriter", "LocalSend"]' ;;
  "bar get omarchy.tray hidden") echo '[]' ;;
esac
"""


@pytest.fixture
def omarchy(tmp_path, monkeypatch):
    """Omarchy's commands and folders, all the test's own. Returns the panel's source and a reader of the calls."""
    commands = tmp_path / "bin"
    commands.mkdir()
    for name in ("omarchy", "omarchy-shell", "omarchy-restart-shell"):
        (commands / name).write_text(STAND_IN.format(calls=tmp_path / "calls"))
        (commands / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{commands}:{os.environ['PATH']}")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(omarchy_setup, "on_omarchy", lambda: True)
    source = tmp_path / "source"
    (source / "i18n").mkdir(parents=True)
    (source / "manifest.json").write_text('{"id": "vultify.ghostwriter"}')
    (source / "i18n" / "en.json").write_text("{}")

    def calls() -> list[str]:
        path = tmp_path / "calls"
        lines = [line.strip() for line in path.read_text().splitlines()] if path.exists() else []
        path.unlink(missing_ok=True)
        return lines

    return source, calls


def _set_up(tmp_path, source, link=False):
    omarchy_setup.set_up(link=link, source=source, plugins=tmp_path / "plugins", state=tmp_path / "state")
    return tmp_path / "plugins" / omarchy_setup.PLUGIN_ID


def test_the_first_start_copies_the_panel_into_the_bar_beside_the_tray(omarchy, tmp_path):
    source, calls = omarchy
    panel = _set_up(tmp_path, source)
    assert panel.is_dir() and not panel.is_symlink()
    assert (panel / "i18n" / "en.json").read_text() == "{}"
    made = calls()
    assert "omarchy plugin enable vultify.ghostwriter --after omarchy.tray" in made
    assert f"omarchy bar set omarchy.tray pinned {json.dumps(['LocalSend'])} --json" in made
    assert f"omarchy bar set omarchy.tray hidden {json.dumps(['Ghostwriter'])} --json" in made
    assert f'"{omarchy_dictation.MENU_ROW}"' in omarchy_dictation.menu_path().read_text(encoding="utf-8")


def test_later_starts_leave_the_bar_alone(omarchy, tmp_path):
    """Taken out of the bar after the first start, the panel stays out."""
    source, calls = omarchy
    _set_up(tmp_path, source)
    calls()
    _set_up(tmp_path, source)
    assert calls() == []


def test_an_update_refreshes_the_copy_and_restarts_the_bar(omarchy, tmp_path):
    source, calls = omarchy
    panel = _set_up(tmp_path, source)
    calls()
    (source / "Panel.qml").write_text("// new")
    (source / "i18n" / "en.json").write_text('{"open": "Open"}')
    _set_up(tmp_path, source)
    assert (panel / "Panel.qml").read_text() == "// new" and (panel / "i18n" / "en.json").read_text() != "{}"
    # The bar restarted, since it otherwise keeps running the old panel, but not put back in the bar.
    assert calls() == ["omarchy-restart-shell"]
    assert not any(name.name.startswith(".") for name in panel.parent.iterdir())  # no drafts left behind


def test_a_git_checkout_links_its_own_panel(omarchy, tmp_path):
    source, _ = omarchy
    panel = _set_up(tmp_path, source, link=True)
    assert panel.is_symlink() and panel.resolve() == source.resolve()


def test_a_panel_linked_by_hand_is_left_alone(omarchy, tmp_path):
    source, _ = omarchy
    elsewhere = tmp_path / "another checkout"
    elsewhere.mkdir()
    panel = tmp_path / "plugins" / omarchy_setup.PLUGIN_ID
    panel.parent.mkdir()
    panel.symlink_to(elsewhere, target_is_directory=True)
    _set_up(tmp_path, source)
    assert panel.resolve() == elsewhere.resolve()


def test_a_failing_omarchy_never_stops_ghostwriter(omarchy, tmp_path, monkeypatch):
    source, _ = omarchy
    (tmp_path / "bin" / "omarchy").write_text("#!/bin/sh\nexit 3\n")
    _set_up(tmp_path, source)  # logs it and carries on
    assert not (tmp_path / "state" / "panel-shown").exists()  # tried again on the next start


def test_off_omarchy_nothing_is_set_up(omarchy, tmp_path, monkeypatch):
    source, calls = omarchy
    monkeypatch.setattr(omarchy_setup, "on_omarchy", lambda: False)
    assert not _set_up(tmp_path, source).exists() and calls() == []


def test_a_panel_set_up_before_this_version_stays_where_it_was_put(omarchy, tmp_path):
    source, calls = omarchy
    panel = tmp_path / "plugins" / omarchy_setup.PLUGIN_ID
    shutil.copytree(source, panel)
    _answer(tmp_path, "omarchy-shell", '"enabled": false', '"enabled": true')
    _set_up(tmp_path, source)
    assert not any("plugin enable" in call or "bar set" in call for call in calls())
    assert (tmp_path / "state" / "panel-shown").exists()


def test_a_broken_link_is_replaced_with_the_packages_copy(omarchy, tmp_path):
    source, _ = omarchy
    panel = tmp_path / "plugins" / omarchy_setup.PLUGIN_ID
    panel.parent.mkdir()
    panel.symlink_to(tmp_path / "moved checkout", target_is_directory=True)
    _set_up(tmp_path, source)
    assert panel.is_dir() and not panel.is_symlink()


def test_a_tray_that_cant_answer_keeps_its_pinned_icons(omarchy, tmp_path):
    source, calls = omarchy
    _answer(tmp_path, "omarchy", "hidden\") echo '[]'", "hidden\") exit 1")
    _set_up(tmp_path, source)
    assert not any("bar set" in call for call in calls())


def test_a_broken_menu_file_still_lets_the_panel_in(omarchy, tmp_path):
    source, _ = omarchy
    omarchy_dictation.menu_path().parent.mkdir(parents=True)
    omarchy_dictation.menu_path().write_text("// no braces at all\n")
    assert _set_up(tmp_path, source).is_dir()


def _answer(tmp_path, command, old, new):
    """Change how one stand-in answers."""
    stand_in = tmp_path / "bin" / command
    text = stand_in.read_text()
    assert old in text
    stand_in.write_text(text.replace(old, new))

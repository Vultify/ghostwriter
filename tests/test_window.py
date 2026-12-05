"""The app window: what its page can ask Python for, the page itself driven in a real window, and opening it."""

import json
import time
from datetime import datetime, timedelta

import pytest
from conftest import HAS_MIC, needs_mic

from ghostwriter import startup, updates, window
from ghostwriter.history import PAGE_SIZE, History
from ghostwriter.paths import ICON_PATH, UI_DIR
from ghostwriter.settings import HOTKEYS, Settings
from ghostwriter.whisper_cpp import PROCESSOR
from ghostwriter.window import Api
from ghostwriter.windows import app_window
from ghostwriter.windows.win32 import kernel32

SYNCHRONIZE = 0x00100000  # enough access to see whether a lock exists

STARTER = "# notes stay put\nGhostwriter\n\n# a section\nsea whiz -> CIWS\n"


@pytest.fixture
def api(tmp_path):
    (tmp_path / "dictionary.txt").write_text(STARTER, encoding="utf-8")
    return Api(settings_path=tmp_path / "settings.json", dictionary_path=tmp_path / "dictionary.txt",
               history_path=tmp_path / "history.db", startup_path=tmp_path / "startup.json",
               login_folder=tmp_path / "Startup", icons_folder=tmp_path / "app-icons",
               dates_path=tmp_path / "dictionary-dates.json", tier_path=tmp_path / "tier.json")


def words_and_fixes(entries):
    return [word["text"] for word in entries["words"]], [(fix["heard"], fix["write"]) for fix in entries["fixes"]]


def test_state_has_everything_the_page_shows(api, monkeypatch):
    state = api.state()
    assert state["settings"]["theme"] == "system"
    assert state["settings"]["hands_free"] is True
    assert state["settings"]["history"] is True
    assert (state["settings"]["sound"], state["settings"]["pill"]) == ("soft", True)
    assert (state["settings"]["other_sounds"], state["otherSounds"]) == (10, [100, 50, 30, 10, 0])
    assert state["soundStyles"] == ["soft", "glass", "bubble", "wood", "tap", "chime"]
    assert state["startAtLogin"] is False
    assert (state["system"], state["appMenu"], state["pageSize"]) == ("Windows", "Start menu", PAGE_SIZE)
    assert state["firstRun"] is False
    assert state["hotkeys"] == list(HOTKEYS)
    assert state["handsFreeMinutes"] == [5, 15, 30]
    assert state["gpu"] and (state["microphones"] or not HAS_MIC)
    assert [tier["name"] for tier in state["tiers"]] == ["phantom", "spirit", "wisp"]
    assert state["tier"] == state["recommended"] and state["modelSize"] in ("1.6 GB", "0.6 GB", "0.15 GB")


def test_a_tier_switch_in_progress_isnt_mistaken_for_a_new_install(tmp_path):
    startup.write(tmp_path / "startup.json", model="downloading", done=1, total=10, tier="phantom")
    assert Api(settings_path=tmp_path / "settings.json", startup_path=tmp_path / "startup.json",
               history_path=tmp_path / "history.db", dictionary_path=tmp_path / "dictionary.txt").state()["firstRun"] is False


def test_settings_shows_the_graphics_whisper_cpp_picked_or_that_its_on_the_processor(api, tmp_path):
    assert api._runs_on(startup.read(api._startup_path)) == "Your graphics card"  # still loading
    startup.write(tmp_path / "startup.json", model="ready", tier="wisp", device="Intel(R) UHD Graphics 770")
    assert api._runs_on(startup.read(api._startup_path)) == "Intel(R) UHD Graphics 770"
    startup.write(tmp_path / "startup.json", model="ready", tier="wisp", device=PROCESSOR)
    assert api._runs_on(startup.read(api._startup_path)) == "Your processor (slow)"


def test_settings_recommends_the_tier_ghostwriter_picked_and_picking_it_means_auto(tmp_path, monkeypatch):
    monkeypatch.setattr(window.desktop, "has_nvidia_card", lambda: False)
    api = Api(settings_path=tmp_path / "settings.json", startup_path=tmp_path / "startup.json",
              history_path=tmp_path / "history.db", dictionary_path=tmp_path / "dictionary.txt",
              tier_path=tmp_path / "tier.json")
    state = api.state()
    assert (state["recommended"], state["tier"], state["tierInUse"]) == ("wisp", "wisp", "wisp")  # before a pick
    (tmp_path / "tier.json").write_text('{"tier": "spirit", "settled": true}', encoding="utf-8")
    startup.write(tmp_path / "startup.json", model="ready", tier="spirit", device="AMD Radeon RX 6600")
    state = api.state()
    assert (state["recommended"], state["tier"], state["model"]) == ("spirit", "spirit", "Whisper large-v3-turbo, compressed")
    state = api.set_setting("tier", "phantom")
    assert (state["settings"]["tier"], state["tier"], state["recommended"]) == ("phantom", "phantom", "spirit")
    state = api.set_setting("tier", "spirit")  # back to the recommended one: Ghostwriter picks again
    assert (state["settings"]["tier"], state["tier"]) == ("auto", "spirit")


@needs_mic
def test_the_mic_test_opens_the_mic_and_reports_its_level(api):
    assert api.start_mic_test()
    time.sleep(0.3)
    level = api.mic_level()
    api.stop_mic_test()
    assert 0.0 <= level <= 1.0
    assert api.mic_level() == 0.0  # closed again
    api.stop_mic_test()  # stopping twice is fine


def test_settings_save_and_bad_values_are_refused(api, tmp_path):
    api.set_setting("hotkey", "Caps Lock")
    api.set_setting("hands_free_minutes", 30)
    state = api.set_setting("theme", "light")
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert (saved["hotkey"], saved["hands_free_minutes"], saved["theme"]) == ("Caps Lock", 30, "light")
    assert state["settings"]["theme"] == "light"
    for name, value in [("hotkey", "F13"), ("hands_free_minutes", 7), ("theme", "blue"), ("nonsense", 1)]:
        with pytest.raises(ValueError):
            api.set_setting(name, value)


def test_dictionary_edits_keep_the_files_notes(api, tmp_path):
    api.add_word("  Brightwater  ")
    api.add_word("Brightwater")  # a duplicate is ignored
    entries = api.add_fix("my sequel,my SQL", "MySQL")
    assert words_and_fixes(entries) == (["Ghostwriter", "Brightwater"], [("sea whiz", "CIWS"), ("my sequel, my SQL", "MySQL")])
    api.remove_word("Ghostwriter")
    entries = api.remove_fix("sea whiz", "CIWS")
    assert words_and_fixes(entries) == (["Brightwater"], [("my sequel, my SQL", "MySQL")])
    text = (tmp_path / "dictionary.txt").read_text(encoding="utf-8")
    assert text.startswith("# notes stay put\n") and "# a section" in text


def test_dictionary_entries_that_would_break_the_file_are_refused(api):
    for bad in ["", "   ", "a -> b", "# note", "two\nlines"]:
        assert "error" in api.add_word(bad)
    assert "error" in api.add_fix("sea whiz", "")
    assert words_and_fixes(api.dictionary())[0] == ["Ghostwriter"]
    api.add_word("Brightwater")
    assert "error" in api.change_word("Brightwater", "Ghostwriter")  # already there
    assert "error" in api.change_word("Brightwater", "a -> b")


def test_dictionary_entries_change_in_place_and_keep_their_date(api, tmp_path):
    (tmp_path / "dictionary-dates.json").write_text('{"Ghostwriter": "2026-11-01"}', encoding="utf-8")
    entries = api.change_word("Ghostwriter", "Ghost Writer")
    assert entries["words"] == [{"text": "Ghost Writer", "added": "2026-11-01"}]
    entries = api.change_fix("sea whiz", "CIWS", "sea whiz, see whiz", "CIWS")
    assert entries["fixes"][0]["heard"] == "sea whiz, see whiz" and entries["fixes"][0]["added"] == datetime.now().date().isoformat()
    text = (tmp_path / "dictionary.txt").read_text(encoding="utf-8")
    assert text == "# notes stay put\nGhost Writer\n\n# a section\nsea whiz, see whiz -> CIWS\n"


def test_importing_adds_only_whats_new_and_skips_bad_lines(api, tmp_path):
    source = tmp_path / "from a friend.txt"
    source.write_text("# their notes\nGhostwriter\nSupabase\nget hub -> GitHub\n -> broken\nsea whiz -> CIWS\n",
                      encoding="utf-8")

    class Window:
        def create_file_dialog(self, *args, **kwargs):
            return (str(source),)

    api._window = Window()
    result = api.import_dictionary()
    assert result["message"] == "Added 1 word and 1 fix."
    assert words_and_fixes(result) == (["Ghostwriter", "Supabase"], [("sea whiz", "CIWS"), ("get hub", "GitHub")])
    assert api.import_dictionary()["message"] == "Nothing new in that file."


@pytest.mark.parametrize(("git", "latest", "status"), [
    (True, None, "git"),
    (False, OSError("offline"), "error"),
    (False, "0.0.1", "current"),
    (False, "99.0.0", "available"),
])
def test_check_for_updates_reports_each_outcome(api, monkeypatch, git, latest, status):
    monkeypatch.setattr(updates, "is_git_checkout", lambda: git)

    def latest_version():
        if isinstance(latest, Exception):
            raise latest
        return latest

    monkeypatch.setattr(updates, "latest_version", latest_version)
    assert api.check_for_updates()["status"] == status


def test_history_calls_search_and_clear(api, tmp_path):
    history = History(tmp_path / "history.db")
    history.add("Deploy the MySQL backup", "Windows Terminal", 3.0)
    history.add("See you Friday", "Discord", 1.0)
    assert api.history("mysql")["total"] == 1
    result = api.history(app="Discord")
    assert [item["text"] for item in result["items"]] == ["See you Friday"]
    assert set(result["apps"]) == {"Windows Terminal", "Discord"}
    assert api.history_summary()["dictations_today"] == 2
    stamp = api.history_stamp()
    api.clear_history()
    assert api.history()["total"] == 0 and api.history_stamp() != stamp


def _open_page(api, drive, tmp_path):
    """Open the real page in a window and run drive(run) against it (page clicks only, no real typing)."""
    import webview

    view = webview.create_window(window.TITLE, url=str(UI_DIR / "index.html"), js_api=api, width=window.WIDTH,
                                 height=window.HEIGHT, frameless=True, easy_drag=False, background_color="#121316")
    api.attach(view)

    def run(script: str, wait: float = 0.4):
        value = view.evaluate_js(script)
        time.sleep(wait)
        return value

    def start():
        try:
            for _ in range(60):
                if view.evaluate_js("typeof state !== 'undefined' && state !== null"):
                    break
                time.sleep(0.25)
            time.sleep(0.5)  # the first history check
            drive(run)
        finally:
            view.destroy()

    webview.start(start, http_server=True, private_mode=True, storage_path=str(tmp_path / "webview"),
                  icon=str(ICON_PATH))


def test_the_page_changes_settings_and_the_dictionary(api, tmp_path):
    results = {}

    def drive(run):
        run("document.querySelector('#hotkeys input[value=\"Right Ctrl\"]').click()")
        run("document.querySelector('#settings .switch[data-setting=hands_free]').click()")
        results["minutes_locked"] = run("document.getElementById('hands-free-minutes').disabled")
        run("document.querySelector('#settings .switch[data-setting=hands_free]').click()")
        run("const m = document.getElementById('hands-free-minutes'); m.value = '30'; m.dispatchEvent(new Event('change'))")
        run("document.querySelector('#themes input[value=light]').click()")
        results["theme"] = run("document.getElementById('app').dataset.theme")
        results["hero_key"] = run("document.querySelector('#home .hero-title kbd').textContent")
        run("document.getElementById('new-word').value = 'Brightwater'; document.getElementById('add-word').requestSubmit()")
        run("document.getElementById('new-heard').value = 'my sequel'; document.getElementById('new-write').value = 'MySQL'; "
            "document.getElementById('add-fix').requestSubmit()")
        run("document.getElementById('new-word').value = 'a -> b'; document.getElementById('add-word').requestSubmit()")
        results["error"] = run("document.getElementById('word-error').textContent")
        run("document.querySelector('#word-panel .remove[aria-label=\"Remove Ghostwriter\"]').click()")
        results["chips"] = run("[...document.querySelectorAll('#word-panel .dict-word')].map((node) => node.textContent).join('|')")
        run("showView('dictionary'); document.getElementById('import-export').click()")
        results["menu"] = run("[...document.querySelectorAll('#row-menu .menu-item')].filter((item) => item.offsetParent).length")

    _open_page(api, drive, tmp_path)

    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert saved["hotkey"] == "Right Ctrl"
    assert saved["hands_free"] is True and results["minutes_locked"] is True
    assert saved["hands_free_minutes"] == 30
    assert saved["theme"] == "light" and results["theme"] == "light"
    assert results["hero_key"] == "Right Ctrl"
    assert "->" in results["error"]
    assert results["chips"] == "Brightwater"
    assert results["menu"] == 2  # Import and Export, shown on the Dictionary page
    dictionary = (tmp_path / "dictionary.txt").read_text(encoding="utf-8")
    assert "my sequel -> MySQL" in dictionary and "Ghostwriter" not in dictionary.replace("# notes", "")


@needs_mic
def test_the_settings_page_sounds_pill_start_with_windows_and_mic_test(api, tmp_path):
    results = {}

    def drive(run):
        run("showView('settings')")
        run("document.querySelector('#sound-styles input[value=tap]').click()", wait=1.2)  # also plays a preview
        results["picked"] = run("document.querySelector('#sound-styles input:checked').value")
        run("document.querySelector('#settings .switch[data-setting=pill]').click()")
        run("document.getElementById('start-at-login').click()", wait=2)
        results["startup"] = run("document.getElementById('start-at-login').getAttribute('aria-pressed')")
        run("document.querySelector('#settings .switch[data-setting=sounds]').click()")
        results["styles_off"] = run("document.getElementById('sound-styles').disabled")
        run("document.getElementById('mic-test').click()", wait=1)
        results["testing"] = run("[document.getElementById('mic-test').textContent.trim(), "
                                 "document.getElementById('mic-meter').classList.contains('live')]")
        run("showView('home')")
        results["stopped"] = run("document.getElementById('mic-test').textContent.trim()")

    _open_page(api, drive, tmp_path)

    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert (saved["sound"], saved["pill"], saved["sounds"]) == ("tap", False, False)
    assert results["picked"] == "tap"
    assert results["startup"] == "true" and (tmp_path / "Startup" / "Ghostwriter.lnk").exists()
    assert results["styles_off"] is True
    assert results["testing"] == ["Stop test", True]
    assert results["stopped"] == "Test mic"  # leaving Settings closes the mic


def test_the_page_follows_settings_the_tray_menu_changes(api, tmp_path):
    results = {}

    def drive(run):
        run("showView('settings')")
        results["before"] = run("document.getElementById('other-sounds').value")
        Settings.load(tmp_path / "settings.json").change("other_sounds", 100)  # the tray menu's switch
        Settings.load(tmp_path / "settings.json").change("pill", False)
        run("0", wait=1.5)  # the page checks once a second
        results["after"] = run("[document.getElementById('other-sounds').value, "
                               "document.querySelector('#settings .switch[data-setting=pill]').getAttribute('aria-pressed')]")

    _open_page(api, drive, tmp_path)

    assert results["before"] == "10"
    assert results["after"] == ["100", "false"]


def test_home_and_the_history_page_show_dictations(api, tmp_path):
    history = History(tmp_path / "history.db")
    history.add("Book the ceramic coating for Friday.", "Google Chrome", 4.2, at=datetime.now() - timedelta(days=1))
    history.add("gg, queue up again in five", "Discord", 3.0)
    history.add("Deploy the MySQL backup tonight", "Windows Terminal", 6.5)
    texts = "[...document.querySelectorAll('{} .entry-text')].map((node) => node.textContent)"
    results = {}

    def drive(run):
        results["today"] = run("[document.getElementById('words-today').textContent, document.getElementById('dictations-today').textContent]")
        results["recent"] = run(texts.format("#recent-list"))
        run("document.querySelector('.nav[data-view=history]').click()")
        results["days"] = run("[...document.querySelectorAll('#history-days .day')].map((node) => node.textContent)")
        results["filters"] = run("[...document.querySelectorAll('#history-filters label')].map((node) => node.textContent)")
        run("const s = document.getElementById('history-search'); s.value = 'mysql'; s.dispatchEvent(new Event('input'))", wait=0.8)
        results["search"] = run(texts.format("#history-days"))
        run("const s = document.getElementById('history-search'); s.value = ''; s.dispatchEvent(new Event('input'))", wait=0.8)
        run("document.querySelector('#history-filters input[value=Discord]').click()")
        results["filtered"] = run(texts.format("#history-days"))
        run("document.querySelector('#history-filters input[value=\"\"]').click()")
        history.add("This one arrives while the window is open.", "Notepad", 2.0)
        time.sleep(1.5)
        results["live"] = run(texts.format("#history-days"))
        run("document.querySelector('#history-days .entry [data-menu]').click()")
        run("document.querySelector('#row-menu .menu-item').click()", wait=1.5)
        results["after_delete"] = run(texts.format("#history-days"))
        results["totals"] = run("[document.getElementById('total-dictations').textContent, document.getElementById('history-range').textContent]")
        run("document.getElementById('clear-history').click()")
        results["question"] = run("document.getElementById('clear-question').textContent")
        run("document.getElementById('clear-yes').click()", wait=1.5)
        results["cleared"] = run("[document.getElementById('history-empty').hidden, document.querySelectorAll('.entry').length]")

    _open_page(api, drive, tmp_path)

    assert results["today"] == ["11", "2"]
    assert results["recent"] == ["Deploy the MySQL backup tonight", "gg, queue up again in five",
                                 "Book the ceramic coating for Friday."]
    assert results["days"] == ["Today", "Yesterday"]
    assert results["filters"] == ["All", "Windows Terminal", "Discord", "Google Chrome"]  # ties go to the latest
    assert results["search"] == ["Deploy the MySQL backup tonight"]
    assert results["filtered"] == ["gg, queue up again in five"]
    assert results["live"][0] == "This one arrives while the window is open." and len(results["live"]) == 4
    assert results["after_delete"] == results["live"][1:]
    assert results["totals"] == ["3", "2 days"]
    assert results["question"] == "Delete all 3 dictations?"
    assert results["cleared"] == [False, 0]
    assert history.search()["total"] == 0


def test_a_new_install_opens_on_the_welcome(tmp_path):
    startup_path = tmp_path / "startup.json"
    startup.write(startup_path, model="downloading", done=400_000_000, total=1_600_000_000, first_run=True)
    api = Api(settings_path=tmp_path / "settings.json", dictionary_path=tmp_path / "dictionary.txt",
              history_path=tmp_path / "history.db", startup_path=startup_path)
    results = {}

    def drive(run):
        results["welcome"] = run("[app.classList.contains('in-setup'), document.getElementById('window-title').textContent]")
        results["downloading"] = run("[document.getElementById('download-amount').textContent, "
                                     "document.getElementById('setup-next').disabled]")
        startup.write(startup_path, model="ready")
        time.sleep(1)
        results["ready"] = run("[document.getElementById('download-title').textContent, "
                               "document.getElementById('setup-next').disabled]")
        run("document.getElementById('setup-next').click()")
        run("document.querySelector('#setup-hotkeys input[value=\"Caps Lock\"]').click()")
        run("document.getElementById('setup-next').click()")
        results["try"] = run("[document.getElementById('setup-next').textContent, "
                             "document.querySelector('[data-step=\"3\"] kbd').textContent]")
        run("document.getElementById('setup-next').click()")
        results["finished"] = run("[app.classList.contains('in-setup'), document.getElementById('home').hidden]")

    _open_page(api, drive, tmp_path)

    assert results["welcome"] == [True, "Ghostwriter setup"]
    assert results["downloading"] == ["0.4 of 1.6 GB", True]  # can't continue until the model is ready
    assert results["ready"] == ["Ready to go", False]
    assert results["try"] == ["Finish", "Caps Lock"]
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["hotkey"] == "Caps Lock"
    assert results["finished"] == [False, False]


def _wait_for(check, timeout: float = 20.0) -> bool:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        if check():
            return True
        time.sleep(0.25)
    return False


def test_opening_twice_gives_one_window_and_quitting_closes_it():
    lock = kernel32.OpenMutexW(SYNCHRONIZE, False, f"Local\\{window.INSTANCE_NAME}")
    if lock:  # any copy's window, the installed one included, holds the same lock
        kernel32.CloseHandle(lock)
        pytest.skip("A Ghostwriter window is open, and this test would close it or be stopped by it")
    window.open_window()
    assert _wait_for(lambda: len(app_window._app_windows(window.TITLE)) == 1), "the window never opened"
    window.open_window()
    time.sleep(3)  # long enough for a second copy to start, see the first, and step aside
    assert len(app_window._app_windows(window.TITLE)) == 1
    window.close_window()
    assert _wait_for(lambda: not app_window._app_windows(window.TITLE), timeout=10), "the window didn't close"


def test_the_window_explains_a_dictionary_file_it_cant_read(api, tmp_path):
    (tmp_path / "dictionary.txt").write_bytes("Caf\xe9\n".encode("latin-1"))
    entries = api.dictionary()
    assert list(entries) == ["readError"] and "UTF-8" in entries["readError"]  # no lists, so the page keeps its own
    assert "UTF-8" in api.add_word("Brightwater")["error"]
    assert api.state()["ownApp"] == "Ghostwriter"

"""Picking a speech model tier on its own: where a PC starts, stepping up or down after the speed test, falling back
when a tier fails, and remembering the pick for these graphics."""

import threading
import time

import pytest

from ghostwriter import app, models
from ghostwriter.tiers import QUICK_SECONDS, SLOW_SECONDS, STEP_UP_COST, TierPicker

PHANTOM, SPIRIT, WISP = models.PHANTOM.name, models.SPIRIT.name, models.WISP.name
RTX_4090, UHD_770 = "NVIDIA GeForce RTX 4090", "Intel(R) UHD Graphics 770"


def test_nvidia_cards_start_on_phantom_and_other_graphics_on_wisp(tmp_path):
    picker = TierPicker(tmp_path / "tier.json")
    assert picker.start(has_nvidia=True) == PHANTOM
    assert picker.start(has_nvidia=False) == WISP


def test_the_speed_test_steps_up_only_while_the_next_tier_stays_quick(tmp_path):
    picker = TierPicker(tmp_path / "tier.json")
    picker.ready(WISP, RTX_4090)
    assert picker.timed(WISP, 0.04) == SPIRIT  # measured on the 4090
    picker.ready(SPIRIT, RTX_4090)
    assert picker.timed(SPIRIT, 0.06) == PHANTOM
    picker.ready(PHANTOM, RTX_4090)
    assert picker.timed(PHANTOM, 0.06) is None
    assert (picker.picked, picker.settled) == (PHANTOM, True)


def test_built_in_graphics_stay_on_wisp(tmp_path):
    picker = TierPicker(tmp_path / "tier.json")
    picker.ready(WISP, UHD_770)
    assert picker.timed(WISP, 0.63) is None  # measured on the Intel UHD 770: Spirit would take about 6 s
    assert (picker.picked, picker.settled) == (WISP, True)


def test_the_step_up_rule_matches_its_thresholds():
    assert STEP_UP_COST[WISP] * 0.1 <= QUICK_SECONDS < STEP_UP_COST[WISP] * 0.11
    assert SLOW_SECONDS > QUICK_SECONDS


def test_a_tier_that_turns_out_too_slow_steps_down_and_isnt_tried_again(tmp_path):
    picker = TierPicker(tmp_path / "tier.json")
    picker.ready(PHANTOM, "NVIDIA GeForce GTX 1050")
    assert picker.timed(PHANTOM, SLOW_SECONDS + 1) == SPIRIT
    picker.ready(SPIRIT, "NVIDIA GeForce GTX 1050")
    assert picker.timed(SPIRIT, 0.05) is None  # quick now, but Phantom already proved too slow here
    assert picker.picked == SPIRIT


def test_a_failed_tier_falls_back_and_wisp_failing_means_too_weak(tmp_path):
    picker = TierPicker(tmp_path / "tier.json")
    assert picker.failed(PHANTOM) == SPIRIT
    assert picker.start(has_nvidia=True) == SPIRIT  # never Phantom again on these graphics
    assert picker.failed(WISP) is None


def test_the_pick_is_remembered_until_the_graphics_change(tmp_path):
    path = tmp_path / "tier.json"
    picker = TierPicker(path)
    picker.ready(WISP, UHD_770)
    picker.timed(WISP, 0.63)
    again = TierPicker(path)
    assert (again.start(has_nvidia=False), again.settled) == (WISP, True)
    again.ready(WISP, "AMD Radeon RX 7900 XTX")  # a new graphics card: test again
    assert not again.settled
    assert again.timed(WISP, 0.03) == SPIRIT


def test_an_unreadable_pick_starts_over(tmp_path):
    path = tmp_path / "tier.json"
    path.write_text('{"tier": "ultra", "ceiling": 3', encoding="utf-8")
    assert TierPicker(path).start(has_nvidia=False) == WISP


class FakeSpeech:
    """A SpeechEngine stand-in whose speed test takes whatever each tier is set to take."""

    def __init__(self, timings: dict[str, float], failing: set[str] = frozenset()) -> None:
        self.name = WISP
        self.device = UHD_770
        self.switching = False
        self.on_switched = None
        self.timings = timings
        self.failing = failing

    def time_clip(self, audio):
        return self.name, self.timings[self.name]

    def switch_to(self, tier: str) -> None:
        def switch():
            worked = tier not in self.failing
            if worked:
                self.name = tier
            self.on_switched(tier, worked)

        threading.Thread(target=switch, daemon=True).start()


class FakeTray:
    def __init__(self) -> None:
        self.notices = []

    def notify(self, text: str) -> None:
        self.notices.append(text)


def _settle(picker: TierPicker, timeout: float = 5.0) -> None:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline and not picker.settled:
        time.sleep(0.02)


@pytest.mark.parametrize(("timings", "failing", "settles_on"), [
    ({WISP: 0.04, SPIRIT: 0.06, PHANTOM: 0.06}, set(), PHANTOM),  # a fast card climbs all the way
    ({WISP: 0.63, SPIRIT: 6.0, PHANTOM: 10.4}, set(), WISP),  # built-in graphics stay put
    ({WISP: 0.05, SPIRIT: 3.0, PHANTOM: 5.0}, set(), WISP),  # a step up that's too slow is undone
    ({WISP: 0.04, SPIRIT: 0.06, PHANTOM: 0.06}, {PHANTOM}, SPIRIT),  # Phantom fails to load
])
def test_ghostwriter_moves_between_tiers_in_the_background_until_it_settles(tmp_path, timings, failing, settles_on):
    picker = TierPicker(tmp_path / "tier.json")
    speech = FakeSpeech(timings, failing)
    picker.ready(WISP, speech.device)
    check = app._automatic_tiers(speech, picker, automatic=lambda: True, tray=FakeTray())
    check()
    _settle(picker)
    assert (picker.settled, picker.picked, speech.name) == (True, settles_on, settles_on)


def test_wisp_failing_the_speed_test_says_the_pc_is_too_weak(tmp_path):
    picker = TierPicker(tmp_path / "tier.json")
    speech = FakeSpeech({})
    speech.time_clip = lambda audio: (_ for _ in ()).throw(RuntimeError("device lost"))
    tray = FakeTray()
    picker.ready(WISP, speech.device)
    check = app._automatic_tiers(speech, picker, automatic=lambda: True, tray=tray)
    check()
    deadline = time.perf_counter() + 5
    while time.perf_counter() < deadline and not tray.notices:
        time.sleep(0.02)
    assert tray.notices == [app.TOO_WEAK_MESSAGE]


def test_a_tier_picked_by_hand_is_left_alone(tmp_path):
    picker = TierPicker(tmp_path / "tier.json")
    speech = FakeSpeech({WISP: 0.04})
    check = app._automatic_tiers(speech, picker, automatic=lambda: False, tray=FakeTray())
    check()
    time.sleep(0.2)
    assert speech.name == WISP and not picker.settled


def test_startup_falls_back_a_tier_when_one_wont_load(tmp_path, monkeypatch):
    monkeypatch.setattr(app.startup, "write", lambda *args, **status: None)
    loaded = []

    class Speech:
        def load(self, tier, first_run=False):
            loaded.append(tier)
            if tier != WISP:
                raise RuntimeError("out of graphics memory")

    picker = TierPicker(tmp_path / "tier.json")
    assert app._load_first_tier(Speech(), PHANTOM, False, picker) == WISP
    assert loaded == [PHANTOM, SPIRIT, WISP]
    assert picker.start(has_nvidia=True) == WISP
    with pytest.raises(RuntimeError, match="Wisp"):
        app._load_first_tier(type("Broken", (), {"load": lambda self, tier, first_run=False: 1 / 0})(), WISP,
                             False, None)

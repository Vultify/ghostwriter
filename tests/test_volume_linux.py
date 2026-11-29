"""Other apps' volumes on Linux, through pactl: each app's sounds found and moved together, Ghostwriter's own left
out, and a real sound turned down and back."""

import json
import os
import subprocess
import sys
import time

import pytest
from conftest import needs_speakers

from ghostwriter.linux import volume
from ghostwriter.other_sounds import OtherSounds

LEVEL = 0.1


class FakePulse:
    """pactl's sink inputs, kept in a dict: index -> (properties, channel values, paused)."""

    def __init__(self, streams: dict[int, tuple[dict, list[int], bool]], clients: dict[int, int] | None = None) -> None:
        self.streams = streams
        self.clients = clients or {}  # client number -> process id
        self.busy = False  # pactl fails without the sound having ended

    def __call__(self, *arguments: str) -> str:
        if arguments[-2:] == ("list", "clients"):
            return json.dumps([{"index": index, "properties": {"application.process.id": str(process)}}
                               for index, process in self.clients.items()])
        if arguments[-2:] == ("list", "sink-inputs"):
            return json.dumps([{"index": index, "client": str(properties.get("client", "")), "corked": paused,
                                "properties": properties,
                                "volume": {f"channel-{n}": {"value": value} for n, value in enumerate(channels)}}
                               for index, (properties, channels, paused) in self.streams.items()])
        command, index, *values = arguments
        assert command == "set-sink-input-volume"
        if self.busy:
            raise OSError("Connection failure: Timeout")
        if int(index) not in self.streams:
            raise OSError("No such entity")
        properties, _, paused = self.streams[int(index)]
        self.streams[int(index)] = (properties, [int(value) for value in values], paused)
        return ""


def _app(name: str, process: int = 1234) -> dict:
    return {"application.name": name, "application.process.id": str(process),
            "module-stream-restore.id": f"sink-input-by-application-name:{name}"}


def test_an_apps_sounds_move_together_and_keep_their_balance(monkeypatch):
    pulse = FakePulse({7: (_app("Brave"), [volume.NORMAL, volume.NORMAL // 2], False),
                       8: (_app("Brave"), [volume.NORMAL // 2] * 2, False),
                       9: (_app("mpv", 99), [volume.NORMAL] * 2, True)})
    monkeypatch.setattr(volume, "_pactl", pulse)
    apps = volume.other_apps()
    assert [app.key for app in apps] == ["sink-input-by-application-name:Brave"]  # mpv is paused
    brave = apps[0]
    assert brave.level == pytest.approx(1.0)
    brave.level = LEVEL
    assert brave.level == pytest.approx(LEVEL, abs=0.001)
    # Each channel is a tenth as loud as before, so the quieter tab and the panned channel keep their share.
    loudness = [volume._loudness(value) for index in (7, 8) for value in pulse.streams[index][1]]
    assert loudness == pytest.approx([0.1, 0.0125, 0.0125, 0.0125], abs=0.0005)
    brave.level = 1.0
    assert pulse.streams[7][1] == [volume.NORMAL, volume.NORMAL // 2]
    assert [app.key for app in volume.other_apps(playing_only=False)] == [
        "sink-input-by-application-name:Brave", "sink-input-by-application-name:mpv"]


def test_ghostwriters_own_sounds_are_left_out(monkeypatch):
    through_alsa = {"application.name": "PipeWire ALSA [python3.11]", "client": 40}  # names its program on its client
    # Stream 3 is the app window's, another process, known by the name Ghostwriter gives its sounds.
    monkeypatch.setattr(volume, "_pactl", FakePulse({1: (_app("Ghostwriter", os.getpid()), [volume.NORMAL], False),
                                                     2: (through_alsa, [volume.NORMAL], False),
                                                     3: (_app(volume.OWN_SOUNDS, 4321), [volume.NORMAL], False)},
                                                    clients={40: os.getpid()}))
    assert volume.other_apps() == []


def test_an_app_whose_sounds_all_ended_counts_as_closed(monkeypatch):
    pulse = FakePulse({3: (_app("Spotify"), [volume.NORMAL] * 2, False), 4: (_app("Spotify"), [volume.NORMAL], False)})
    monkeypatch.setattr(volume, "_pactl", pulse)
    spotify, = volume.other_apps()
    del pulse.streams[3]
    spotify.level = 0.5  # one sound left, so it still works
    assert spotify.level == pytest.approx(0.5, abs=0.001)
    del pulse.streams[4]
    with pytest.raises(OSError):
        spotify.level
    with pytest.raises(OSError):
        spotify.level = 1.0


def test_a_tab_started_while_lowered_comes_back_up_with_the_rest(monkeypatch):
    pulse = FakePulse({7: (_app("Brave"), [volume.NORMAL] * 2, False)})
    monkeypatch.setattr(volume, "_pactl", pulse)
    brave, = volume.other_apps()
    brave.level = LEVEL
    lowered = pulse.streams[7][1]
    pulse.streams[8] = (_app("Brave"), list(lowered), False)  # PipeWire opens it at Brave's last volume
    pulse.streams[9] = (_app("Brave"), [volume.NORMAL // 2] * 2, False)  # opened louder, so not by the lowering
    assert brave.level == pytest.approx(LEVEL, abs=0.001)
    brave.level = 1.0
    assert pulse.streams[8][1] == [volume.NORMAL] * 2
    assert pulse.streams[9][1] == [volume.NORMAL // 2] * 2


def test_a_moment_pactl_fails_doesnt_lose_a_sound(monkeypatch):
    pulse = FakePulse({7: (_app("Brave"), [volume.NORMAL] * 2, False)})
    monkeypatch.setattr(volume, "_pactl", pulse)
    brave, = volume.other_apps()
    brave.level = LEVEL
    pulse.busy = True
    brave.level = 0.5  # this step is lost, but the sound stays Brave's
    pulse.busy = False
    brave.level = 1.0
    assert pulse.streams[7][1] == [volume.NORMAL] * 2


SILENT_PLAYER = ("import os, time, numpy, sounddevice; "
                 "stream = sounddevice.OutputStream(samplerate=48000, channels=2, "
                 "callback=lambda data, *_: data.fill(0)); stream.start(); print(os.getpid(), flush=True); "
                 "time.sleep(30)")


@needs_speakers
def test_a_real_sound_goes_down_and_back(tmp_path):
    volume.prepare_thread()
    player = _silent_player("Ghostwriter test")  # its own name, so the volume PipeWire remembers is its alone
    sounds = None
    try:
        process = int(player.stdout.readline())
        before = _levels(process, wait=5)
        assert before, "the silent player never showed up in PipeWire's list"
        sounds = OtherSounds(tmp_path / "lowered-sounds.json",
                             apps=lambda playing_only=True: [app for app in volume.other_apps(playing_only)
                                                             if app.process == process])
        sounds.lower(LEVEL)
        sounds.wait()
        lowered = _levels(process)
        sounds.close()
        after = _levels(process)
    finally:
        if sounds:
            sounds.close()  # puts it back even if a check above failed
        player.kill()
        player.wait()
    assert lowered == pytest.approx([level * LEVEL for level in before], abs=0.01)
    assert after == pytest.approx(before, abs=0.01)


def _silent_player(name: str) -> subprocess.Popen:
    environment = {**os.environ, "PIPEWIRE_ALSA": f'{{ application.name = "{name}" }}'}
    return subprocess.Popen([sys.executable, "-c", SILENT_PLAYER], stdout=subprocess.PIPE, text=True, env=environment)


def _levels(process: int, wait: float = 0.0) -> list[float]:
    deadline = time.perf_counter() + wait
    while True:
        found = [app.level for app in volume.other_apps() if app.process == process]
        if found or time.perf_counter() >= deadline:
            return found
        time.sleep(0.1)


@needs_speakers
def test_ghostwriters_own_real_sounds_are_never_found():
    """The tray's own, and the app window's, which is another program, by the name Ghostwriter gives them."""
    import sounddevice

    window = _silent_player(volume.OWN_SOUNDS)
    try:
        process = int(window.stdout.readline())
        with sounddevice.OutputStream(samplerate=48000, channels=2, callback=lambda data, *_: data.fill(0)):
            time.sleep(0.5)  # long enough for PipeWire to list both
            playing = {sound.process for sound in volume._sounds()}
            found = {app.process for app in volume.other_apps()}
    finally:
        window.kill()
        window.wait()
    assert {os.getpid(), process} <= playing, "PipeWire didn't list both sounds"
    assert os.getpid() not in found and process not in found

"""Other apps' sound on Linux, as PulseAudio lists it (PipeWire serves the same list), so Ghostwriter can turn it
down while it listens. It's the list the desktop's sound settings show, one entry per sound an app plays.

An app with several sounds going, like a browser with two tabs playing, is one AppVolume that moves them all
together, so each keeps its share of the app's volume.

Levels are loudness, not the sound settings' percentages: those follow a cubic curve, so 46% there is a tenth as
loud and 10% is close to silent. Lowering to a tenth of the loudness sounds the same as it does on Windows.
"""

import json
import os
import shutil
import subprocess
from typing import NamedTuple

NORMAL = 65536  # PulseAudio's 100%
PACTL_SECONDS = 2
# What Ghostwriter's own sounds are called (desktop.prepare names them), so they're never lowered, from the tray or
# the app window. PipeWire remembers volumes by name, and without one they'd share a name with every Python program.
OWN_SOUNDS = "Ghostwriter"
OWN_SOUNDS_SETTING = ("PIPEWIRE_ALSA", f'{{ application.name = "{OWN_SOUNDS}" }}')
NEW_SOUND_MARGIN = 0.02  # a sound opened at most this much above the app's lowered level was opened lowered


class _Sound(NamedTuple):
    index: int  # never reused while PipeWire runs
    key: str
    name: str
    process: int
    channels: list[float]  # loudness
    paused: bool


class AppVolume:
    """One app's sound, with its own volume from 0 to 1 (higher when it's turned up past 100%)."""

    def __init__(self, key: str, sounds: list[_Sound]) -> None:
        self.key = key  # the same for this app every time it runs, so it can be found again after a restart
        self.process = sounds[0].process  # the first sound's, when two copies of a program share a name
        self._streams = {sound.index: sound.channels for sound in sounds}
        self._loudest = max(max(channels) for channels in self._streams.values())

    @property
    def level(self) -> float:
        """The loudest channel of any of its sounds. Raises OSError once they've all closed, like on every system."""
        sounds = _sounds()
        found = [sound for sound in sounds if sound.index in self._streams]
        if not found:
            raise OSError("The app's sound has closed")
        level = max(max(sound.channels) for sound in found)
        self._take_in_new_sounds(sounds, level)
        return level

    @level.setter
    def level(self, value: float) -> None:
        value = max(0.0, value)
        for index, channels in list(self._streams.items()):
            # Each channel keeps its share of the loudest one, so a sound panned left stays left.
            scaled = [channel * value / self._loudest if self._loudest else value for channel in channels]
            try:
                _pactl("set-sink-input-volume", str(index), *(str(_pulse_value(loudness)) for loudness in scaled))
            except OSError:
                if _ended(index):
                    del self._streams[index]  # the app's other sounds carry on
        if not self._streams:
            raise OSError("The app's sound has closed")

    def _take_in_new_sounds(self, sounds: list[_Sound], level: float) -> None:
        """PipeWire opens an app's new sounds at the volume it last had, so a tab started while the app was lowered
        opens lowered too. Those join in, so they come back up with the rest."""
        share = level / self._loudest if self._loudest else 0.0  # how far down the app is now
        for sound in sounds:
            if (sound.key != self.key or sound.index in self._streams or _ours(sound)
                    or max(sound.channels, default=1.0) > level + NEW_SOUND_MARGIN):
                continue
            # Its volume before the lowering, never above the app's own, so a quiet new sound can't come back loud.
            self._streams[sound.index] = [min(channel / share, self._loudest) if share else self._loudest
                                          for channel in sound.channels]


def prepare_thread() -> None:
    """Nothing to set up for the thread, but without pactl there's nothing to change volumes with."""
    if not shutil.which("pactl"):
        raise OSError("pactl isn't installed (it comes with libpulse)")


def other_apps(playing_only: bool = True) -> list[AppVolume]:
    """Every app with sound going to any speaker or headset, except Ghostwriter. By default only the ones playing
    right now; paused ones are still listed, just not playing."""
    apps: dict[str, list[_Sound]] = {}
    for sound in _sounds():
        if not _ours(sound) and sound.channels and not (playing_only and sound.paused):
            apps.setdefault(sound.key, []).append(sound)
    return [AppVolume(key, sounds) for key, sounds in apps.items()]


def _ours(sound: _Sound) -> bool:
    return sound.process == os.getpid() or sound.name == OWN_SOUNDS


def _ended(index: int) -> bool:
    """Whether a sound pactl couldn't change has ended, as opposed to pactl failing for a moment."""
    try:
        return all(sound.index != index for sound in _sounds())
    except OSError:
        return False


def _sounds() -> list[_Sound]:
    sounds, clients = [], None
    for entry in _listed("sink-inputs"):
        properties = entry.get("properties") or {}
        try:
            index = int(entry["index"])
            channels = [_loudness(int(channel["value"])) for channel in (entry.get("volume") or {}).values()]
            process = properties.get("application.process.id")
            if not process:
                # Sounds played through ALSA, like Ghostwriter's own, only name their program on their client.
                clients = _clients() if clients is None else clients
                process = clients.get(str(entry.get("client")))
            process = int(process or 0)
        except (KeyError, TypeError, ValueError):
            continue
        name = properties.get("application.name") or ""
        # The name PipeWire remembers the app's volume by, so a sound it opens later at a volume a crash left down
        # is found under the same name.
        key = (properties.get("module-stream-restore.id") or name or properties.get("application.process.binary")
               or f"process {process}")
        sounds.append(_Sound(index, key, name, process, channels, bool(entry.get("corked"))))
    return sounds


def _clients() -> dict[str, str]:
    """Each program connected to the sound server, by number, with its process id."""
    return {str(entry.get("index")): (entry.get("properties") or {}).get("application.process.id")
            for entry in _listed("clients")}


def _listed(kind: str) -> list[dict]:
    try:
        listed = json.loads(_pactl("--format=json", "list", kind))
    except ValueError as error:
        raise OSError(f"Couldn't read pactl's list of {kind}: {error}") from error
    return [entry for entry in listed if isinstance(entry, dict)] if isinstance(listed, list) else []


def _pactl(*arguments: str) -> str:
    """Raises OSError if pactl fails, like for a sound that just ended."""
    try:
        return subprocess.run(["pactl", *arguments], capture_output=True, text=True, timeout=PACTL_SECONDS,
                              check=True).stdout
    except subprocess.CalledProcessError as error:
        raise OSError(error.stderr.strip() or f"pactl failed with {error.returncode}") from error
    except subprocess.SubprocessError as error:
        raise OSError(str(error)) from error


def _loudness(value: int) -> float:
    return (value / NORMAL) ** 3


def _pulse_value(loudness: float) -> int:
    return round(NORMAL * loudness ** (1 / 3))

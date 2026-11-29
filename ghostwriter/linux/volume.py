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

NORMAL = 65536  # PulseAudio's 100%
PACTL_SECONDS = 2


class AppVolume:
    """One app's sound, with its own volume from 0 to 1 (higher when it's turned up past 100%)."""

    def __init__(self, key: str, process: int, streams: dict[int, list[int]]) -> None:
        self.key = key  # the same for this app every time it runs, so it can be found again after a restart
        self.process = process
        self._streams = {index: [_loudness(value) for value in channels] for index, channels in streams.items()}
        self._loudest = max(max(channels) for channels in self._streams.values())

    @property
    def level(self) -> float:
        """The loudest channel of any of its sounds. Raises OSError once they've all closed, like on every system."""
        found = [channels for index, channels in _streams_now().items() if index in self._streams]
        if not found:
            raise OSError("The app's sound has closed")
        return max(_loudness(value) for channels in found for value in channels)

    @level.setter
    def level(self, value: float) -> None:
        value = max(0.0, value)
        for index, channels in list(self._streams.items()):
            # Each channel keeps its share of the loudest one, so a sound panned left stays left.
            scaled = [channel * value / self._loudest if self._loudest else value for channel in channels]
            try:
                _pactl("set-sink-input-volume", str(index), *(str(_pulse_value(loudness)) for loudness in scaled))
            except OSError:
                del self._streams[index]  # this sound ended; the app's others carry on
        if not self._streams:
            raise OSError("The app's sound has closed")


def prepare_thread() -> None:
    """Nothing to set up for the thread, but without pactl there's nothing to change volumes with."""
    if not shutil.which("pactl"):
        raise OSError("pactl isn't installed (it comes with libpulse)")


def other_apps(playing_only: bool = True) -> list[AppVolume]:
    """Every app with sound going to any speaker or headset, except Ghostwriter. By default only the ones playing
    right now; paused ones are still listed, just not playing."""
    apps: dict[str, tuple[int, dict[int, list[int]]]] = {}
    clients = None
    for entry in _sink_inputs():
        properties = entry.get("properties") or {}
        try:
            index, channels = _volumes(entry)
            process = properties.get("application.process.id")
            if not process:
                # Sounds played through ALSA, like Ghostwriter's own, only name their program on their client.
                clients = _clients() if clients is None else clients
                process = clients.get(str(entry.get("client")))
            process = int(process or 0)
        except (KeyError, TypeError, ValueError):
            continue
        if process == os.getpid() or not channels or (playing_only and entry.get("corked")):
            continue
        apps.setdefault(_key(properties, process), (process, {}))[1][index] = channels
    return [AppVolume(key, process, streams) for key, (process, streams) in apps.items()]


def _key(properties: dict, process: int) -> str:
    # The name PipeWire remembers the app's volume by, so a sound it opens later at a volume a crash left down is
    # found under the same name.
    return (properties.get("module-stream-restore.id") or properties.get("application.name")
            or properties.get("application.process.binary") or f"process {process}")


def _streams_now() -> dict[int, list[int]]:
    found = {}
    for entry in _sink_inputs():
        try:
            index, channels = _volumes(entry)
        except (KeyError, TypeError, ValueError):
            continue
        found[index] = channels
    return found


def _volumes(entry: dict) -> tuple[int, list[int]]:
    """A sound's number (never reused while PipeWire runs) and each channel's volume."""
    return int(entry["index"]), [int(channel["value"]) for channel in (entry.get("volume") or {}).values()]


def _clients() -> dict[str, str]:
    """Each program connected to the sound server, by number, with its process id."""
    return {str(entry.get("index")): (entry.get("properties") or {}).get("application.process.id")
            for entry in _listed("clients")}


def _sink_inputs() -> list[dict]:
    return _listed("sink-inputs")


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

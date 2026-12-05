"""Picking a speech model tier for this PC on its own, when the tier setting is auto.

A PC with an NVIDIA card starts on Phantom. Any other PC starts on Wisp, the smallest download, so the first
dictation works within a minute. Once a tier is ready, Ghostwriter times it on a short bundled clip and steps up a
tier in the background when the next one would still feel quick, or down one when this one is too slow. A tier that
fails to load is never tried again on that graphics card. The pick is saved in tier.json, so the timing only runs
again when the graphics change.
"""

import json
import logging
from pathlib import Path

from ghostwriter import models
from ghostwriter.paths import TIER_PATH

# Timing the bundled 6 second clip (assets/speed-test.wav) with each tier, 2026-12-05:
#                    Wisp (base.en)  Spirit (q5_0)  Phantom (full)
#   RTX 4090             0.04 s         0.06 s         0.06 s
#   Intel UHD 770        0.63 s         5.97 s        10.4 s
# Each step up costs at most this many times the time, from the built-in chip, where it costs the most. Using the
# worst case means a PC only steps up when it's sure to stay quick.
STEP_UP_COST = {models.WISP.name: 10.0, models.SPIRIT.name: 1.8}
# The aim: a dictation like the clip types out within about a second.
QUICK_SECONDS = 1.0
# Slower than this, a tier steps down if it can. A step up that turns out this slow is undone.
SLOW_SECONDS = 2.0

log = logging.getLogger("ghostwriter")


class TierPicker:
    def __init__(self, path: Path = TIER_PATH) -> None:
        self.path = path
        saved = _read(path)
        self.device: str = saved.get("device", "") if isinstance(saved.get("device"), str) else ""
        picked = saved.get("tier")
        self.picked: str | None = picked if picked in models.BY_NAME else None
        # The strongest tier this graphics card may use, after one failed or ran too slow.
        ceiling = saved.get("ceiling")
        self.ceiling: str | None = ceiling if ceiling in models.BY_NAME else None
        self.settled = bool(saved.get("settled")) and self.picked is not None

    def start(self, has_nvidia: bool) -> str:
        """The tier to load first."""
        if self.picked:
            return self.picked
        return self._capped(models.PHANTOM.name if has_nvidia else models.WISP.name)

    def ready(self, tier: str, device: str) -> None:
        """A tier is loaded and dictating on this graphics device."""
        if self.device and device != self.device:  # new graphics: what the old ones taught doesn't apply
            log.info("The graphics changed from %s to %s, so Ghostwriter picks a speech model tier again",
                     self.device, device)
            self.ceiling = None
            self.settled = False
        self.device = device
        self.picked = tier
        self._save()

    def failed(self, tier: str) -> str | None:
        """A tier couldn't load or run here. Returns the tier to fall back to, or None when even Wisp failed."""
        fallback = models.lower(tier)
        self.ceiling = fallback
        self.settled = False  # the fallback gets timed again
        if self.picked == tier:
            self.picked = fallback
        self._save()
        return fallback

    def timed(self, tier: str, seconds: float) -> str | None:
        """What timing the bundled clip says to do next: a tier to switch to, or None to stay (which settles it)."""
        lower, higher = models.lower(tier), models.higher(tier)
        if seconds > SLOW_SECONDS and lower:
            log.info("%s took %.2f s on the speed test, too slow, so stepping down to %s",
                     models.tier(tier).label, seconds, models.tier(lower).label)
            self.ceiling = lower
            self._save()
            return lower
        if higher and self._allows(higher) and seconds * STEP_UP_COST[tier] <= QUICK_SECONDS:
            log.info("%s took %.2f s on the speed test, so stepping up to %s",
                     models.tier(tier).label, seconds, models.tier(higher).label)
            return higher
        log.info("%s took %.2f s on the speed test, so it stays", models.tier(tier).label, seconds)
        self.picked = tier
        self.settled = True
        self._save()
        return None

    def _allows(self, tier: str) -> bool:
        if self.ceiling is None:
            return True
        names = [each.name for each in models.TIERS]
        return names.index(tier) >= names.index(self.ceiling)

    def _capped(self, tier: str) -> str:
        return tier if self._allows(tier) else self.ceiling

    def _save(self) -> None:
        record = {"device": self.device, "tier": self.picked, "ceiling": self.ceiling, "settled": self.settled}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(record), encoding="utf-8")
        except OSError:
            log.warning("Couldn't save the speech model tier pick", exc_info=True)


def _read(path: Path) -> dict:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}

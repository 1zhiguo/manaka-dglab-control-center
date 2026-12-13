"""Event rules for RP gain, failures and completed trips."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

DEFAULTS = {
    "can_stop": False,
    "rp_rate": 0.1,          # RP per second below this counts as stalled
    "rp_seconds": 10.0,      # stalled time before the punishment fires
    "failure": False,
    "failure_count": 2,
    "trip_count": 2,
    "home_rp_check": True,
    "target_rp": 100.0,      # total RP to exceed in a group of trips
    "punish_seconds": 10.0,
    "wave": "official_pulsating",
    "strength": 60,
    "ovc_level": "high",
    "coyote": True,
    "ovc": True,
    "hud": True,
}

OVC_LEVELS = ("low", "medium", "high")

WINDOW_SECONDS = 1.0
# Count a new full alert only after the gauge falls below the reset threshold.
ALERT_FULL = 0.98
ALERT_CLEAR = 0.7
# Only the private home pauses the rules; everything else is the field.
HOME_STAGES = {"apart", "apartment", "home"}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def sanitize(raw) -> dict:
    """Merge user settings over the defaults and clamp every number."""
    data = dict(DEFAULTS)
    if isinstance(raw, dict):
        for key in DEFAULTS:
            if key in raw:
                data[key] = raw[key]
    for key in ("can_stop", "failure", "home_rp_check", "coyote", "ovc", "hud"):
        data[key] = bool(data[key])
    try:
        data["rp_rate"] = round(_clamp(float(data["rp_rate"]), 0.0, 50.0), 1)
    except (TypeError, ValueError):
        data["rp_rate"] = DEFAULTS["rp_rate"]
    try:
        data["rp_seconds"] = int(_clamp(float(data["rp_seconds"]), 1.0, 600.0))
    except (TypeError, ValueError):
        data["rp_seconds"] = int(DEFAULTS["rp_seconds"])
    try:
        data["failure_count"] = int(_clamp(float(data["failure_count"]), 1.0, 99.0))
    except (TypeError, ValueError):
        data["failure_count"] = int(DEFAULTS["failure_count"])
    # Older profiles used failure_count for both rules.
    if isinstance(raw, dict) and "trip_count" not in raw:
        data["trip_count"] = data["failure_count"]
    try:
        data["trip_count"] = int(_clamp(float(data["trip_count"]), 1.0, 99.0))
    except (TypeError, ValueError):
        data["trip_count"] = DEFAULTS["trip_count"]
    try:
        data["target_rp"] = int(round(_clamp(float(data["target_rp"]), 100.0, 5000.0)))
    except (TypeError, ValueError):
        data["target_rp"] = DEFAULTS["target_rp"]
    try:
        data["punish_seconds"] = int(_clamp(float(data["punish_seconds"]), 1.0, 300.0))
    except (TypeError, ValueError):
        data["punish_seconds"] = int(DEFAULTS["punish_seconds"])
    try:
        data["strength"] = int(_clamp(float(data["strength"]), 0.0, 100.0))
    except (TypeError, ValueError):
        data["strength"] = DEFAULTS["strength"]
    data["wave"] = str(data["wave"] or DEFAULTS["wave"])
    level = str(data["ovc_level"] or "").lower()
    data["ovc_level"] = level if level in OVC_LEVELS else DEFAULTS["ovc_level"]
    return data


def is_home_stage(stage) -> bool:
    """True only for the private home.

    ``Apart`` (公寓) is the player's own flat: the game documentation lists the
    stages that are really used as None / Apart / Convenience / FashionShop /
    Residence / ShoppingMall / StationFront / Park / Mansion, and ``Residence``
    is the 住宅区 neighbourhood outside, so it must never count as home.
    ``Suburbs`` is an unused legacy enum whose label is 住宅街.
    """
    name = str(stage or "").strip().casefold()
    if not name:
        return False
    return name in HOME_STAGES or name.endswith(" apart") or name.endswith("/apart")


@dataclass
class EventState:
    punishing: bool = False
    remaining: float = 0.0
    reason: str = ""
    merged_reason: str = ""
    rp_rate: float | None = None
    rp_stall: float = 0.0
    failures: int = 0
    at_home: bool = False
    outside: bool = False
    outside_earned: float = 0.0
    target_rp: float = 0.0
    home_rp_failed: bool = False
    last_trip_earned: float = 0.0
    returns: int = 0
    group_earned: float = 0.0
    settled_rp: float | None = None


class EventEngine:
    """Stateful rule runner; cheap enough to call per telemetry packet."""

    def __init__(self, settings=None) -> None:
        self.settings = sanitize(settings)
        self.state = EventState()
        self._samples: deque = deque()
        self._until = 0.0
        self._last = None
        self._stall = 0.0
        self._failures = 0
        self._previous_game_over = False
        self._alert_full = False
        self._outside = False
        self._earn_baseline: float | None = None
        self._home_earned: float | None = None
        self._trip_from_home = False
        self._outside_earned = 0.0
        self._last_trip_earned = 0.0
        self._returns = 0
        self._group_earned = 0.0
        self._settled_rp = None

    def configure(self, raw) -> None:
        new = sanitize(raw)
        if new["failure"] != self.settings["failure"]:
            self.reset()
        else:
            failure_changed = new["failure_count"] != self.settings["failure_count"]
            quota_changed = any(new[k] != self.settings[k] for k in ("trip_count", "home_rp_check", "target_rp"))
            if failure_changed:
                self._failures = self.state.failures = 0
            if quota_changed:
                self._returns = self.state.returns = 0
                self._group_earned = self.state.group_earned = 0.0
                self._settled_rp = self.state.settled_rp = None
                self.state.home_rp_failed = False
            if ((failure_changed and self.state.reason == "failure")
                    or (quota_changed and self.state.reason == "home")
                    or (not new["can_stop"] and self.state.reason == "can-stop")):
                self._until = self.state.remaining = 0.0
                self.state.reason = self.state.merged_reason = ""
                self.state.punishing = False
        self.settings = new

    def suspend(self) -> None:
        """Cancel outputs and timing now. Retain trip data pending continuity checks."""
        self._samples.clear()
        self._last = None
        self._until = self._stall = 0.0
        self.state = EventState(failures=self._failures, returns=self._returns,
                                group_earned=self._group_earned, settled_rp=self._settled_rp)

    def reset(self, *, game_over: bool = False, alert: float = 0.0) -> None:
        self.suspend()
        self._failures = 0
        self._previous_game_over = game_over
        self._alert_full = alert >= ALERT_FULL
        self._outside = False
        self._earn_baseline = None
        self._home_earned = None
        self._trip_from_home = False
        self._outside_earned = 0.0
        self._last_trip_earned = 0.0
        self._returns = 0
        self._group_earned = 0.0
        self._settled_rp = None
        self.state = EventState()

    def _rate(self, now: float, rp: float) -> float | None:
        """RP per second over the last second; samples keep flowing while paused."""
        self._samples.append((now, float(rp)))
        while self._samples and now - self._samples[0][0] > WINDOW_SECONDS:
            self._samples.popleft()
        if len(self._samples) < 2:
            return None
        first_t, first_rp = self._samples[0]
        span = now - first_t
        if span < 0.4:
            return None
        return max(0.0, (float(rp) - first_rp) / span)

    def _start(self, now: float, reason: str) -> None:
        # A new threshold may replace the displayed cause, never extend or
        # queue output. Repeated hits of the same kind are logged as well.
        if now < self._until:
            self.state.merged_reason = reason
        else:
            self._until = now + float(self.settings["punish_seconds"])
        self.state.reason = reason
        self.state.punishing = True

    def tick(self, now: float, rp: float, game_over: bool, *, active: bool = True,
             alert: float = 0.0, rate_hint: float | None = None,
             stage: str = "", earn_rp: float | None = None) -> EventState:
        settings = self.settings
        dt = 0.0 if self._last is None else _clamp(now - self._last, 0.0, 0.5)
        self._last = now

        at_home = is_home_stage(stage)
        trip_active = bool(active and not at_home)

        self.state.merged_reason = ""

        # Count complete home -> field -> home trips independently of failures.
        home_rp_failed = False
        if earn_rp is not None:
            earned = float(earn_rp)
            if at_home:
                # Remember where the next trip starts from: the value on the
                # last packet seen at home, not the first packet outside.
                self._home_earned = earned
            if trip_active:
                if not self._outside or self._earn_baseline is None:
                    self._outside = True
                    self._settled_rp = None
                    base = self._home_earned
                    # A trip only counts when we actually watched it start at
                    # home; after a control-center restart mid-trip the earned
                    # counter would look short and fake a failure.
                    self._trip_from_home = base is not None
                    # The game can clear its session counter on leaving Apart.
                    self._earn_baseline = (earned if base is None else
                                           0.0 if earned < base else float(base))
                    self._outside_earned = 0.0
                self._outside_earned = max(0.0, earned - float(self._earn_baseline))
            elif at_home and self._outside:
                self._outside = False
                base = self._earn_baseline if self._earn_baseline is not None else earned
                # Some game builds clear the session counter on the return frame.
                self._outside_earned = max(self._outside_earned, earned - base)
                self._last_trip_earned = self._outside_earned
                if self._trip_from_home and settings["failure"] and settings["home_rp_check"]:
                    self._returns += 1
                    # The wire has millipoint precision. Avoid drift at exact equality.
                    self._group_earned = round(self._group_earned + self._last_trip_earned, 3)
                    if self._returns >= settings["trip_count"]:
                        self._settled_rp = self._group_earned
                        home_rp_failed = self._settled_rp <= settings["target_rp"]
                        self._returns = 0
                        self._group_earned = 0.0
                self._earn_baseline = earned
                self._trip_from_home = False

        # --- failure edges: game over, full alert gauge, home quota --------
        alert_full = bool(alert >= ALERT_FULL)
        counted = bool(game_over and not self._previous_game_over)
        if alert_full and not self._alert_full:
            counted = True
        if not alert_full and alert < ALERT_CLEAR:
            self._alert_full = False
        elif alert_full:
            self._alert_full = True
        self._previous_game_over = bool(game_over)

        counted = bool(counted and trip_active and settings["failure"])
        if counted:
            self._failures += 1

        if home_rp_failed:
            self._start(now, "home")
        elif at_home and self.state.reason != "home":
            self._until = 0.0
            self.state.reason = ""
        elif counted and self._failures >= settings["failure_count"]:
            self._failures = 0
            self._start(now, "failure")

        # --- 不刷RP就会死 ---------------------------------------------------
        rate = self._rate(now, rp)
        if rate_hint is not None:
            # The game exposes its own RP/s counter; trust it over our delta.
            rate = max(0.0, float(rate_hint))
        if at_home:
            # No countdown at home: cleared, and it restarts when leaving.
            self._stall = 0.0
        elif trip_active:
            punishing = now < self._until
            if not punishing and settings["can_stop"] and rate is not None:
                if rate < float(settings["rp_rate"]):
                    self._stall += dt
                    if self._stall >= float(settings["rp_seconds"]):
                        self._stall = 0.0
                        self._start(now, "can-stop")
                else:
                    self._stall = 0.0
        # else: the game is paused (menu / cut); keep the progress it had.

        if self._until and now >= self._until:
            self._until = 0.0
            self.state.reason = ""

        punishing = now < self._until
        self.state.punishing = punishing
        self.state.remaining = max(0.0, self._until - now) if punishing else 0.0
        self.state.rp_rate = rate
        self.state.rp_stall = self._stall
        self.state.failures = self._failures
        self.state.at_home = at_home
        self.state.outside = self._outside
        self.state.outside_earned = self._outside_earned
        self.state.target_rp = float(settings["target_rp"])
        self.state.home_rp_failed = home_rp_failed
        self.state.last_trip_earned = self._last_trip_earned
        self.state.returns = self._returns
        self.state.group_earned = self._group_earned
        self.state.settled_rp = self._settled_rp
        return self.state

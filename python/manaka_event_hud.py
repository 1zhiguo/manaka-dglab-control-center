"""Encode the game event HUD without opening a telemetry connection."""

from math import ceil

REASONS = ("can-stop", "failure", "home")


def _progress(value: float) -> int:
    return round(1000 * max(0, min(1, value)))


def build_packet(sequence: int, settings, state, visible: bool, *,
                 protocol: int = 1, active: bool = True) -> str:
    """Build the event strip for the HUD protocol advertised by the game.

    Layout (``|`` separated)::

        MANAKA_EVENT_V1|seq|visible|punishing|seconds|aTitle|aValue|aMeta|
                        bTitle|bValue|bMeta|nextSeconds|urgent|END

    V2 appends cause, remaining and total milliseconds, and two progress
    values (0..1000) before END. Never derive the cause from localized text.
    Box A is 不刷RP就会死 and only carries a rate/threshold/next line; box B is
    失败惩罚 and carries the failure count plus the trip RP quota. A block with
    an empty value is hidden by the game side, and the remaining box then fills
    the whole strip.
    """
    punishing = bool(state.punishing)
    reason = str(state.reason or "")
    seconds = max(0, ceil(state.remaining)) if punishing else 0
    at_home = bool(state.at_home)
    next_seconds = -1.0
    urgent = 0
    title_a = value_a = meta_a = ""
    title_b = value_b = meta_b = ""

    if settings["can_stop"]:
        title_a = "不刷RP就会死"
        if at_home:
            value_a = "在自宅"
            meta_a = "不计时"
        elif punishing and reason == "can-stop":
            value_a = f"{seconds}秒"
            meta_a = "惩罚中"
            urgent = 1 if seconds <= 10 else 0
        else:
            rate = "--" if state.rp_rate is None else f"{state.rp_rate:.2f}"
            left = max(0.0, float(settings["rp_seconds"]) - float(state.rp_stall))
            value_a = f"{rate} RP/s"
            meta_a = f"阈值 {float(settings['rp_rate']):.2f} · 距触发 {ceil(left)}秒"
            if punishing:
                meta_a = "计时暂停"
            else:
                next_seconds = left
                urgent = 1 if left <= 10 else 0

    if settings["failure"]:
        title_b = "失败惩罚"
        value_b = f"{state.failures}/{int(settings['failure_count'])}"
        home_check = bool(settings["home_rp_check"])
        target = float(settings["target_rp"])
        if home_check:
            title_b = f"失败惩罚 {value_b}"
            value_b = f"回家 {state.returns}/{int(settings['trip_count'])}"
        if punishing and reason in {"failure", "home"}:
            # The game draws the countdown separately from the failure box.
            meta_b = "惩罚中"
            if home_check and reason == "home" and state.settled_rp is not None:
                meta_b += f" · 合计 {state.settled_rp:.1f}/{target:.0f}"
        elif home_check:
            if at_home and state.settled_rp is not None:
                result = "达标" if state.settled_rp > target else "未达标"
                meta_b = f"{result} · 合计 {state.settled_rp:.1f}/{target:.0f}"
            else:
                total = state.group_earned + (state.outside_earned if state.outside else 0)
                meta_b = f"累计 {total:.1f}/{target:.0f} RP"
        else:
            remaining = max(1, int(settings["failure_count"]) - int(state.failures))
            meta_b = f"再失败 {remaining} 次触发"

    version, extra = 1, ""
    if protocol == 2:
        version = 2
        running = punishing and active and visible and seconds > 0
        cause = reason if running and reason in REASONS else "none"
        duration_ms = int(settings["punish_seconds"]) * 1000
        remaining_ms = min(duration_ms, ceil(state.remaining * 1000)) if running else 0
        progress_a = state.rp_stall / settings["rp_seconds"]
        progress_b = state.failures / settings["failure_count"]
        if settings["home_rp_check"]:
            earned = state.group_earned + (state.outside_earned if state.outside else 0)
            progress_b = (state.settled_rp if state.settled_rp is not None else earned) / settings["target_rp"]
        extra = (f"{cause}|{remaining_ms}|{duration_ms}|"
                 f"{_progress(progress_a)}|{_progress(progress_b)}|")
    return (f"MANAKA_EVENT_V{version}|{int(sequence)}|{1 if visible else 0}|"
            f"{1 if punishing else 0}|{seconds}|{title_a}|{value_a}|{meta_a}|"
            f"{title_b}|{value_b}|{meta_b}|{next_seconds:.1f}|{urgent}|{extra}END")

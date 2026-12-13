"""Offline black-box checks. Only reads JSONL wire captures, never the Qt model."""
import json
from bisect import bisect_left
from pathlib import Path
import sys


def rows(path):
    with path.open(encoding="utf8") as log:
        return [json.loads(line) for line in log if line.endswith("\n")]


def report(root):
    game = rows(root / "game.jsonl")
    bus = rows(root / "device.jsonl")
    source = json.loads((root / "link.json").read_text())["source"]
    packets = [x for x in game if "input" in x and not x.get("pending")]
    event_sizes = {"MANAKA_EVENT_V1": 14, "MANAKA_EVENT_V2": 19}
    events = [x for x in game if x.get("hud", [""])[0] in event_sizes]
    regular = [x["hud"] for x in game if x.get("hud", [""])[0] == "MANAKA_HUD_V3"]
    ops = [(x["at"], x["request"]["data"]) for x in bus if x["request"]["m"] == "device.op"]
    checks = {}
    times = [t for t, _ in ops]
    ceiling = bus[0]["reply"]["result"]["devices"][0]["slotState"]["channelA"]["intensityMax"]
    event_level = min(ceiling, 9)

    def check(name, result):
        checks[name] = "PASS" if result else "FAIL"

    def output(a, b):
        window = ops[bisect_left(times, a):bisect_left(times, b)]
        frames = {o["c"] for t, o in window if o["t"] == 0}
        levels = {o["c"] for t, o in window if o["t"] == 4 and o["v"] == event_level}
        return frames == levels == {0, 1}

    def quiet(a, b):
        return not any(a <= t < b and o["t"] in (0, 4) for t, o in ops)

    def zero(a, b):
        return {o["c"] for t, o in ops if a <= t < b and o["t"] == 7} == {0, 1}

    def valid(row):
        req, res = row["request"], row["reply"]
        return res.get("reqId") == req["reqId"] and "result" in res and "error" not in res

    check("rpc_replies", bus and all(valid(row) for row in bus))
    check("initial_zero_barrier", [x["request"].get("data", {}).get("t") for x in bus[:6]]
          == [None, 7, 7, None, 7, 7] and bus[3]["request"]["m"] == "device.op.clear"
          and zero(0, bus[3]["at"]) and zero(bus[3]["at"], bus[5]["at"]+.001))
    check("no_relay_errors", not any("error" in x for x in game))
    check("hard_cap", ops and all(o["v"] <= min(10, ceiling) for _, o in ops if o["t"] == 4))
    if packets:
        check("hud_v3", regular and all(len(h) == 30 and h[-1] == "END" for h in regular))
        check("event_utf8", events and all(len(x["hud"]) == event_sizes[x["hud"][0]] and x["hud"][5] == "不刷RP就会死"
              and x["hud"][8].startswith("失败惩罚") and x["hud"][-1] == "END" for x in events))
    if source == "synthetic":
        cases = rows(root / "cases.jsonl")
        spans = {p["name"]: (p["at"], q["at"]) for p, q in zip(cases, cases[1:])}
        spans["hide"] = (cases[-1]["at"], float("inf"))

        def view(name):
            a, b = spans[name]
            return [x["hud"] for x in events if a+.15 <= x["at"] < b]

        def last(name):
            return view(name)[-1]

        def deadline(name):
            a, b = spans[name]
            row = next(x for x in reversed(events) if a + .15 <= x["at"] < b)
            return row["at"] + int(row["hud"][14]) / 1000

        check("home_freeze", last("home")[6:8] == ["在自宅", "不计时"])
        check("outside_countdown", 2 < float(last("stall")[11]) < 5)
        check("pause_timer", abs(float(last("stall")[11])-float(last("pause")[11])) < .2)
        check("earn_rate_reset", last("gain")[11] == "5.0" and float(last("gain")[6].split()[0]) > 0)
        check("low_rp_AB", last("low")[7] == "惩罚中" and output(*spans["low"]))
        check("independent_labels", "惩罚中" not in last("low")[10]
              and "惩罚中" not in last("over")[7] and "惩罚中" in last("over")[10])
        check("resume_normal", last("resume")[3] == "0" and zero(*spans["resume"]))
        check("alert_once", all(h[8] == "失败惩罚 1/3" for h in view("alert"))
              and last("alert_reset")[8] == "失败惩罚 1/3")
        check("rapid_refill", last("refill")[8] == last("clear")[8] == "失败惩罚 2/3"
              and last("refill")[3] == "0")
        check("game_over_threshold", last("over")[8] == "失败惩罚 0/3" and last("over")[3] == "1"
              and output(*spans["over"]))
        check("first_no_event", last("first")[9] == "回家 1/2" and last("first")[3] == "0"
              and "10.0/100" in last("first")[10] and quiet(*spans["first"]))
        check("preserve_first", last("counter_reset")[9] == "回家 1/2" and "10.0/100" in last("counter_reset")[10])
        check("equal_target", "合计 100.0/100" in last("short")[10] and last("short")[9] == "回家 0/2"
              and output(*spans["short"]))
        check("new_group", last("above_home")[9] == "回家 1/2" and "40.0/100" in last("above_home")[10])
        check("quota_met", last("return")[3] == "0" and "101.0/100" in last("return")[10]
              and quiet(*spans["return"]))
        for phase in ("cut", "home_pause", "lost"):
            a, b = spans[phase]
            delay = .85 if phase == "lost" else .3
            check(phase + "_zero", zero(a, a+delay) and quiet(a+delay, b))
        check("active_before_loss", output(*spans["again"]))
        if any(x["input"].get("eventHudProtocol") == 2 for x in packets):
            check("center_causes", last("low")[13] == "can-stop" and last("over")[13] == "failure"
                  and last("short")[13] == "home")
            check("center_pause", last("home_pause")[13:15] == ["none", "0"])
            check("center_time", all(0 < int(h[14]) <= int(h[15]) == 3000
                  and int(h[4]) == (int(h[14])+999)//1000 for h in view("over") + view("short")))
        check("no_replay", last("fresh")[3] == "0" and quiet(*spans["fresh"]))
        check("independent_thresholds", last("edge_two")[8:10] == ["失败惩罚 2/3", "回家 0/2"]
              and last("edge_two")[3] == "0")
        before, merged = last("low_again"), last("overlap")
        check("merge_cause", before[13] == "can-stop" and merged[13] == "failure"
              and merged[8] == "失败惩罚 0/3" and output(*spans["overlap"]))
        until = deadline("low_again")
        check("keep_deadline", 0 < int(merged[14]) < int(before[14]) < 3000
              and abs(deadline("overlap") - until) < .15)
        end = spans["expired"][1]
        check("no_queued_event", last("expired")[3] == "0" and last("expired")[13] == "none"
              and until + .4 < end and zero(until - .15, until + .3) and quiet(until + .3, end))
        check("before_save_change", last("before_slot")[8:10] == ["失败惩罚 1/3", "回家 1/2"])
        for phase in ("new_slot", "unseen_start", "restarted"):
            check(phase, last(phase)[8:10] == ["失败惩罚 0/3", "回家 0/2"]
                  and last(phase)[3] == "0" and quiet(*spans[phase]))
        check("before_restart", last("restart_trip")[8] == "失败惩罚 1/3")
        for phase in ("lost", "hide"):
            a, b = spans[phase]
            check(phase + "_clear_once", sum(a <= x["at"] < b and x["hud"][2] == "0"
                  for x in events) == 1)
    else:
        # Observations are not equivalent to a human confirming the HUD rendered.
        evidence = {}
        previous_stage = None
        arrivals = []
        paused_since = None
        for x in packets:
            p = x["input"]
            if p.get("stage") not in ("None", "", None):
                evidence.setdefault("scenes", {})[p["stage"]] = p.get("earnRp")
                if p["stage"] == "Apart" and previous_stage not in (None, "Apart"):
                    arrivals.append((x["at"], p.get("earnRp")))
                previous_stage = p["stage"]
            if p.get("systemMenuOpen"):
                if paused_since is None:
                    paused_since = x["at"]
            elif paused_since is not None:
                if x["at"] - paused_since > .5:
                    check(f"menu_quiet_{p['sequence']}", quiet(paused_since+.3, x["at"]))
                paused_since = None
            if p.get("paused"):
                evidence["pause"] = True
            if p.get("gameOver"):
                evidence["game_over"] = True
            if p.get("maxNpcAlert", 0) >= .98:
                evidence["full_alert"] = True
        for x in events:
            h = x["hud"]
            if len(h) != event_sizes[h[0]] or h[2] != "1":
                continue
            if h[9] == "1/2" or h[8] == "失败惩罚 1/2":
                evidence["first_failure"] = True
            if h[9] == "回家 1/2" and h[6] == "在自宅" and h[3] == "0":
                evidence["first_return"] = h[10]
            if h[6] == "在自宅" and h[10].startswith("达标"):
                evidence["above_target"] = h[10]
            if h[3] == "1" and output(x["at"]-.15, x["at"]+.15):
                key = "home" if h[6] == "在自宅" else ("low" if h[7] == "惩罚中" else "failure")
                evidence[key + "_AB"] = True
        # Compare actual returns with the two independent wire outputs.
        # Skip unfinished windows instead of passing them during live monitoring.
        if packets and any(x["hud"][9].startswith("回家 ") for x in events if len(x["hud"]) >= 14):
            for i, (at, earned) in enumerate(arrivals, 1):
                if packets[-1]["at"] < at + .8:
                    break
                boxes = [x["hud"] for x in events if at+.15 < x["at"] < at+.8
                         and len(x["hud"]) >= 14 and x["hud"][2] == "1" and x["hud"][6] == "在自宅"]
                if not boxes:
                    checks[f"return_{i}"] = "PENDING"
                    continue
                box = boxes[-1]
                ab = output(at+.15, at+.8)
                print(f"Return {i}: earnRp={earned}  {box[9]}  {box[10]}  event_AB={ab}")
                if box[9] == "回家 1/2":
                    check(f"return_{i}_accumulate", box[3] == "0" and not ab)
                elif box[9] == "回家 0/2" and box[10].startswith("惩罚中"):
                    check(f"return_{i}_below_or_equal", ab and box[3] == "1")
                elif box[9] == "回家 0/2" and box[10].startswith("达标"):
                    check(f"return_{i}_above", not ab and box[3] == "0")
                else:
                    checks[f"return_{i}"] = "PENDING"
        print("OBSERVED", evidence)
        for name in ("pause", "full_alert", "game_over", "first_failure", "low_AB", "failure_AB",
                     "first_return", "home_AB", "above_target"):
            checks[name] = "OBSERVED" if evidence.get(name) else "PENDING"
        if not packets:
            checks["game_telemetry"] = "PENDING"
        print("PENDING", [k for k, v in checks.items() if v == "PENDING"])
    print(source, "inputs", len(packets), "eventHUD", len(events), "V4 RPC", len(bus))
    print("PASS", sum(v == "PASS" for v in checks.values()), "FAIL",
          [name for name, val in checks.items() if val == "FAIL"])
    return checks


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    path = Path(sys.argv[1])
    results = report(path)
    (path / "checks.json").write_text(json.dumps(results, indent=2))
    sys.exit(int("FAIL" in results.values()))

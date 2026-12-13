"""Synthetic UDP inputs for the game relay only."""
import json
from pathlib import Path
import socket
import sys
import time


def main():
    root = Path(sys.argv[1])
    link = json.loads((root / "link.json").read_text())
    if link["source"] != "synthetic" or link["input"] in (45678, 45679, 45680):
        raise ValueError("refusing to mix synthetic and game traffic")
    start = time.monotonic()
    seq = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock, \
            (root / "cases.jsonl").open("x", buffering=1) as log:
        def phase(name, duration, stage="Residence", earn=0, **delta):
            nonlocal seq
            at = time.monotonic()
            print(json.dumps({"name": name, "at": at}), file=log)
            while time.monotonic() - at < duration:
                seq += 1
                if stage:
                    pkt = dict(stage=stage, sequence=seq, monotonicMs=int(10000+(time.monotonic()-start)*1000),
                               earnRp=earn, currentRp=200, heartRate=65, hudProtocol=3, eventHudProtocol=2,
                               paused=False, gameOver=False, maxNpcAlert=0, currentSaveSlot=3)
                    pkt.update(delta)
                    sock.sendto(json.dumps(pkt).encode(), ("127.0.0.1", link["input"]))
                time.sleep(.06)
        phase("home", 1, "Apart")
        # Observed on game scene loads: the Unity thread stalls without losing sequence IDs.
        time.sleep(.9)
        phase("loading", .25, "None")
        phase("stall", 1.4)
        phase("pause", 1, paused=True)
        phase("gain", .7, earn=5)
        phase("low", 6.6, earn=5)
        phase("cut", .9, earn=5, paused=True)
        phase("resume", 1.8, earn=5)
        phase("alert", .8, earn=5, maxNpcAlert=1)
        phase("alert_reset", .35, earn=5)
        phase("refill", .55, earn=5, maxNpcAlert=1)
        phase("clear", .6, earn=10)
        phase("over", .8, earn=10, gameOver=True)
        phase("recover", 2.9, earn=10)
        phase("first", 1, "Apart", earn=10)
        phase("counter_reset", .35, "Apart")
        phase("second", 1, earn=90)
        phase("short", 1, "Apart", earn=90)
        phase("home_pause", .8, "Apart", earn=90, paused=True)
        phase("idle", 2, "Apart")
        phase("above_first", .6, earn=40)
        phase("above_home", .6, "Apart", earn=40)
        phase("above_reset", .4, "Apart")
        phase("enough", 1.2, earn=61)
        phase("return", 1, "Apart", earn=61)
        phase("again", 5.8, earn=61)
        phase("lost", 1.6, "")
        phase("fresh", .8, "Apart", earn=61)
        # Three failures overlap a low-rate event, without queuing another timer.
        phase("edge_one", .5, earn=62, maxNpcAlert=1)
        phase("edge_clear", .4, earn=62)
        phase("edge_two", .5, earn=62, maxNpcAlert=1)
        phase("low_again", 5.2, earn=62)
        phase("overlap", .6, earn=62, maxNpcAlert=1)
        phase("expired", 2.9, earn=62)
        phase("partial", .5, earn=63, maxNpcAlert=1)
        phase("before_slot", .55, "Apart", earn=63)
        phase("new_slot", .6, earn=5, currentSaveSlot=4, maxNpcAlert=1)
        phase("unseen_start", .6, "Apart", earn=5, currentSaveSlot=4)
        phase("restart_trip", .6, earn=15, currentSaveSlot=4, maxNpcAlert=1)
        seq = 0
        start = time.monotonic()
        phase("restarted", .65, "Apart", earn=15, currentSaveSlot=4)
        (root / "HIDE").touch()
        phase("hide", .9, "Apart", earn=15, currentSaveSlot=4)


if __name__ == "__main__":
    main()

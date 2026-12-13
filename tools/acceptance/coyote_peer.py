"""Standalone Coyote 3.0 APP peer. Only dependency: websockets >= 15."""
import argparse
import json
from pathlib import Path
import re
import time

from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosedOK


class Coyote:
    def __init__(self, cap):
        self.cap = cap
        self.values = [0, 0]
        self.expiry = [0., 0.]

    def status(self, now):
        for c in range(2):
            if now >= self.expiry[c]:
                self.values[c] = 0
        return list(self.values)

    def apply(self, request, now):
        method = request["m"]
        data = request.get("data", {})
        if method == "devices.get":
            a, b = self.status(now)
            slot = {"isMuted": False, "intensityMax": self.cap}
            return {"devices": [{
                "slotId": "fixture", "name": "Loopback fixture", "type": "COYOTE_030",
                "props": {"connectState": "connected", "intensityA": a, "intensityB": b,
                          "channelAStatus": 0, "channelBStatus": 0},
                "slotState": {"hasDevice": True, "channelA": slot, "channelB": slot}}]}
        if data.get("s") != "fixture":
            raise ValueError("unexpected slot")
        if method == "device.op.clear":
            return {}
        if method != "device.op" or data.get("p") != 1 or data.get("im") is not True:
            raise ValueError("invalid method or flags")
        c, kind, value = data["c"], data["t"], data["v"]
        if type(c) is not int or c not in (0, 1) or type(kind) is not int:
            raise ValueError("invalid task/channel")
        if kind == 7 and value == 0:
            self.values[c] = self.expiry[c] = 0
        elif kind == 4 and data.get("d") == 300 and type(value) is int and 0 <= value <= self.cap:
            self.values[c], self.expiry[c] = value, now + .3
        elif kind == 0 and data.get("d") == 100 and data.get("ver") == 3:
            if not (isinstance(value, list) and len(value) == 1 and isinstance(value[0], str)
                    and re.fullmatch("[0-9a-fA-F]{16}", value[0]) and self.status(now)[c]):
                raise ValueError("invalid or unleased frame")
        else:
            raise ValueError("unexpected task, duration or intensity")
        return {"type": kind, "channel": c, "slotId": "fixture", "reason": "completed"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("session", type=Path)
    parser.add_argument("--cap", type=int, choices=range(1, 101), default=12)
    args = parser.parse_args()
    target = json.loads((args.session / "app.json").read_text())
    url = f"ws://127.0.0.1:{int(target['ws'])}/?tid={target['tid']}"
    device = Coyote(args.cap)
    with (args.session / "device.jsonl").open("x", encoding="utf8", buffering=1) as trace, \
            connect(url, proxy=None, close_timeout=1, open_timeout=4) as ws:
        for expected in ("hello", "controller_attached"):
            if json.loads(ws.recv(timeout=4)).get("type") != expected:
                raise RuntimeError("unexpected APP handshake")
        while True:
            try:
                outer = json.loads(ws.recv(timeout=.2))
            except TimeoutError:
                device.status(time.monotonic())
                if (args.session / "STOP").exists():
                    break
                continue
            except ConnectionClosedOK:
                break
            if outer.get("type") == "heartbeat":
                continue
            req = outer["data"]
            at = time.monotonic()
            reply = {"t": "resp", "reqId": req["reqId"]}
            try:
                if outer["type"] != "message" or req["t"] != "req":
                    raise ValueError("invalid wrapper")
                reply["result"] = device.apply(req, at)
            except (ValueError, KeyError, TypeError) as exc:
                reply["error"] = str(exc)
            ws.send(json.dumps({"type": "message", "data": reply}))
            print(json.dumps({"at": at, "request": req, "reply": reply,
                              "levels": device.status(at)}), file=trace)


if __name__ == "__main__":
    main()

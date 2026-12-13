"""Reproduce the original event inputs and timing, excluding unrelated activity."""
import json
from pathlib import Path
import socket
import sys
import time


def main():
    root, source = map(Path, sys.argv[1:])
    link = json.loads((root / "link.json").read_text())
    if link["source"] != "replay" or link["input"] in (45678, 45679, 45680):
        raise ValueError("replay requires an isolated input port")
    origin = None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock, source.open(encoding="utf8") as log:
        for line in log:
            if not line.endswith("\n"):
                break
            row = json.loads(line)
            if "input" not in row or row.get("pending"):
                continue
            if origin is None:
                origin = time.monotonic() - row["at"]
            time.sleep(max(0, origin + row["at"] - time.monotonic()))
            sock.sendto(json.dumps(row["input"]).encode(), ("127.0.0.1", link["input"]))
        if origin is None:
            raise ValueError("no recorded telemetry")
        time.sleep(1)


if __name__ == "__main__":
    main()

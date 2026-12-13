"""Game-side UDP relay. No Qt, controller imports, device protocol or save commands."""
import argparse
import json
from pathlib import Path
import select
import socket
import time

HOST = "127.0.0.1"
FIELDS = ("sequence", "monotonicMs", "stage", "paused", "systemMenuOpen", "timeScale",
          "managedTimeScale", "earnRp", "currentRp", "maxNpcAlert", "gameOver", "hudProtocol",
          "eventHudProtocol", "currentSaveSlot")


def udp(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    sock.bind((HOST, port))
    return sock


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("session", type=Path)
    parser.add_argument("--source", choices=("live", "synthetic", "replay"), required=True)
    args = parser.parse_args()
    root = args.session
    live = args.source == "live"
    with udp(45678 if live else 0) as game, udp(0) as hud, udp(0) as tx, \
            (root / "game.jsonl").open("x", encoding="utf8", buffering=1) as trace:
        # In synthetic mode no game port is opened and nothing reaches the game.
        (root / "link.json").write_text(json.dumps({
            "source": args.source,
            "input": game.getsockname()[1], "hud": hud.getsockname()[1]}))
        destination = None
        while not (root / "STOP").exists():
            if not destination and (root / "app.json").exists():
                destination = (HOST, json.loads((root / "app.json").read_text())["telemetry"])
            for ready in select.select([game, hud], [], [], .15)[0]:
                raw, addr = ready.recvfrom(65535)
                if addr[0] != HOST:
                    continue
                row = {"at": time.monotonic()}
                try:
                    if ready == game:
                        packet = json.loads(raw)
                        if not isinstance(packet, dict) or not {"stage", "monotonicMs"} <= packet.keys():
                            continue
                        row["input"] = {k: packet[k] for k in FIELDS if k in packet}
                        if destination:
                            tx.sendto(raw, destination)
                        else:
                            row["pending"] = True
                    else:
                        parts = raw.decode("utf8").split("|")
                        if parts[0] not in ("MANAKA_EVENT_V1", "MANAKA_EVENT_V2", "MANAKA_HUD_V2", "MANAKA_HUD_V3"):
                            continue
                        row["hud"] = parts
                        if live:
                            tx.sendto(raw, (HOST, 45680))
                except (UnicodeError, ValueError, OSError) as exc:
                    row["error"] = type(exc).__name__
                print(json.dumps(row, ensure_ascii=False), file=trace)


if __name__ == "__main__":
    main()

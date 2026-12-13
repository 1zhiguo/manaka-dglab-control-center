"""One parent, three replaceable processes. No controller or simulator imports."""
import argparse
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--live", action="store_true")
    inputs.add_argument("--replay", type=Path, help="game.jsonl from an earlier live run")
    parser.add_argument("--seconds", type=int, default=1800)
    parser.add_argument("--cap", type=int, choices=range(1, 101), default=12,
                        metavar="1..100", help="APP-reported ceiling for the simulated device")
    args = parser.parse_args()
    mode = "live" if args.live else ("replay" if args.replay else "synthetic")
    root = HERE.parents[1] / "build/acceptance" / (mode + time.strftime("-%Y%m%d-%H%M%S"))
    root.mkdir(parents=True)
    print(root, flush=True)
    children = []

    def check():
        for proc in children:
            if proc.poll() is not None:
                raise RuntimeError(f"{proc.args[2]} exited with {proc.returncode}")

    def start(script, flag, *extra):
        child = subprocess.Popen([sys.executable, "-B", str(HERE / script), str(root), *extra],
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        children.append(child)
        deadline = time.monotonic() + 16
        while not (root / flag).exists():
            check()
            if time.monotonic() > deadline:
                raise TimeoutError(script)
            time.sleep(.05)
        return child

    try:
        start("game_link.py", "link.json", "--source", mode)
        start("app_host.py", "app.json")
        start("coyote_peer.py", "READY", "--cap", str(args.cap))
        print("READY", mode, flush=True)
        deadline = time.monotonic() + args.seconds
        if not args.live:
            if args.replay:
                command = [str(HERE / "replay.py"), str(root), str(args.replay)]
            else:
                command = [str(HERE / "scenarios.py"), str(root)]
            subprocess.run([sys.executable, "-B", *command], check=True)
            check()
        else:
            while time.monotonic() < deadline and not (root / "QUIT").exists():
                check()
                time.sleep(.3)
    finally:
        (root / "QUIT").touch()
        if len(children) >= 2:
            try:
                children[1].wait(6)
            except subprocess.TimeoutExpired:
                children[1].terminate()
        (root / "STOP").touch()
        for child in children:
            try:
                child.wait(3)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait(3)
    for child in children:
        if child.returncode:
            raise RuntimeError(f"{child.args[2]} exited with {child.returncode}")
    subprocess.run([sys.executable, "-B", str(HERE / "report.py"), str(root)], check=True)


if __name__ == "__main__":
    main()

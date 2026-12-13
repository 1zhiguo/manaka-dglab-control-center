"""Boot the production backend in a disposable profile, with local endpoints only."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys
import time
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("session", type=Path)
    args = parser.parse_args()
    root = args.session.resolve()
    profile = Path(os.environ["APPDATA"]) / "ManakaDGLab/config.json"
    # Copy only the existing consent version. Never write the user's configuration.
    consent = json.loads(profile.read_text(encoding="utf8")).get("agreement_version")
    os.environ["APPDATA"] = str(root / "profile")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python"))
    from PySide6.QtCore import QCoreApplication
    from qml_dashboard_prototype import backend, v4_integration

    if not consent or consent != backend.AGREEMENT_VERSION:
        raise SystemExit("This profile has not accepted this controller version")

    app = QCoreApplication([])
    config = backend.config_path()
    config.parent.mkdir(parents=True, exist_ok=True)
    link = json.loads((root / "link.json").read_text())
    settings = {
        "agreement_version": consent,
        "socket_protocol": "v4",
        "socket_lan_ip": "127.0.0.1",
        "hard_cap": 10, "output_max": 3, "min_strength": 1,
        "events": {
            "can_stop": True, "rp_seconds": 5, "rp_rate": 0.1,
            "failure": True, "failure_count": 3 if link["source"] == "synthetic" else 2,
            "home_rp_check": True, "trip_count": 2, "target_rp": 100,
            "punish_seconds": 3, "strength": 9, "coyote": True, "ovc": False, "hud": True,
        },
    }
    config.write_text(json.dumps(settings), encoding="utf-8")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    # The only factory adaptation is binding the production hub to loopback.
    hub_cls = v4_integration.DGLabV4Hub

    def local_hub(events, **kwargs):
        kwargs.update(host="127.0.0.1", lan_ip="127.0.0.1", port=0)
        return hub_cls(events, **kwargs)

    with patch.multiple(backend, HUD_PORT=link["hud"], UDP_PORT=port), \
            patch.object(v4_integration, "DGLabV4Hub", local_hub):
        run_controller(app, backend, root)


def run_controller(app, backend, root):
    ctl = backend.ControlCenterBackend()
    hub = ctl.v4_hub
    try:
        deadline = time.monotonic() + 12
        enabled = False
        while not (root / "QUIT").exists():
            app.processEvents()
            if not enabled and time.monotonic() > deadline:
                raise RuntimeError("startup timeout: " + str(ctl.log_lines[-6:]))
            if hub.server_ready and ctl.worker.receiver and not (root / "app.json").exists():
                if not ctl.worker.is_alive() or ctl.worker.receiver.getsockname() != ("127.0.0.1", backend.UDP_PORT):
                    raise RuntimeError("UDP binding failed")
                tmp = root / "app.tmp"
                tmp.write_text(json.dumps({"ws": hub.port, "tid": hub.controller_id,
                                           "telemetry": backend.UDP_PORT}))
                tmp.replace(root / "app.json")
            if not enabled and ctl.device_connected_value:
                ctl.toggleOutput()
                if not ctl.auto_output_enabled:
                    raise RuntimeError("output was blocked")
                enabled = True
                (root / "READY").touch()
            if (root / "HIDE").exists() and ctl.eventSettings["hud"]:
                ctl.saveEventSettings({**ctl.eventSettings, "hud": False})
            time.sleep(.008)
    finally:
        ctl.shutdown()


if __name__ == "__main__":
    main()

"""Check event and acceptance imports without starting Qt or opening sockets."""

import ast
from pathlib import Path
import sys
import unittest

PYTHON = Path(__file__).resolve().parent
ACCEPTANCE = PYTHON.parent / "tools" / "acceptance"


def imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                yield item.name
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level + (node.module or "")
            for item in node.names:
                yield prefix + "." + item.name


class EventBoundaryTests(unittest.TestCase):
    def check_imports(self, path, *extra):
        allowed = sys.stdlib_module_names.union(extra)
        for name in imports(path):
            self.assertIn(name.split(".")[0], allowed, f"{path.name} imports {name}")

    def test_rules_and_hud_encoder_are_independent(self):
        self.check_imports(PYTHON / "manaka_events.py")
        self.check_imports(PYTHON / "manaka_event_hud.py")

    def test_only_host_loads_controller_and_only_peer_uses_websockets(self):
        self.check_imports(ACCEPTANCE / "app_host.py", "PySide6", "qml_dashboard_prototype")
        self.check_imports(ACCEPTANCE / "coyote_peer.py", "websockets")
        for name in ("game_link", "scenarios", "replay", "run", "report"):
            with self.subTest(script=name):
                self.check_imports(ACCEPTANCE / f"{name}.py")

    def test_production_does_not_import_acceptance(self):
        for path in PYTHON.rglob("*.py"):
            if path.name.startswith("test_") or any(part.startswith(".") for part in path.relative_to(PYTHON).parts):
                continue
            for name in imports(path):
                self.assertNotIn("acceptance", name.split("."), str(path))
                self.assertNotIn(name.split(".")[0], {"app_host", "game_link", "coyote_peer"}, str(path))


if __name__ == "__main__":
    unittest.main()

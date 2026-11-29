import json
import unittest
from types import SimpleNamespace
from modules import mascot_live3d


class Live3DStateTests(unittest.TestCase):
    def test_state_only_and_sleep(self):
        rt = SimpleNamespace(hub=SimpleNamespace(state="speaking", secret="hidden"),
            engine=SimpleNamespace(flags={"sleep": False, "mic": True}))
        self.assertEqual(json.loads(mascot_live3d.frame(rt)),
            {"v": 1, "kind": "state", "state": "speaking"})
        for state in ("idle", "listening", "thinking", "working", "greeting"):
            rt.hub.state = state
            self.assertEqual(json.loads(mascot_live3d.frame(rt))["state"], state)
        rt.hub.state = "unknown"
        self.assertEqual(json.loads(mascot_live3d.frame(rt))["state"], "idle")
        rt.hub.state = "speaking"
        rt.engine.flags["sleep"] = True
        self.assertEqual(json.loads(mascot_live3d.frame(rt))["state"], "idle")

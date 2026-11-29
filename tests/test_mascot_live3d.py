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


    def test_visibility_and_existing_voice_path(self):
        from unittest.mock import Mock
        rt = SimpleNamespace(hub=SimpleNamespace(state="idle"),
            engine=SimpleNamespace(flags={"mic": True, "speak": True}),
            config=SimpleNamespace(load_settings=lambda: {}),
            bridge=Mock(), _show_main=Mock())
        surface = mascot_live3d.Surface(rt, Mock())
        self.assertEqual(json.loads(mascot_live3d.frame(rt, False))["visible"], False)
        surface.dispatch("talk")
        rt.bridge.listen_once.assert_not_called()
        surface.active = True
        surface.dispatch("talk")
        finish = rt.bridge.listen_once.call_args.kwargs["finish"]
        self.assertFalse(finish.is_set())
        surface.dispatch("talk")
        self.assertTrue(finish.is_set())
        rt.bridge.listen_once.assert_called_once()
        surface.dispatch("mic")
        rt.bridge.set_flag.assert_called_once_with("mic", False)
        surface.dispatch("console")
        rt._show_main.assert_called_once()
        surface.toggle()
        self.assertFalse(surface.is_visible())

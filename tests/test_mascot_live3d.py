import json
import unittest
from types import SimpleNamespace
from modules import mascot_live3d


class Live3DStateTests(unittest.TestCase):
    def test_workspace_state_reports_current_pc_owner(self):
        from types import SimpleNamespace
        rt=SimpleNamespace(hub=SimpleNamespace(state='idle'),engine=SimpleNamespace(flags={},pc_profile=lambda:SimpleNamespace(slug='alice')))
        self.assertEqual(json.loads(mascot_live3d.frame(rt))['owner'],'alice')
        rt.engine.pc_profile=lambda:SimpleNamespace(slug='bob')
        self.assertEqual(json.loads(mascot_live3d.frame(rt))['owner'],'bob')

    def test_state_only_and_sleep(self):
        rt = SimpleNamespace(hub=SimpleNamespace(state="speaking", secret="hidden"),
            engine=SimpleNamespace(flags={"sleep": False, "mic": True}))
        self.assertEqual(json.loads(mascot_live3d.frame(rt)),
            {"v": 1, "kind": "state", "state": "speaking", "mouthLevel": 0.0, "micEnabled": True, "soundEnabled": True})
        for state in ("idle", "listening", "thinking", "working", "greeting"):
            rt.hub.state = state
            self.assertEqual(json.loads(mascot_live3d.frame(rt))["state"], state)
        rt.hub.state = "unknown"
        self.assertEqual(json.loads(mascot_live3d.frame(rt))["state"], "idle")
        rt.hub.state = "speaking"
        rt.engine.flags["sleep"] = True
        self.assertEqual(json.loads(mascot_live3d.frame(rt))["state"], "idle")


    def test_actual_audio_flags_are_presentational(self):
        rt = SimpleNamespace(hub=SimpleNamespace(state="idle"),
            engine=SimpleNamespace(flags={"mic": False, "speak": False}))
        value = json.loads(mascot_live3d.frame(rt))
        self.assertFalse(value["micEnabled"])
        self.assertFalse(value["soundEnabled"])
        self.assertEqual(rt.engine.flags, {"mic": False, "speak": False})

    def test_visibility_and_existing_voice_path(self):
        from unittest.mock import Mock
        rt = SimpleNamespace(hub=SimpleNamespace(state="idle"),
            engine=SimpleNamespace(flags={"mic": True, "speak": True}),
            config=SimpleNamespace(load_settings=lambda: {}),
            bridge=Mock(), _show_main=Mock())
        surface = mascot_live3d.Surface(rt, Mock(), Mock())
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


    def test_no_legacy_mascot_or_asset_fallback(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        for path in ("modules/mascot_window.py", "modules/mascot_face_runtime.py",
                     "modules/mascot_dock.py", "modules/mascot_hud.py",
                     "modules/mascot_bubble.py", "webui/mascot.js", "webui/mascot"):
            self.assertFalse((root / path).exists(), path)
        web = (root / "web.py").read_text(encoding="utf-8")
        entry = web.split("def _start_mascot()", 1)[1].split("def serve(", 1)[0]
        self.assertIn("mascot_live3d.start", entry)
        self.assertNotIn("mascot_window", entry)
        self.assertNotIn("_run_widget()", web.split("    mascot_ready =", 1)[1])
        html = (root / "webui" / "nx.html").read_text(encoding="utf-8")
        self.assertNotIn("/mascot.js", html)
        home = (root / "webui" / "home-console.js").read_text(encoding="utf-8")
        self.assertIn('id="reactor-canvas"', home)
        self.assertNotIn('class="mascot"', home)


    def test_audio_frame_from_device_timed_pcm(self):
        import struct
        import threading
        from unittest.mock import patch
        from modules import mascot_audio_meter as meter
        self.addCleanup(meter.enable, False)
        meter.enable(True)
        rt = SimpleNamespace(hub=SimpleNamespace(state="speaking"),
            engine=SimpleNamespace(flags={"speak": True, "sleep": False}))
        cancel = threading.Event()
        info = SimpleNamespace(outputBufferDacTime=10.1, currentTime=10.0)
        with patch.object(meter.time, "monotonic", return_value=100.0):
            meter.observe(struct.pack("<1024h", *([5000] * 1024)),
                          1024, 24000, info, cancel)
        with patch.object(meter.time, "monotonic", return_value=100.02):
            self.assertEqual(json.loads(mascot_live3d.frame(rt))["mouthLevel"], 0)
        with patch.object(meter.time, "monotonic", return_value=100.12):
            self.assertGreater(json.loads(mascot_live3d.frame(rt))["mouthLevel"], .5)
            rt.engine.flags["speak"] = False
            self.assertEqual(json.loads(mascot_live3d.frame(rt))["mouthLevel"], 0)
            rt.engine.flags["speak"] = True
            rt.hub.state = "listening"
            self.assertEqual(json.loads(mascot_live3d.frame(rt))["mouthLevel"], 0)
            rt.hub.state = "speaking"
            cancel.set()
            self.assertEqual(json.loads(mascot_live3d.frame(rt))["mouthLevel"], 0)

class Live3DReaderTests(unittest.TestCase):
    def _surface(self, lines):
        from unittest.mock import Mock
        process = Mock()
        channel = Mock()
        channel.makefile.return_value.readline.side_effect = lines
        rt = SimpleNamespace(config=SimpleNamespace(load_settings=lambda: {"widget_on": True}))
        return mascot_live3d.Surface(rt, process, channel)

    def test_blank_windows_line_is_not_an_error(self):
        from unittest.mock import patch
        # Canlı log (1 Aralık 02:06): Electron açılışta b"\r\n" yazıyor; json.loads
        # "line 2 column 1 (char 2)" hatası veriyordu ve her açılışta sahte ERROR +
        # Traceback kaydediliyordu. Boş satır mesaj değildir.
        surface = self._surface([b"\r\n", b"\r", b"\n",
                                 b'{"v": 1, "kind": "ready"}\n', b""])
        with patch.object(mascot_live3d, "_record_failure") as failure:
            surface.read()
        failure.assert_not_called()
        self.assertTrue(surface.ready.is_set())

    def test_real_garbage_is_still_reported(self):
        from unittest.mock import patch
        surface = self._surface([b'{"v": 1, "kind": "ready"}\n', b'{"v":1,\n', b""])
        with patch.object(mascot_live3d, "_record_failure") as failure:
            surface.read()
        failure.assert_called_once_with("mascot_live3d:input")
        self.assertTrue(surface.ready.is_set())

    def test_eof_is_not_renderer_ready(self):
        surface = self._surface([b""])
        surface.read()
        self.assertTrue(surface.startup_done.is_set())
        self.assertTrue(surface.stopped.is_set())
        self.assertFalse(surface.ready.is_set())

    def test_authenticated_loopback_channel_rejects_wrong_token(self):
        import socket
        import threading
        import time
        token = "a" * 64
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(4)
            address = listener.getsockname()
            def client():
                with socket.create_connection(address) as wrong:
                    wrong.sendall(b"b" * 64 + b"\n")
                with socket.create_connection(address) as right:
                    right.sendall(token.encode() + b"\n" + b'{"v":1,"kind":"ready"}\n')
            thread = threading.Thread(target=client)
            thread.start()
            with mascot_live3d._accept_parent(listener, token, time.monotonic() + 5) as channel:
                with channel.makefile("rb") as reader:
                    self.assertEqual(json.loads(reader.readline())["kind"], "ready")
            thread.join(5)
            self.assertFalse(thread.is_alive())

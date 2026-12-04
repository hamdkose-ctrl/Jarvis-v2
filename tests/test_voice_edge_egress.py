"""Edge TTS çevrimiçi taşıması: kapı, gizlilik modu ve denetim sözleşmesi."""
import asyncio
import sys
import threading
import aiohttp
import time
import types
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from modules import egress_gate, voice_edge, voice_edge_warm


def _fake_edge_modules():
    package = types.ModuleType("edge_tts")
    package.__path__ = []
    communicate = types.ModuleType("edge_tts.communicate")
    communicate.connect_id = lambda: "id"
    constants = types.ModuleType("edge_tts.constants")
    constants.SEC_MS_GEC_VERSION = "1"
    constants.WSS_HEADERS = {}
    constants.WSS_URL = "wss://speech.platform.bing.com/test"
    drm = types.ModuleType("edge_tts.drm")
    drm.DRM = type("DRM", (), {
        "generate_sec_ms_gec": staticmethod(lambda: "0"),
        "headers_with_muid": staticmethod(lambda headers: headers),
    })
    return {
        "edge_tts": package,
        "edge_tts.communicate": communicate,
        "edge_tts.constants": constants,
        "edge_tts.drm": drm,
    }


class _FakeWS:
    def __init__(self):
        self.closed = False
        self.sent = []

    async def send_str(self, data):
        self.sent.append(data)

    async def receive(self):
        return SimpleNamespace(type=aiohttp.WSMsgType.TEXT, data="Path:turn.end")


class EdgeTtsEgressTests(unittest.TestCase):
    def setUp(self):
        egress_gate._AUDIT.clear()

    def _warm(self):
        warm = voice_edge_warm._Warm()
        warm._ws = SimpleNamespace(closed=False)
        warm._used_at = time.monotonic()
        warm._destination = voice_edge_warm.EDGE_DESTINATION
        return warm

    def test_connection_is_refused_in_hidden_mode_before_session(self):
        warm = voice_edge_warm._Warm()
        with patch.object(egress_gate.privacy, "mode", return_value="gizli"), \
             patch("aiohttp.ClientSession") as session:
            with self.assertRaises(egress_gate.EgressDenied):
                asyncio.run(warm._connect())
        session.assert_not_called()
        # Bağlantı yoklaması yüksek frekanslıdır; karar son-30 halkasını doldurmaz.
        self.assertFalse(any(row["purpose"] == "Edge TTS sıcak bağlantısı"
                             for row in egress_gate.recent(limit=30)))

    def test_normal_connection_opens_without_audit_noise(self):
        session = MagicMock()
        session.ws_connect = AsyncMock(return_value=SimpleNamespace(closed=False))
        session.close = AsyncMock()
        warm = voice_edge_warm._Warm()
        with patch.dict(sys.modules, _fake_edge_modules()), \
             patch.object(egress_gate.privacy, "mode", return_value="normal"), \
             patch("aiohttp.ClientSession", return_value=session):
            asyncio.run(warm._connect())
        session.ws_connect.assert_awaited_once()
        self.assertFalse(any(row["purpose"] == "Edge TTS sıcak bağlantısı"
                             for row in egress_gate.recent(limit=30)))

    def test_warm_text_is_refused_in_hidden_mode_before_send(self):
        warm = self._warm()
        ws = _FakeWS()
        warm._ws = ws
        with patch.object(egress_gate.privacy, "mode", return_value="gizli"):
            with self.assertRaises(egress_gate.EgressDenied):
                asyncio.run(warm._turn_locked(
                    "Merhaba", "tr-TR-AhmetNeural", "+0%", "+0Hz"))
        self.assertEqual(ws.sent, [])
        row = [entry for entry in egress_gate.recent(limit=30)
               if entry["purpose"] == "Edge TTS sentezi"][-1]
        self.assertEqual(row["operation"], egress_gate.MESSAGE_SEND)
        self.assertEqual(row["destination"], "speech.platform.bing.com")
        self.assertFalse(row["ok"])

    def test_warm_text_is_allowed_in_normal_mode_and_recorded(self):
        warm = self._warm()
        ws = _FakeWS()
        warm._ws = ws
        with patch.object(egress_gate.privacy, "mode", return_value="normal"):
            self.assertEqual(asyncio.run(warm._turn_locked(
                "Merhaba", "tr-TR-AhmetNeural", "+0%", "+0Hz")), b"")
        self.assertEqual(len(ws.sent), 2)
        row = [entry for entry in egress_gate.recent(limit=30)
               if entry["purpose"] == "Edge TTS sentezi"][-1]
        self.assertEqual(row["operation"], egress_gate.MESSAGE_SEND)
        self.assertEqual(row["destination"], "speech.platform.bing.com")
        self.assertTrue(row["ok"])

    def test_cold_stream_is_refused_in_hidden_mode_before_edge_tts(self):
        # Kapı edge_tts içe aktarımından önce reddeder; sahte bir Communicate
        # hedefi kurmak gerçek paketi yükleyip sonraki testlerin yalıtımını bozar.
        with patch.object(egress_gate.privacy, "mode", return_value="gizli"):
            with self.assertRaises(egress_gate.EgressDenied):
                asyncio.run(voice_edge.EdgeSynthesizer()._stream(
                    "tr-TR-AhmetNeural", "Merhaba", "+0%", "+0Hz", threading.Event()))

    def test_public_synthesizer_wraps_hidden_denial_without_network(self):
        voice = SimpleNamespace(backend="edge", asset_id="tr-TR-AhmetNeural", speaking_rate=0)
        with patch.object(egress_gate.privacy, "mode", return_value="gizli"), \
             patch.object(voice_edge, "_warm_audio", return_value=b""):
            with self.assertRaises(voice_edge.EdgeVoiceUnavailable):
                voice_edge.EdgeSynthesizer()(voice, "Merhaba", threading.Event())


if __name__ == "__main__":
    unittest.main()
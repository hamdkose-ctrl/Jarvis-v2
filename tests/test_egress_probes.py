"""Ham TCP internet yoklamaları: kapı, sessiz denetim ve gizlilik modu."""
from __future__ import annotations

import unittest
from unittest import mock

import web
from modules import diagnose, egress_gate, ollama_hint


class _Connection:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class EgressProbeTests(unittest.TestCase):
    def test_quiet_check_is_not_written_to_the_audit_ring(self):
        destination = "https://audit-quiet.example/probe"
        with mock.patch("modules.privacy.mode", return_value="normal"):
            egress_gate.check(
                destination=destination, purpose="test",
                operation=egress_gate.HTTP_REQUEST,
                data_class=egress_gate.PUBLIC, permission=True, audit=False)
            self.assertFalse(any("audit-quiet.example" in row["destination"]
                                 for row in egress_gate.recent(30)))
            egress_gate.check(
                destination=destination, purpose="test",
                operation=egress_gate.HTTP_REQUEST,
                data_class=egress_gate.PUBLIC, permission=True)
            self.assertTrue(any("audit-quiet.example" in row["destination"]
                                for row in egress_gate.recent(30)))

    def test_web_ping_does_not_connect_in_private_mode(self):
        sampler = web.Sampler()
        with mock.patch("modules.privacy.mode", return_value="gizli"), \
                mock.patch("socket.create_connection") as connect:
            sampler._ping()
        self.assertFalse(sampler.online)
        connect.assert_not_called()

    def test_web_ping_still_measures_in_normal_mode(self):
        sampler = web.Sampler()
        connection = _Connection()
        with mock.patch("modules.privacy.mode", return_value="normal"), \
                mock.patch("socket.create_connection", return_value=connection) as connect:
            sampler._ping()
        self.assertTrue(sampler.online)
        self.assertTrue(connection.closed)
        connect.assert_called_once()

    def test_diagnose_probe_reports_privacy_block_without_a_socket(self):
        with mock.patch("modules.privacy.mode", return_value="yerel"), \
                mock.patch("modules.diagnose.socket.create_connection") as connect:
            result = diagnose.check_internet()
        self.assertEqual(result["status"], "warn")
        self.assertIn("Yoklama kapalı", result["detail"])
        connect.assert_not_called()

    def test_diagnose_probe_uses_the_gate_in_normal_mode(self):
        with mock.patch("modules.privacy.mode", return_value="normal"), \
                mock.patch("modules.diagnose.socket.create_connection") as connect:
            result = diagnose.check_internet()
        self.assertEqual(result["status"], "ok")
        connect.assert_called_once()

    def test_ollama_hint_does_not_probe_in_private_mode(self):
        with mock.patch("modules.privacy.mode", return_value="gizli"), \
                mock.patch("modules.ollama_hint.socket.create_connection") as connect:
            self.assertTrue(ollama_hint._probe())
        connect.assert_not_called()

    def test_ollama_hint_probes_in_normal_mode(self):
        connection = _Connection()
        with mock.patch("modules.privacy.mode", return_value="normal"), \
                mock.patch("modules.ollama_hint.socket.create_connection",
                           return_value=connection) as connect:
            self.assertTrue(ollama_hint._probe())
        connect.assert_called_once()


if __name__ == "__main__":
    unittest.main()
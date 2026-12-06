import unittest
from types import SimpleNamespace
from unittest.mock import patch
from modules import llm


class CrossDeviceContinuityTests(unittest.TestCase):
    def test_same_owner_sees_same_open_work_across_devices_without_new_authority(self):
        from modules import continuity

        goals = [{"id":"a"*16,"state":"running","verification_status":"checked"}]
        with llm.owner_context("hamdi"), patch("modules.team_center.jobs_snapshot",
                return_value=(goals, [])) as view:
            work_pc = continuity.snapshot("hamdi", device_id="work-pc", session_id="session-a")
            home_pc = continuity.snapshot("hamdi", device_id="home-pc", session_id="session-b")
        self.assertEqual(work_pc["goals"], home_pc["goals"])
        self.assertEqual(work_pc["goals"], goals)
        self.assertEqual(view.call_count, 2)
        view.assert_called_with("hamdi", canonical_only=True)
        self.assertNotIn("task", work_pc)
        self.assertEqual(work_pc["device_id"], "work-pc")
        self.assertEqual(home_pc["session_id"], "session-b")
        self.assertEqual(work_pc["authority"], "core")
        self.assertFalse(work_pc["permission_granted"])

    def test_device_identity_is_metadata_not_owner_override(self):
        from modules import continuity

        with llm.owner_context("hamdi"), patch("modules.team_center.jobs_snapshot", return_value=([], [])) as view:
            snap = continuity.snapshot("hamdi", device_id="ebru", session_id="phone-1")
            with self.assertRaises(PermissionError):
                continuity.snapshot("ebru", device_id="hamdi")
            view.assert_called_once_with("hamdi", canonical_only=True)

        self.assertEqual(snap["owner"], "hamdi")
        self.assertEqual(snap["device_id"], "ebru")
        self.assertEqual(snap["goals"], [])
        self.assertNotIn("task", snap)
        self.assertFalse(snap["permission_granted"])

    def test_web_bridge_uses_current_authenticated_profile(self):
        from web_chat import WebChat

        bridge = WebChat()
        bridge._runtime = SimpleNamespace(_p=lambda: SimpleNamespace(slug="hamdi"))
        expected = {"owner": "hamdi", "authority": "core", "permission_granted": False}
        with patch("modules.continuity.snapshot", return_value=expected) as snapshot:
            result = bridge.continuity("work-pc", "conversation-7")

        snapshot.assert_called_once_with("hamdi", device_id="work-pc", session_id="conversation-7")
        self.assertEqual(result, expected)


if __name__ == "__main__":
    unittest.main()

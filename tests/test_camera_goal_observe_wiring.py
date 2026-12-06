from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from modules import goal_tools


class CameraGoalObserveWiringTests(unittest.TestCase):
    def _runtime(self):
        profile = SimpleNamespace(slug='hamdi')
        vision = SimpleNamespace(mode=lambda: 'camera', snapshot_path=lambda: None)
        return SimpleNamespace(
            profile=profile,
            _cur_source='yazı',
            pc_profile=lambda: profile,
            vision=vision,
            ask_image=lambda path, question, guard, strict=False: 'görüntü sonucu',
        )

    def test_camera_target_is_valid_remote_device_selector(self):
        data = {'kind':'camera','question':'Ne görüyorsun?','target':'phone-1'}
        self.assertEqual(data, goal_tools.validate('observe', data))

    def test_remote_camera_snapshot_uses_existing_strict_vision_path(self):
        runtime = self._runtime()
        fd, name = tempfile.mkstemp(suffix='.jpg')
        os.close(fd)
        Path(name).write_bytes(b'jpeg')
        try:
            with patch('modules.camera_bridge.snapshot_path', return_value=name) as snapshot:
                result = goal_tools.execute(
                    runtime,
                    'observe',
                    {'kind':'camera','question':'Ne görüyorsun?','target':'phone-1'},
                    {},
                    {'job_id':'j1','task_id':'t1','request':'telefon kamerasını incele'},
                )
            snapshot.assert_called_once_with('hamdi', 'phone-1')
            self.assertEqual(result['state'], 'done')
            self.assertEqual(result['local_evidence'], 'observe')
            self.assertEqual(result['source_kind'], 'camera')
            self.assertEqual(result['source_target'], 'phone-1')
            self.assertFalse(Path(name).exists())
        finally:
            Path(name).unlink(missing_ok=True)

    def test_direct_screen_ocr_and_goal_use_same_fresh_capture_not_open_camera(self):
        from modules import engine_intents, engine_tools, vision
        runtime = self._runtime()
        runtime.profile.system_prompt = Mock(return_value='Jarvis')
        runtime.vision.snapshot_path = Mock(side_effect=AssertionError('Camera is not screen'))
        paths = []
        def capture(path):
            paths.append(path)
            Path(path).write_bytes(b'screen frame')
        runtime.desktop = SimpleNamespace(screenshot=Mock(side_effect=capture))
        runtime.ask_image = Mock(return_value='Ekran metni')
        with patch('modules.privacy.blocked', return_value=None), \
             patch.object(vision, 'analyze_frame', wraps=vision.analyze_frame) as analyze:
            self.assertEqual(engine_intents.dispatch(runtime, 'screen_analyze', {'question':'Ekranda ne var?'},
                                                   'Ekranı incele', 'ekranı incele'), 'Ekran metni')
            self.assertEqual(engine_tools._screen_ocr(runtime, 'Metni oku'), 'Ekran metni')
            result = goal_tools.execute(runtime, 'observe', {'kind':'screen','question':'İncele'}, {},
                                       {'job_id':'j1','task_id':'t1','request':'Ekranı incele'})
        self.assertEqual(analyze.call_count, 3)
        self.assertEqual(result['source_kind'], 'screen')
        self.assertEqual(len(set(paths)), 3)
        runtime.vision.snapshot_path.assert_not_called()
        self.assertTrue(all(call.kwargs['strict'] is True for call in runtime.ask_image.call_args_list))
        self.assertTrue(all(not Path(path).exists() for path in paths))

    def test_share_changes_before_send_and_model_failure_delete_the_frame(self):
        from modules import vision
        runtime = self._runtime()
        runtime.ask_image = Mock(side_effect=RuntimeError('model unavailable'))
        for changed in (True, False):
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as frame:
                frame.write(b'frame')
                name = frame.name
            def snapshot():
                if changed:
                    runtime.vision.mode.return_value = 'screen'
                return name
            runtime.vision = SimpleNamespace(mode=Mock(return_value='camera'), snapshot_path=snapshot)
            with patch('modules.privacy.blocked', return_value=None):
                with self.assertRaises(vision.ObservationUnavailable if changed else RuntimeError):
                    vision.analyze_frame(runtime, 'camera', 'Ne var?', shared=True)
            self.assertFalse(Path(name).exists())
            if changed:
                runtime.ask_image.assert_not_called()
            else:
                runtime.ask_image.assert_called_once()

    def test_privacy_changes_after_capture_prevents_model_call(self):
        from modules import vision
        runtime = self._runtime()
        names = []
        def capture(path):
            names.append(path)
            Path(path).write_bytes(b'frame')
        runtime.desktop = SimpleNamespace(screenshot=capture)
        runtime.ask_image = Mock()
        with patch('modules.privacy.blocked', side_effect=[None, 'İzin kapandı']):
            with self.assertRaises(vision.ObservationUnavailable):
                vision.analyze_frame(runtime, 'screen', 'Ne var?')
        runtime.ask_image.assert_not_called()
        self.assertEqual(len(names), 1)
        self.assertFalse(Path(names[0]).exists())

    def test_local_camera_without_target_keeps_existing_share_precondition(self):
        runtime = self._runtime()
        runtime.vision = SimpleNamespace(mode=lambda: None, snapshot_path=lambda: None)
        with self.assertRaises(goal_tools.NotStarted):
            goal_tools.execute(
                runtime,
                'observe',
                {'kind':'camera','question':'Ne görüyorsun?'},
                {},
                {'job_id':'j1','task_id':'t1','request':'kamerayı incele'},
            )


if __name__ == '__main__':
    unittest.main()

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from modules import mascot_audio_meter, mascot_face_runtime as face


class HybridFaceTests(unittest.TestCase):
    def test_mouth_changes_only_mapped_face_pixels(self):
        x, y, w, h = face.CROP
        uv = np.full((h, w, 2), 65535, dtype="<u2")
        # Map a rectangle covering the authored mouth.
        uu, vv = np.meshgrid(np.arange(240, 390), np.arange(260, 350))
        uv[:90, :150, 0] = uu * 16
        uv[:90, :150, 1] = vv * 16
        encoded = io.BytesIO()
        Image.new("RGBA", face.SIZE, (25, 25, 25, 255)).save(encoded, format="WEBP", lossless=True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.jclip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("manifest.json", json.dumps({
                    "size": list(face.SIZE), "crop": list(face.CROP), "fps": 30, "frames": 1}))
                archive.writestr("body/0000.webp", encoded.getvalue())
                archive.writestr("map/0000.bin", uv.tobytes())
            stream = face.HybridFrameStream(path, size=face.SIZE)
            try:
                with patch.object(mascot_audio_meter, "aperture", return_value=0.0):
                    quiet = np.asarray(stream[0])
                with patch.object(mascot_audio_meter, "aperture", return_value=1.0):
                    speaking = np.asarray(stream[0])
                changed = np.any(quiet != speaking, axis=2)
                self.assertTrue(changed.any())
                changed[y:y + h, x:x + w] = False
                self.assertFalse(changed.any())
            finally:
                stream.close()
            self.assertEqual(len(stream), 0)

    def test_shipped_hybrid_asset_decodes_real_body_and_face_maps(self):
        path = Path(__file__).resolve().parents[1] / "webui" / "mascot" / "konusma.jclip"
        self.assertTrue(path.is_file())
        stream = face.HybridFrameStream(path, size=face.SIZE)
        try:
            self.assertEqual(len(stream), 540)
            self.assertEqual(stream.fps, 30)
            changes = []
            for index in (0, 270, 539):
                with patch.object(mascot_audio_meter, "aperture", return_value=0.0):
                    quiet = np.asarray(stream[index])
                with patch.object(mascot_audio_meter, "aperture", return_value=1.0):
                    speaking = np.asarray(stream[index])
                self.assertEqual(quiet.shape, (618, 480, 4))
                changes.append(bool(np.any(quiet != speaking)))
                self.assertEqual(int(quiet[0, 0, 3]), 0)
            self.assertTrue(any(changes), "shipped face maps never change with audio")
        finally:
            stream.close()


    def test_real_face_shapes_follow_state_and_ignore_audio_outside_speech(self):
        path = Path(__file__).resolve().parents[1] / "webui" / "mascot" / "konusma.jclip"
        frames = {}
        for state in ("idle", "listening", "thinking", "working", "greeting", "happy"):
            with patch.object(face.time, "monotonic", return_value=10.0):
                stream = face.HybridFrameStream(path, size=face.SIZE, state=state)
                try:
                    with patch.object(mascot_audio_meter, "aperture", return_value=0.0):
                        quiet = np.array(stream[0])
                    with patch.object(mascot_audio_meter, "aperture", return_value=1.0) as meter:
                        loud = np.array(stream[0])
                    meter.assert_not_called()
                    self.assertTrue(np.array_equal(quiet, loud), state)
                    frames[state] = quiet
                finally:
                    stream.close()
        x, y, w, h = face.CROP
        for state in ("listening", "thinking", "working", "greeting", "happy"):
            changed = np.any(frames["idle"] != frames[state], axis=2)
            self.assertTrue(changed.any(), state)
            changed[y:y+h, x:x+w] = False
            self.assertFalse(changed.any(), state)

    def test_new_shipped_motion_packages_decode_first_middle_last(self):
        root = Path(__file__).resolve().parents[1] / "webui" / "mascot"
        for name, count, state in (("calisma", 450, "working"),
                                   ("konusma2", 519, "speaking_alt")):
            with self.subTest(clip=name):
                stream = face.HybridFrameStream(root / (name + ".jclip"),
                                                size=face.SIZE, state=state)
                try:
                    self.assertEqual(len(stream), count)
                    self.assertEqual(stream.fps, 30)
                    with patch.object(face.time, "monotonic", return_value=stream.started):
                        for index in (0, count // 2, count - 1):
                            with patch.object(mascot_audio_meter, "aperture", return_value=0.0):
                                quiet = np.asarray(stream[index])
                            with patch.object(mascot_audio_meter, "aperture", return_value=1.0) as meter:
                                loud = np.asarray(stream[index])
                            self.assertEqual(quiet.shape, (618, 480, 4))
                            self.assertEqual(int(quiet[0, 0, 3]), 0)
                            if state == "working":
                                meter.assert_not_called()
                                self.assertTrue(np.array_equal(quiet, loud))
                            else:
                                self.assertTrue(np.any(quiet != loud))
                                x, y, w, h = face.CROP
                                changed = np.any(quiet != loud, axis=2)
                                changed[y:y+h, x:x+w] = False
                                self.assertFalse(changed.any())
                finally:
                    stream.close()
                self.assertEqual(len(stream), 0)

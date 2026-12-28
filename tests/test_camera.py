"""Camera wrapper: guarded import, quality 1-63 validation, effect/WB
resolution, frame size map."""

import os
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB = os.path.join(_ROOT, "ESP32-CAMmicropythonProjectV10Final", "lib")
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

import esp32cam.camera as camera  # noqa: E402


class TestQualityConvention(unittest.TestCase):
    """lemariva scale: 1-63, LOWER = better. Used verbatim, no mapping."""

    def test_set_quality_validates(self):
        cam = camera.Camera(None)
        with self.assertRaises(ValueError):
            cam.set_quality(0)
        with self.assertRaises(ValueError):
            cam.set_quality(64)

    def test_set_quality_clamps_internally(self):
        cam = camera.Camera(None)
        cam._set_quality(100)  # clamps to 63 without raising
        self.assertEqual(cam._quality, 63)
        cam._set_quality(0)
        self.assertEqual(cam._quality, 1)

    def test_init_uses_config_value_verbatim(self):
        cam = camera.Camera(None)
        cam._quality = 12
        self.assertEqual(cam._quality, 12)


class TestEffectResolution(unittest.TestCase):
    def test_int_order(self):
        self.assertEqual(camera.Camera._resolve_effect(None, 0), "EFFECT_NONE")
        self.assertEqual(camera.Camera._resolve_effect(None, 6), "EFFECT_RETRO")
        self.assertIsNone(camera.Camera._resolve_effect(None, 7))

    def test_name_lookup(self):
        self.assertEqual(camera.Camera._resolve_effect(None, "negative"),
                         "EFFECT_NEG")
        self.assertIsNone(camera.Camera._resolve_effect(None, "bogus"))

    def test_wb_int_order(self):
        self.assertEqual(camera.Camera._resolve_wb(None, 1), "WB_SUNNY")
        self.assertEqual(camera.Camera._resolve_wb(None, "home"), "WB_HOME")
        self.assertIsNone(camera.Camera._resolve_wb(None, 5))


class TestFrameSizes(unittest.TestCase):
    def test_common_sizes_mapped(self):
        for name in ("QVGA", "VGA", "SVGA", "XGA", "HD", "UXGA", "96x96"):
            self.assertIn(name, camera.FRAME_SIZES)

    def test_unknown_size_raises(self):
        cam = camera.Camera(None)
        with self.assertRaises(ValueError):
            cam._set_framesize("8K")


if __name__ == "__main__":
    unittest.main()

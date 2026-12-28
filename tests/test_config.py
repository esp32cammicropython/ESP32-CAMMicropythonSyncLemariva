"""Config: defaults, validation fallback, deep merge (repo 2 specifics:
quality 1-63 lemariva scale, no dead sections, app modes match launcher)."""

import json
import os
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB = os.path.join(_ROOT, "ESP32-CAMmicropythonProjectV10Final", "lib")
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

import esp32cam.config as config  # noqa: E402


class TestDefaultsWhenNoFile(unittest.TestCase):
    """Config.load() auto-detects /sd/config.json and /config.json; on a
    host those paths do not exist, so load() falls back to DEFAULTS."""

    def test_defaults_when_no_file(self):
        cfg = config.Config()
        cfg.load()
        self.assertEqual(cfg.get("app.mode"), "streamer")
        self.assertEqual(cfg.get("camera.quality"), 12)  # lemariva scale
        self.assertTrue(cfg.get("sd.enabled"))
        self.assertFalse(cfg.get("mqtt.enabled"))
        self.assertFalse(cfg.get("httpd.expose_secrets"))
        self.assertEqual(cfg.get("tank_monitor.trig_pin"), 12)
        self.assertEqual(cfg.get("tank_monitor.echo_pin"), 13)


class TestDotNotation(unittest.TestCase):
    def setUp(self):
        self.cfg = config.Config()
        self.cfg._data = config._deep_copy(config.DEFAULTS)

    def test_get_nested(self):
        self.assertEqual(self.cfg.get("wifi.sta.hostname"), "esp32cam")
        self.assertIsNone(self.cfg.get("wifi.sta.does_not_exist"))
        self.assertEqual(self.cfg.get("wifi.sta.does_not_exist", "x"), "x")

    def test_set_creates_path(self):
        self.cfg.set("a.b.c", 7)
        self.assertEqual(self.cfg.get("a.b.c"), 7)

    def test_as_dict_is_a_copy(self):
        d = self.cfg.as_dict()
        d["camera"]["quality"] = 1
        self.assertEqual(self.cfg.get("camera.quality"), 12)


class TestValidation(unittest.TestCase):
    def _load_from(self, data):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w") as fh:
            json.dump(data, fh)
        cfg = config.Config()
        cfg.load(path)
        os.unlink(path)
        return cfg

    def test_good_config_merges_over_defaults(self):
        cfg = self._load_from({"app": {"mode": "timelapse"},
                               "camera": {"quality": 20}})
        self.assertEqual(cfg.get("app.mode"), "timelapse")
        self.assertEqual(cfg.get("camera.quality"), 20)
        self.assertEqual(cfg.get("camera.brightness"), 0)  # default retained

    def test_bad_quality_falls_back_to_defaults(self):
        # the old version raised ConfigError out of load() and bricked boot
        cfg = self._load_from({"camera": {"quality": 100}})
        self.assertEqual(cfg.get("camera.quality"),
                         config.DEFAULTS["camera"]["quality"])
        self.assertEqual(cfg.get("app.mode"),
                         config.DEFAULTS["app"]["mode"])

    def test_quality_accepts_full_legacy_range(self):
        cfg = self._load_from({"camera": {"quality": 63}})
        self.assertEqual(cfg.get("camera.quality"), 63)

    def test_invalid_json_falls_back(self):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w") as fh:
            fh.write("{not json")
        cfg = config.Config()
        cfg.load(path)
        os.unlink(path)
        self.assertEqual(cfg.get("app.mode"), "streamer")

    def test_direct_validate_raises_for_bad_quality(self):
        cfg = config.Config()
        cfg._data = config._deep_copy(config.DEFAULTS)
        cfg.set("camera.quality", 0)
        with self.assertRaises(config.ConfigError):
            cfg._validate()

    def test_out_of_range_tank_pin_rejected(self):
        cfg = config.Config()
        cfg._data = config._deep_copy(config.DEFAULTS)
        cfg.set("tank_monitor.use_ultrasonic", True)
        cfg.set("tank_monitor.trig_pin", 50)
        with self.assertRaises(config.ConfigError):
            cfg._validate()

    def test_sd_bus_pins_accepted_by_range_check(self):
        # 14 is the SD clock line; the range check cannot know the wiring,
        # so it stays a documentation warning (docs/HARDWARE.md) instead of
        # a hard error -- the shipped config uses 12/13.
        cfg = config.Config()
        cfg._data = config._deep_copy(config.DEFAULTS)
        cfg.set("tank_monitor.use_ultrasonic", True)
        cfg.set("tank_monitor.trig_pin", 14)
        cfg._validate()  # must not raise


class TestDefaults(unittest.TestCase):
    def test_no_dead_sections(self):
        for dead in ("power", "ota"):
            self.assertNotIn(dead, config.DEFAULTS)

    def test_no_dead_keys(self):
        for key in ("wifi.sta.reconnect_interval", "webhook.method",
                    "webhook.headers", "httpd.enabled",
                    "httpd.stream_enabled", "httpd.api_enabled",
                    "sd.cs_gpio", "mqtt.device_name", "board.psram"):
            self.assertIsNone(config.Config().get(key),
                              "%s should not have a default" % key)

    def test_used_sections_present(self):
        for section in ("app", "wifi", "camera", "led", "httpd", "mqtt",
                        "webhook", "sd", "battery", "doorbell",
                        "tank_monitor", "motion", "timelapse", "ntp"):
            self.assertIn(section, config.DEFAULTS)

    def test_app_modes_cover_launcher(self):
        launcher_modes = {"streamer", "doorbell", "motion", "timelapse",
                          "tank_monitor", "setup"}
        self.assertTrue(launcher_modes.issubset(set(config.APP_MODES)))


class TestDeepMerge(unittest.TestCase):
    def test_nested_merge(self):
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        over = {"a": {"y": 9}}
        merged = config._deep_merge(base, over)
        self.assertEqual(merged, {"a": {"x": 1, "y": 9}, "b": 3})

    def test_override_replaces_scalars(self):
        self.assertEqual(config._deep_merge({"a": 1}, {"a": {"x": 2}}),
                         {"a": {"x": 2}})


if __name__ == "__main__":
    unittest.main()

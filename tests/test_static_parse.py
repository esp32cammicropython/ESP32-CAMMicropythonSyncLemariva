"""Static checks: everything parses, no duplicate files, docs present,
shipped config has no secrets."""

import ast
import json
import os
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB = os.path.join(_ROOT, "ESP32-CAMmicropythonProjectV10Final", "lib")
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)


def repo_py_files():
    out = []
    for base, dirs, files in os.walk(_ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for f in files:
            if f.endswith(".py"):
                out.append(os.path.join(base, f))
    return sorted(out)


class TestSyntax(unittest.TestCase):
    def test_every_py_file_parses(self):
        errors = []
        for path in repo_py_files():
            with open(path, "rb") as fh:
                try:
                    ast.parse(fh.read().decode("utf-8"))
                except SyntaxError as e:
                    errors.append("%s: %s" % (os.path.relpath(path, _ROOT), e))
        self.assertEqual(errors, [])

    def test_compiles(self):
        import py_compile
        for path in repo_py_files():
            py_compile.compile(path, doraise=True)


class TestNoDuplicates(unittest.TestCase):
    def test_no_identical_files(self):
        seen = {}
        dupes = []
        for path in repo_py_files():
            rel = os.path.relpath(path, _ROOT)
            with open(path, "rb") as fh:
                content = fh.read()
            if content in seen:
                dupes.append("%s == %s" % (rel, seen[content]))
            else:
                seen[content] = rel
        self.assertEqual(dupes, [])


class TestDocsAndConfig(unittest.TestCase):
    def test_documentation_files_exist(self):
        for name in ("README.md", "CONTRIBUTING.md", "LICENSE",
                     "FIXES.md", "config.example.json",
                     "docs/API.md", "docs/ARCHITECTURE.md",
                     "docs/CONFIGURATION.md", "docs/HARDWARE.md",
                     "docs/INSTALL.md", "docs/KNOWN_ISSUES.md",
                     "docs/SECURITY.md", "docs/TROUBLESHOOTING.md"):
            self.assertTrue(os.path.exists(os.path.join(_ROOT, name)),
                            "%s missing" % name)

    def test_license_is_gpl3(self):
        with open(os.path.join(_ROOT, "LICENSE"), encoding="utf-8") as fh:
            head = fh.read(200)
        self.assertIn("GNU GENERAL PUBLIC LICENSE", head)
        self.assertIn("Version 3", head)

    def test_shipped_config_has_no_secrets(self):
        with open(os.path.join(
                _ROOT, "ESP32-CAMmicropythonProjectV10Final", "config.json"),
                encoding="utf-8") as fh:
            cfg = json.load(fh)
        self.assertEqual(cfg["wifi"]["sta"]["ssid"], "")
        self.assertEqual(cfg["wifi"]["sta"]["password"], "")
        self.assertEqual(cfg["webhook"]["url"], "")
        self.assertEqual(cfg["mqtt"]["broker"], "")
        self.assertFalse(cfg["httpd"]["expose_secrets"])
        # the tank sensor must not sit on the SD lines
        self.assertNotIn(cfg["tank_monitor"]["trig_pin"], (14, 15))
        self.assertNotIn(cfg["tank_monitor"]["echo_pin"], (14, 15))

    def test_example_config_parses(self):
        with open(os.path.join(_ROOT, "config.example.json"),
                  encoding="utf-8") as fh:
            json.load(fh)

    def test_ci_workflow_exists(self):
        path = os.path.join(_ROOT, ".github", "workflows", "static-tests.yml")
        self.assertTrue(os.path.exists(path))


class TestHostImports(unittest.TestCase):
    """Modules that must import WITHOUT the device firmware present."""

    def test_safe_modules_import(self):
        import esp32cam                       # noqa: F401
        import esp32cam.camera                # noqa: F401
        import esp32cam.config                # noqa: F401
        import esp32cam.log                   # noqa: F401
        import esp32cam.mqtt                  # noqa: F401
        import esp32cam.ntp                   # noqa: F401
        import esp32cam.utils                 # noqa: F401
        import esp32cam.sd                    # noqa: F401
        import esp32cam.httpd                 # noqa: F401
        import esp32cam.ha_discovery          # noqa: F401

    def test_camera_module_imports_without_firmware(self):
        # the wrapper must import cleanly when the lemariva camera module
        # is missing (host, CI, wrong firmware)
        import esp32cam.camera as camera
        self.assertFalse(camera.CAMERA_MODULE_AVAILABLE)


if __name__ == "__main__":
    unittest.main()

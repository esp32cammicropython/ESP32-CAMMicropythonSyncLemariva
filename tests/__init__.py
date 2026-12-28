"""
Host test suite for the ESP32-CAM Suite (lemariva-firmware edition).

Runs on CPython (no MicroPython required); executed by CI
(.github/workflows/static-tests.yml) via:
    python -m unittest discover -s tests -v

Device-only modules (network / machine imports at module scope) are
AST-parsed but never imported; camera/config/mqtt/utils/httpd/sd import
cleanly thanks to guarded imports.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB = os.path.join(_ROOT, "ESP32-CAMmicropythonProjectV10Final", "lib")
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

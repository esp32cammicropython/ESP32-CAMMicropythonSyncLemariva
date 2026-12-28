# Contributing

Thank you for considering a contribution! This project was built against the **lemariva/micropython-camera-driver** firmware by hitting real hardware failures and documenting them. Contributions that continue this tradition of robustness are highly valued.

## Highest-Value Contributions

Done in the latest audit (see [FIXES.md](FIXES.md) for details): the OTA
uploader (content-length body read, binary-safe, sanitized), the NTP
timezone offset (applied to the RTC with verification) and the
non-destructive settings save (deep-merge + stable client id) are
implemented, and a host test suite covers them.

Still highest-value:
1. **Firmware Compatibility:** Testing on newer MicroPython camera builds and reporting which legacy workarounds (e.g., deep-sleep wake, camera re-init) can be safely removed.
2. **Optional web authentication** and TLS certificate verification (needs a CA strategy that fits in RAM).
3. **New board variants** (M5Stack, ESP32-S3) in `board.py`.

## Development Setup

Most of the framework runs its logic-level tests on a normal CPython host
- no hardware needed:

```bash
python -m compileall -q ESP32-CAMmicropythonProjectV10Final/apps \
    ESP32-CAMmicropythonProjectV10Final/lib ESP32-CAMmicropythonProjectV10Final/main.py \
    ESP32-CAMmicropythonProjectV10Final/boot.py
python -m unittest discover -s tests -v
```

CI (`.github/workflows/static-tests.yml`) runs exactly this on Python
3.10 and 3.12. Device-bound modules (`network`, `machine` at import time)
are only AST-parsed, never imported.

## Development Setup

Most of the framework runs its logic-level tests on a normal CPython host
- no hardware needed:

```bash
python -m compileall -q ESP32-CAMmicropythonProjectV10Final/apps \
    ESP32-CAMmicropythonProjectV10Final/lib ESP32-CAMmicropythonProjectV10Final/main.py \
    ESP32-CAMmicropythonProjectV10Final/boot.py
python -m unittest discover -s tests -v
```

CI (`.github/workflows/static-tests.yml`) runs exactly this on Python
3.10 and 3.12. Device-bound modules (`network`, `machine` at import time)
are only AST-parsed, never imported.

## Ground Rules
These rules exist because violating them causes immediate crashes on the lemariva firmware:
- **GPL-3.0-or-later header** on every new file.
- **WiFi before Camera.** Always initialize WiFi before the camera to avoid DMA conflicts.
- **Never `camera.deinit()` then `camera.init()`.** Switch resolution with `framesize()`.
- **Positional args only** on `camera.init()` and built-in methods like `decode()`.
- **Memory Discipline:** `gc.collect()` before captures, `del` large buffers promptly, and stream files in chunks.
- **SD Save First:** Always write to the SD card before attempting network delivery.
- **Graceful Degradation:** Catch narrow exceptions, log them, and degrade functionality rather than crashing.

## Pull Request Checklist
- [ ] Tested on real hardware (state board + firmware version in PR description).
- [ ] Serial log included showing the feature working.
- [ ] No new keyword-arg calls on built-ins.
- [ ] No camera re-init cycles.
- [ ] Memory discipline followed (`gc.collect()`, `del`).
- [ ] `finally:` cleanup present for camera, SD, WiFi, and LED.
- [ ] Documentation updated (`CONFIGURATION.md` for new keys, `API.md` for new endpoints).
- [ ] New limitations added to `KNOWN_ISSUES.md`.
- [ ] `Content-Length` computed from encoded bytes, never `len(str)` (the pages contain emoji).
- [ ] Host test suite (`python -m unittest discover -s tests`) passes; new logic got a test.

## License
By contributing, you agree that your contributions will be licensed under the GPL-3.0-or-later.

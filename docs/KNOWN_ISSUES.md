# Known Issues & Limitations

This project was built against the **lemariva/micropython-camera-driver** firmware (specifically `v1.18-74-gfeeeb5ea3`). Many of the issues below are firmware-level quirks, not bugs in this codebase. The workarounds are documented here so you understand the trade-offs.

---

## Firmware Quirks (Workarounds Implemented)

These are properties of the lemariva firmware. The code already works around every one of them. **Do not remove these workarounds.**

| Quirk | Symptom if ignored | Workaround in code |
|---|---|---|
| `esp32.RTC` is absent | `AttributeError` in `boot.py` | `boot.py` is intentionally minimal. |
| `umqtt` is not bundled | `no module named 'umqtt'` | Custom raw-socket MQTT v5 client. |
| `camera.init()` rejects kwargs | `extra keyword arguments given` | Use positional `camera.init(0)` + setters. |
| `deinit()` → `init()` locks SCCB | `Detected camera not supported` | Never re-init; switch resolution via `framesize()`. |
| Deep-sleep wake corrupts drivers | SD/WiFi failures after wake | Doorbell uses RST; Timelapse uses light sleep. |
| `bytes.decode()` rejects kwargs | `function doesn't take keyword arguments` | Use try/except with positional encoding. |
| `os.statvfs('/sd')` reports 1 MB | Misleading SD size in UI | Log warning once, display "Unknown" in UI. |

---

## Fixed in This Release

The following were real bugs in the previous release and are fixed now
(details and file references in [FIXES.md](../FIXES.md)):

1. **OTA upload truncation** - the server now reads the full request body
   per `Content-Length` (64 KB cap) and writes uploads in binary mode.
   Python code still belongs in Thonny/`mpremote` (flash wear, RAM), but
   `config.json`-sized uploads are safe and binary-exact.
2. **NTP timezone offset** - applied to the RTC with read-back
   verification; filenames and logs are local time now.
3. **Settings page overwrites** - `POST /api/settings` deep-merges over
   the stored config; webhook/MQTT enabled flags and the doorbell/tank
   sections survive a save, and the MQTT client id is stable.
4. **Truncated web pages** - `Content-Length` counts UTF-8 bytes (the
   pages contain emoji; `len(str)` cut off their tails).

---

## Real Bugs & Limitations

### 1. Motion Watchdog Compares JPEG Bytes
**Severity: Medium (design trade-off).**  
The lemariva camera module has no raw capture mode, so the watchdog sums
absolute differences of compressed 96x96 JPEG bytes. Frame sizes jitter,
which previously made the guard `if length != len(frame2): return 0`
disable detection most of the time (fixed - frames are compared over
their common length now). The score remains a proxy metric that global
exposure shifts can trigger.

### 2. OTA Upload Still Not for Python Modules
**Severity: Low (convenience).**  
Uploads are binary-exact up to 64 KB now, but writing `main.py` over the
web on a device that may reboot mid-write is still a bad idea. Keep using
Thonny/`mpremote` for code.

### 2. SD Card `statvfs` Reports 1 MB
**Severity: Cosmetic.**  
On the lemariva firmware, `os.statvfs('/sd')` often fails to parse the partition table correctly, returning a hardcoded minimum of 256 blocks × 4096 bytes = 1 MB.  
**Impact:** The web UI will display "Unknown" for SD size to prevent misleading percentages. The card still reads/writes perfectly. A warning is logged to the console exactly once per boot.

### 3. No Free ADC1 Pin on the Stock Board
**Severity: Info.**  
GPIO 32 is PWDN and GPIO 34/35/36/39 are the camera data bus, so the stock
AI-Thinker offers **no usable ADC1 input** while ADC2 pins cannot be read
while WiFi is active. Battery monitoring is a custom-board feature - see
[HARDWARE.md](HARDWARE.md) before enabling it.

---

## Deliberate Design Trade-offs

- **Single-Threaded HTTP Server:** Streaming blocks all other requests. The web UI closes the stream connection before issuing commands. A threaded server was rejected due to stability risks with camera DMA and SD SPI on the lemariva firmware.
- **Motion Detection compares JPEG bytes:** Decoding to pixels requires more RAM than available. The watchdog sums absolute differences of compressed 96x96 bytes over their common length (frame sizes jitter for JPEG). It is a proxy metric and can be triggered by global exposure shifts.
- **Battery Percentage is Linear:** LiPo discharge is non-linear. The reported percentage is a straight-line interpolation. Treat it as indicative, not a precise fuel gauge.
- **Doorbell uses RST button:** GPIO 14 is the SD clock. Deep-sleep wake on the lemariva firmware corrupts WiFi/SD drivers. RST produces a clean boot every time.

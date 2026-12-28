# Fixes in this release

Complete list of defects found in the previous release and what changed.
Every entry names the file(s) involved. Companion reading:
[KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) (what still holds) and
[docs/SECURITY.md](docs/SECURITY.md) (the current security posture).

## Critical

| # | Defect | Fix |
|---|--------|-----|
| 1 | **Truncated HTTP responses**: `Content-Length` was computed with `len(str)` while the pages contain emoji (⚙️ 🔋 💾), cutting off the tail of every HTML page served. | All three senders encode the body to UTF-8 first and count bytes. `lib/esp32cam/httpd.py` |
| 2 | **OTA upload truncated anything over ~4 KB**: the server read a single 4096-byte buffer for the whole request. | The request head and body are now read per `Content-Length` (64 KB cap). `lib/esp32cam/httpd.py` |
| 3 | **Upload handler crashed on missing filename** (`end_idx` unbound → UnboundLocalError) and **corrupted binary files** (text-mode write of a decoded string). | Bytes-safe multipart handling (the request is decoded latin-1, a 1:1 byte map, and written back binary), explicit "No filename" error, path traversal rejected outright, 64 KB limit. `lib/esp32cam/httpd.py` |
| 4 | **Battery reporting could never work** (motion app): constructed as `BatteryMonitor(adc_pin=..., divider_ratio=...)` (raises TypeError; the class takes `cfg`) and read via `get_voltage()`/`get_percentage()` (methods do not exist). | Correct construction and `read_voltage()`/`read_percentage()`. `apps/motion_app.py` |
| 5 | **Motion detection was silently disabled most of the time**: the watchdog returned a score of 0 whenever the two JPEG frame sizes differed — which for JPEG is constantly. | Frames are compared over their common length. `apps/motion_app.py` |
| 6 | **MQTT never sent credentials**; keepalive advertised 60 s but no PINGREQ was ever sent (brokers drop the client after ~90 s and `connected` lied); a failed publish reconnected and returned True — the frame was silently lost; the CONNACK read left property bytes in the buffer. | CONNECT carries username/password; PINGREQ/PINGRESP implemented (ping when idle > 3/4 keepalive); publish retries once after reconnect and reports False if undelivered; packets are read exactly per remaining-length. `lib/esp32cam/mqtt.py` |
| 7 | **WiFi password readable by anyone**: `GET /api/config` returned the full config, and the Settings page prefilled the password into the form. | Passwords stripped unless `httpd.expose_secrets: true`; the form never prefills; an empty password field keeps the stored one. `httpd.py` |

## Major

| # | Defect | Fix |
|---|--------|-----|
| 8 | **Settings page destroyed the config**: `POST /api/settings` replaced `/config.json` wholesale, force-enabling webhook and MQTT, resetting the doorbell/tank sections, hard-coding `led`/`httpd`/`board` and randomizing `mqtt.client_id` on every save. | The form sends only the fields it edits; the server deep-merges over the stored config. `httpd.py` |
| 9 | **Deleting gallery images was a GET link** (crawler/prefetch hazard). | POST-only via fetch buttons; GET returns 405. `httpd.py` |
| 10 | **Tank ultrasonic defaults collided with the SD card**: `TRIG_PIN=14, ECHO_PIN=15` are the SD card's clock and command lines, hard-coded while `sd.py` drives them. | Pins configurable (`tank_monitor.trig_pin/echo_pin`), defaults moved to 12/13, documented. `apps/tank_app.py`, `config.py` |
| 11 | **NTP timezone offset was a no-op** ("apply it in your head" — also documented as a known issue). | Offset (fractional hours) applied to the RTC with read-back verification across known RTC tuple layouts. `lib/esp32cam/ntp.py` |
| 12 | **Hostname never applied**: `set_hostname=False` default, no caller passed it. | Applied by default via `dhcp_hostname` (guarded). `lib/esp32cam/wifi.py` |
| 13 | **Webhooks silently broken for https URLs**: the URL check accepted `https://` but connected plain TCP to port 80; large payloads could partial-send via a single `socket.send()`. | Real URL parsing (ports, scheme), TLS wrap (unverified — see docs/SECURITY.md), full-send loop, proper 2xx status interpretation. `lib/esp32cam/utils.py` |
| 14 | **Camera tuning keys were dead**: `brightness`/`contrast`/`saturation`/`special_effect`/`wb_mode` had no code path, and the wrapper's setters expected strings while config stores ints. | `Camera.apply_image_settings(cfg)` applies them after init (int enum-order or name both accepted). Keys the lemariva module cannot implement were removed from DEFAULTS instead of being advertised. `lib/esp32cam/camera.py`, `config.py` |
| 15 | **LED config keys were never read**: `led.enabled`, `led.gpio`, `led.flash_on_capture` existed in config but the LED was built only from the board table. | `LED(board, cfg=cfg)` honours all three; all apps pass the config. `lib/esp32cam/led.py`, all apps |
| 16 | **motion/timelapse bypassed the Camera wrapper** (raw `import camera`), and the timelapse size map sat outside its try block — a firmware without one `FRAME_*` constant crashed at startup. | Both apps use the wrapper; frame sizes resolve dynamically (missing constants log a warning); init failure strobes the flash LED instead of exiting silently. `apps/motion_app.py`, `apps/timelapse_app.py` |
| 17 | **Board SD pin data was wrong**: `board.py` claimed `cs: 5, mosi: 13` (GPIO 5 is camera D0!) while `sd.py` hard-coded the correct 13/14/15/2. | One source of truth: the corrected board table; `sd.py` resolves pins board-table-first with config overrides. `lib/esp32cam/board.py`, `lib/esp32cam/sd.py` |
| 18 | **Config validation bricked the boot**: `_validate()` raised out of `load()` on any bad value. | Validation failures log and fall back to defaults. `lib/esp32cam/config.py` |
| 19 | **DEFAULTS was inconsistent with reality**: no `app`/`motion`/`timelapse`/`battery`/`ntp` sections at all, dead `power`/`ota` sections, dead keys (`httpd.enabled/stream_enabled/api_enabled`, `wifi.sta.reconnect_interval`, `webhook.method/headers`, `mqtt.device_name`, `board.psram`, `sd.cs_gpio`), and `sd.enabled` disagreed with the server's own default. | DEFAULTS rebuilt around what the code reads. `lib/esp32cam/config.py` |
| 20 | **Shipped config contained LAN IPs** (`192.168.0.35`, `192.168.0.10`) and placeholder credential text. | Empty strings for credentials/endpoints; documented placeholders in `config.example.json`. |
| 21 | **Harmful battery advice**: docs recommended GPIO 35 for the divider — that is camera data line Y9/D7; "safe ADC1 inputs: 32,33,34,35,36,39" lists PWDN and three camera lines. | Hardware guide rewritten honestly: the stock AI-Thinker has no usable ADC1 pin; battery monitoring is a custom-board feature. `docs/HARDWARE.md`, `config.py`, `battery.py` |
| 22 | **Gallery/large-file sends could partial-send** via single `socket.send()` calls (JPEG frames, gallery chunks). | `_send_all` loop for MJPEG frames, snapshots and gallery streaming. `httpd.py` |

## Housekeeping

| # | Defect | Fix |
|---|--------|-----|
| 23 | Setup wizard mangled multi-byte UTF-8 (a WiFi password containing a non-ASCII character was saved as mojibake and never connected); the mode picker was missing `timelapse`; the "https not supported" note was wrong. | Proper byte-wise UTF-8 percent-decoding; timelapse added; note corrected. `apps/setup_app.py` |
| 24 | `boot_count_read/write` in `sd.py` were called by nothing (dead feature writing `/sd/.bootcount`). | Removed. |
| 25 | No tests, no CI. | Host unit test suite (`tests/`, 71 tests, runs on CPython) + GitHub Actions workflow (compileall + unittest on 3.10/3.12). |
| 26 | `httpd.py`/`sd.py` imported `machine` at module scope, blocking host-side imports. | Moved into the functions that need it; the whole lib (except `network`/`machine`-bound files) imports cleanly on CPython. |
| 27 | Version 0.1.0 despite a "V10 Final" project folder. | `1.1.0` in `lib/esp32cam/__init__.py`. |
| 28 | Docs pointed users at the now-fixed bugs (OTA truncation, settings overwrite, NTP offset) as current limitations. | Updated: KNOWN_ISSUES, CONFIGURATION, HARDWARE, API, INSTALL, TROUBLESHOOTING, README, CONTRIBUTING; docs/SECURITY.md and this file added. |

## Deliberately unchanged

- **lemariva v1.18 firmware target.** The README documents it as the tested
  baseline; migrating to the newer cnadler86 API is a separate project
  (its sibling repo already did that).
- **QoS 0 MQTT** (RAM cost of queuing on this firmware).
- **Sync single-threaded HTTP server** (threading risk with camera DMA + SD SPI
  is documented in ARCHITECTURE.md).
- **No web authentication** — adding auth properly (sessions, hashing) is a
  feature decision, not a bugfix; docs/SECURITY.md states the posture instead
  of pretending it is safe.
- **JPEG-compare motion watchdog** — the lemariva module has no raw capture
  mode; the comparison now at least covers the common length (see #5).

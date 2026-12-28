# Configuration Reference

All settings are managed in `/config.json`. The framework uses dot-notation access (e.g., `cfg.get("wifi.sta.ssid")`). Missing keys gracefully fall back to defaults.

> ℹ️ **Note:** The web-based Settings page (`POST /api/settings`) **deep-merges** the posted fields over the stored file - every key the form does not send is preserved, an empty WiFi password field keeps the stored password, and the MQTT client id stays stable. For surgical updates you can also use `POST /api/config` (dot-notation keys) or edit the file directly.

## Core Settings

| Key | Type | Default | Description |
|---|---|---|---|
| `app.mode` | string | `"streamer"` | `streamer`, `doorbell`, `motion`, `timelapse`, `tank_monitor`, or `setup`. |
| `board.variant` | string | `"ai_thinker"` | Hardware pin map variant. |

## Web Server (`httpd`)

| Key | Type | Default | Description |
|---|---|---|---|
| `httpd.port` | int | `80` | HTTP port. |
| `httpd.expose_secrets` | bool | `false` | `true` -> `GET /api/config` also returns passwords. Keep false. |

## Network (`wifi`)

| Key | Type | Default | Description |
|---|---|---|---|
| `wifi.mode` | string | `"sta"` | `sta` or `ap`. STA failure auto-falls back to AP. |
| `wifi.sta.ssid` | string | `""` | Required for Station mode. |
| `wifi.sta.password` | string | `""` | Required for Station mode. |
| `wifi.sta.hostname` | string | `"esp32cam"` | DHCP hostname. |
| `wifi.ap.ssid` | string | `"ESP32CAM-Stream"` | Fallback / Setup AP name. |

## Camera (`camera`)

| Key | Type | Default | Description |
|---|---|---|---|
| `camera.frame_size` | string | `"SVGA"` | `96x96` ... `UXGA` (whatever the firmware build exposes). |
| `camera.quality` | int | `12` | JPEG quality (1-63). **Lower number = better quality, larger file.** |
| `camera.brightness` / `contrast` / `saturation` | int | `0` | Sensor tuning, -2..2. |
| `camera.special_effect` / `wb_mode` | int | `0` | Enum order (0 = none). Applied after camera init. |
| `camera.hmirror` / `vflip` | bool | `false` | Image orientation. |

## Storage (`sd`)

| Key | Type | Default | Description |
|---|---|---|---|
| `sd.enabled` | bool | `true` | Master switch for SD card backup. |
| `sd.mount_point` | string | `"/sd"` | Filesystem mount path. |
| `sd.gallery_dir` | string | `"/sd/captures"` | Directory for saved images. |
| `sd.sck` / `mosi` / `miso` / `cs` | int/null | `null` | Pin overrides. `null` = the board variant table (AI-Thinker: SCK 14, MOSI 15, MISO 2, CS 13). **GPIO 14/15 are the SD clock/cmd lines - never wire other hardware there.** |

## Notifications (`webhook` & `mqtt`)

| Key | Type | Default | Description |
|---|---|---|---|
| `webhook.enabled` | bool | `false` | Enable HTTP POST notifications. |
| `webhook.url` | string | `""` | Target URL. Prefer `http://` locally; `https://` works but the certificate is not verified ([SECURITY.md](SECURITY.md)). |
| `webhook.timeout` | int | `10` | Seconds before giving up on the POST. |
| `mqtt.enabled` | bool | `false` | Enable MQTT v5 publishing. |
| `mqtt.broker` | string | `""` | Broker IP or hostname. |
| `mqtt.port` | int | `1883` | Broker port (8883 when `tls` is true). |
| `mqtt.user` / `mqtt.password` | string | `""` | Credentials - actually sent in the CONNECT packet now. |
| `mqtt.topic_prefix`| string | `"esp32cam"` | Base topic for all publications. |
| `mqtt.keepalive` | int | `60` | PINGREQ is sent when idle > 3/4 of this, so brokers keep the connection alive between events. |
| `mqtt.tls` | bool | `false` | Encrypted, certificate NOT verified ([SECURITY.md](SECURITY.md)). |

## Time (`ntp`)

| Key | Type | Default | Description |
|---|---|---|---|
| `ntp.enabled` | bool | `true` | Sync system clock with `pool.ntp.org` after WiFi connects. |
| `ntp.timezone_offset`| float | `0` | Hours from UTC, fractions allowed (5.5 = India). Applied to the RTC after sync - filenames and logs are local time. |

## App-Specific Settings

### Motion Detection (`motion`)
- `motion.threshold` (int, default `1500`): Sensitivity. Lower = more sensitive.
- `motion.cooldown_seconds` (int, default `10`): Minimum seconds between alerts.
- `motion.check_interval_ms` (int, default `500`): Watchdog polling interval.

### Timelapse (`timelapse`)
- `timelapse.interval_seconds` (int, default `300`): Seconds between captures.

### Doorbell (`doorbell`)
- `doorbell.wake_gpio` (int/null, default `null`): `null` uses the RST button (recommended). Setting a pin enables deep-sleep wake, which is unstable on the lemariva firmware.

### Tank Monitor (`tank_monitor`)
- `tank_monitor.use_ultrasonic` (bool, default `false`): Enable HC-SR04 distance reading.
- `tank_monitor.trig_pin` / `echo_pin` (int, default `12` / `13`): Sensor pins. **Must not be 14/15** (SD clock/cmd lines).
- `tank_monitor.sleep_seconds` (int, default `21600`): Cycle period.
- `tank_monitor.sleep_mode` (string, default `"light"`): `"light"` (stable) or `"deep"` (firmware caveats apply).

### Battery Monitor (`battery`)
- `battery.enabled` (bool, default `false`): Requires a voltage divider AND a board with a usable ADC1 pin - the stock AI-Thinker has none ([HARDWARE.md](HARDWARE.md)).
- `battery.adc_pin` (int, default `34`): ADC pin on custom wiring.
- `battery.divider_ratio` (float, default `2.0`): e.g., 2.0 for two equal resistors.

## Complete Example

The shipped `config.example.json` is the complete annotated example (it
also documents every key inline). Keys missing from your `config.json`
fall back to the defaults in `lib/esp32cam/config.py` (DEFAULTS).

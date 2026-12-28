"""
ESP32-CAM Software Motion Detection Application (lemariva firmware).

Watchdog: compares consecutive 96x96 JPEG frames; when the score exceeds
the threshold, the camera switches to high resolution, captures the alert
image, and dispatches it to the SD card, a webhook and MQTT (with Home
Assistant discovery).

Fixed over the previous version:
- the battery monitor is constructed correctly (BatteryMonitor(cfg)) and
  read with the methods that actually exist (read_voltage /
  read_percentage); before, the constructor call raised TypeError and
  battery reporting crashed,
- the watchdog returned a score of 0 whenever the two JPEG frame sizes
  differed -- which for JPEG is constantly, silently disabling motion
  detection. Frames are now compared over their common length,
- the camera is driven through the Camera wrapper (the old code imported
  the raw module; a firmware lacking one FRAME_* constant crashed the app
  at startup with AttributeError outside any try block),
- camera-init failure strobes the flash LED (visible signal) instead of
  exiting silently.

JPEG-vs-JPEG comparison stays necessary on this firmware (the lemariva
module has no raw capture mode); docs/KNOWN_ISSUES.md documents the noise
trade-off.
"""

import time
import gc
from esp32cam import get_logger
from esp32cam.board import Board
from esp32cam.camera import Camera, FRAME_SIZES
from esp32cam.led import LED
from esp32cam.wifi import WiFiManager
from esp32cam.utils import image_to_base64, send_webhook_json
from esp32cam.sd import SDManager
from esp32cam.mqtt import MQTTManager
from esp32cam.battery import BatteryMonitor

try:
    from esp32cam.ha_discovery import HADiscovery
    HA_AVAILABLE = True
except ImportError:
    HA_AVAILABLE = False

log = get_logger("motion")

# Default settings
DEFAULT_THRESHOLD = 1500
DEFAULT_COOLDOWN = 10
DEFAULT_CHECK_MS = 500
WATCHDOG_SIZE = "96x96"
WATCHDOG_QUALITY = 10


def calculate_motion_score(frame1, frame2):
    """
    Compare two frames and return a difference score.

    JPEG frames of the same scene differ slightly in size from capture to
    capture, so comparing over the COMMON length is required -- the old
    `if length != len(frame2): return 0` guard disabled motion detection
    most of the time.
    """
    length = min(len(frame1), len(frame2))
    if length == 0:
        return 0
    score = 0
    for i in range(0, length, 4):
        d = frame1[i] - frame2[i]
        if d < 0:
            d = -d
        score += d
    return score


def run(cfg):
    log.info("=== Motion Detection App Starting ===")

    board = Board(cfg.get("board.variant", "ai_thinker"))
    led = LED(board, cfg=cfg)

    # --- 1. Connect to WiFi ---
    log.info("Connecting to WiFi...")
    wifi = WiFiManager()
    connected = False
    ssid = cfg.get("wifi.sta.ssid")
    password = cfg.get("wifi.sta.password")
    if ssid and password:
        gc.collect()
        connected = wifi.start_sta(ssid, password, hostname="motion-cam",
                                   timeout=15,
                                   reconnect=cfg.get("wifi.sta.reconnect", True),
                                   sync_ntp=cfg.get("ntp.enabled", True),
                                   ntp_offset=cfg.get("ntp.timezone_offset", 0))
    else:
        log.warning("No WiFi credentials configured; alerts will only be "
                    "saved to the SD card")

    # --- 2. Setup MQTT & HA Discovery (Optional) ---
    mqtt = None
    if connected and cfg.get("mqtt.enabled", False):
        try:
            mqtt = MQTTManager(cfg)
            if mqtt.connect():
                if HA_AVAILABLE:
                    ha = HADiscovery(mqtt, cfg)
                    ha.publish_camera_discovery()
                    ha.publish_binary_sensor_discovery("Motion", "motion_state")
                    if cfg.get("battery.enabled", False):
                        ha.publish_battery_discovery()
                else:
                    log.info("HA Discovery skipped (module not installed)")
        except Exception as e:
            log.error("MQTT setup failed: %s", e)

    # --- 3. Initialize Battery Monitor (Optional) ---
    battery = None
    if cfg.get("battery.enabled", False):
        try:
            battery = BatteryMonitor(cfg)
        except Exception as e:
            log.error("Battery monitor init failed: %s", e)

    # --- 4. Initialize Camera ONCE ---
    threshold = cfg.get("motion.threshold", DEFAULT_THRESHOLD)
    cooldown = cfg.get("motion.cooldown_seconds", DEFAULT_COOLDOWN)
    check_ms = cfg.get("motion.check_interval_ms", DEFAULT_CHECK_MS)

    log.info("Motion threshold: %d | Cooldown: %ds", threshold, cooldown)

    cam = Camera(board)
    try:
        gc.collect()
        cam.init(frame_size=WATCHDOG_SIZE, quality=WATCHDOG_QUALITY)
        cam.apply_image_settings(cfg)
    except Exception as e:
        log.error("Camera init failed: %s", e)
        if led.is_available():
            while True:
                led.flash(100)
                time.sleep_ms(100)
        return

    hi_res = cfg.get("camera.frame_size", "SVGA")
    if hi_res not in FRAME_SIZES:
        log.warning("Unknown camera.frame_size %r; using SVGA", hi_res)
        hi_res = "SVGA"
    high_quality = cfg.get("camera.quality", 12)

    log.info("Camera ready. Watching for motion at %s...", WATCHDOG_SIZE)
    last_alert_time = 0

    gc.collect()
    prev_frame = cam.capture()

    while True:
        try:
            time.sleep_ms(check_ms)
            gc.collect()

            curr_frame = cam.capture()
            if curr_frame is None or prev_frame is None:
                prev_frame = curr_frame
                continue

            score = calculate_motion_score(prev_frame, curr_frame)

            now = time.time()
            if score > threshold and (now - last_alert_time) > cooldown:
                log.info("MOTION DETECTED! (Score: %d)", score)

                if led.is_available():
                    led.flash(200)

                # --- ALERT SEQUENCE ---
                log.info("Switching to high-res (%s)...", hi_res)
                cam.set_frame_size(hi_res)
                cam.set_quality(high_quality)
                time.sleep_ms(800)
                gc.collect()

                log.info("Capturing high-res alert image...")
                jpeg = cam.capture()

                if jpeg:
                    log.info("Alert image captured (%d bytes)", len(jpeg))

                    batt_voltage = None
                    batt_percent = None
                    if battery:
                        batt_voltage = battery.read_voltage()
                        batt_percent = battery.read_percentage()
                        if batt_voltage is not None:
                            log.info("Battery: %.2fV (%d%%)",
                                     batt_voltage, batt_percent)

                    # Save to SD
                    if cfg.get("sd.enabled", True):
                        try:
                            sd = SDManager(
                                mount_point=cfg.get("sd.mount_point", "/sd"),
                                gallery_dir=cfg.get("sd.gallery_dir", "/sd/captures"),
                            )
                            if sd.mount():
                                sd.save_image(jpeg, prefix="motion")
                        except Exception as e:
                            log.error("SD save failed: %s", e)

                    # Send Webhook
                    if connected and cfg.get("webhook.enabled"):
                        url = cfg.get("webhook.url")
                        if url:
                            b64 = image_to_base64(jpeg)
                            if b64:
                                payload = {
                                    "device": "esp32cam-motion",
                                    "event": "motion_detected",
                                    "timestamp": time.time(),
                                    "image_base64": b64,
                                    "battery_voltage": batt_voltage,
                                    "battery_percent": batt_percent
                                }
                                send_webhook_json(url, payload,
                                                  timeout=cfg.get(
                                                      "webhook.timeout", 10))
                            del b64
                            gc.collect()

                    # Send MQTT
                    if mqtt and mqtt.connected:
                        try:
                            mqtt.publish_image("image", jpeg)
                            mqtt.publish("%s/motion_state" % mqtt.prefix, b"ON")
                            if batt_percent is not None:
                                mqtt.publish("%s/battery" % mqtt.prefix,
                                             str(batt_percent).encode('utf-8'))
                            time.sleep(2)
                            mqtt.publish("%s/motion_state" % mqtt.prefix, b"OFF")
                        except Exception as e:
                            log.error("MQTT alert failed: %s", e)
                else:
                    log.error("High-res capture returned empty!")

                # --- back to the low-res watchdog ---
                log.info("Returning to low-res motion watchdog...")
                cam.set_frame_size(WATCHDOG_SIZE)
                cam.set_quality(WATCHDOG_QUALITY)
                time.sleep_ms(300)
                gc.collect()

                prev_frame = cam.capture()
                last_alert_time = time.time()

            else:
                prev_frame = curr_frame

        except Exception as e:
            log.error("Motion loop error: %s", e)
            time.sleep(1)
            gc.collect()

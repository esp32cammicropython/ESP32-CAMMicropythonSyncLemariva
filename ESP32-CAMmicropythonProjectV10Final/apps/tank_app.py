"""
ESP32-CAM Water Tank Monitor Application.

Default sleep_mode="light": stays awake in a low-duty loop.
sleep_mode="deep": timer deep-sleep between cycles.

Copyright (C) 2026 ESP32-CAM Suite Contributors
License: GPL-3.0-or-later
"""

import machine
import time
import gc
from esp32cam import get_logger
from esp32cam.board import Board
from esp32cam.camera import Camera
from esp32cam.led import LED
from esp32cam.wifi import WiFiManager
from esp32cam.utils import image_to_base64, send_webhook_json
from esp32cam.sd import SDManager
from esp32cam.mqtt import MQTTManager

log = get_logger("tank_monitor")

DEFAULT_SLEEP_SECONDS = 6 * 3600


def read_ultrasonic(trig_pin, echo_pin):
    """GPIO 14/15 (the old defaults) are the SD card's clock and command
    lines -- reading a sensor there corrupted SD transfers. The pins are
    configurable now and default to 12/13 (see config.json)."""
    try:
        trig = machine.Pin(trig_pin, machine.Pin.OUT)
        echo = machine.Pin(echo_pin, machine.Pin.IN)
        trig.value(0); time.sleep_us(2); trig.value(1); time.sleep_us(10); trig.value(0)
        timeout = 25000
        start = time.ticks_us()
        while echo.value() == 0:
            if time.ticks_diff(time.ticks_us(), start) > timeout: return None
        pulse_start = time.ticks_us()
        while echo.value() == 1:
            if time.ticks_diff(time.ticks_us(), pulse_start) > timeout: return None
        pulse_end = time.ticks_us()
        distance_cm = (time.ticks_diff(pulse_end, pulse_start) / 2) * 0.0343
        if distance_cm < 2 or distance_cm > 400: return None
        return round(distance_cm, 1)
    except Exception as e:
        log.error("Ultrasonic read failed: %s", e)
        return None


def _cycle(cfg, wifi, cam, sd, mqtt):
    if not wifi.is_connected():
        ssid = cfg.get("wifi.sta.ssid")
        password = cfg.get("wifi.sta.password")
        if ssid and password:
            gc.collect()
            wifi.start_sta(ssid, password, hostname="tank-monitor", timeout=15,
                           reconnect=cfg.get("wifi.sta.reconnect", True),
                           sync_ntp=cfg.get("ntp.enabled", True),
                           ntp_offset=cfg.get("ntp.timezone_offset", 0))

    distance = None
    if cfg.get("tank_monitor.use_ultrasonic", False):
        distance = read_ultrasonic(cfg.get("tank_monitor.trig_pin", 12),
                                   cfg.get("tank_monitor.echo_pin", 13))
        if distance is not None:
            log.info("Distance: %s cm", distance)

    if not cam.is_initialized():
        gc.collect()
        cam.init(frame_size=cfg.get("camera.frame_size", "VGA"),
                 quality=cfg.get("camera.quality", 12))
        cam.apply_image_settings(cfg)

    log.info("Capturing image...")
    jpeg = cam.capture()
    if not jpeg:
        log.error("Capture failed")
        return

    log.info("Captured %d bytes", len(jpeg))

    if sd is not None and sd.is_mounted:
        sd.save_image(jpeg, prefix="tank")

    if wifi.is_connected():
        # Webhook
        if cfg.get("webhook.enabled"):
            url = cfg.get("webhook.url")
            if url:
                b64 = image_to_base64(jpeg)
                if b64:
                    payload = {
                        "device": "esp32cam-tank",
                        "event": "tank_check",
                        "timestamp": time.time(),
                        "distance_cm": distance,
                        "image_base64": b64,
                    }
                    send_webhook_json(url, payload,
                                      timeout=cfg.get("webhook.timeout", 10))
                del b64
                gc.collect()

        # MQTT
        if mqtt and mqtt.connected:
            try:
                mqtt.publish_telemetry("sensor", {
                    "distance_cm": distance,
                    "timestamp": time.time()
                })
                mqtt.publish_image("image", jpeg)
            except Exception as e:
                log.error("MQTT publish failed: %s", e)


def run(cfg):
    log.info("=== Tank Monitor Starting ===")
    sleep_time = cfg.get("tank_monitor.sleep_seconds", DEFAULT_SLEEP_SECONDS)
    sleep_mode = cfg.get("tank_monitor.sleep_mode", "light")

    board = Board(cfg.get("board.variant", "ai_thinker"))
    led = LED(board, cfg=cfg)
    if led.is_available(): led.flash(200)

    wifi = WiFiManager()
    ssid = cfg.get("wifi.sta.ssid")
    password = cfg.get("wifi.sta.password")
    if ssid and password:
        gc.collect()
        wifi.start_sta(ssid, password, hostname="tank-monitor", timeout=15,
                       reconnect=cfg.get("wifi.sta.reconnect", True),
                       sync_ntp=cfg.get("ntp.enabled", True),
                       ntp_offset=cfg.get("ntp.timezone_offset", 0))

    cam = Camera(board)
    
    sd = None
    if cfg.get("sd.enabled", True):
        sd = SDManager(
            mount_point=cfg.get("sd.mount_point", "/sd"),
            gallery_dir=cfg.get("sd.gallery_dir", "/sd/captures"),
        )
        if not sd.mount():
            log.warning("SD card could not be mounted; images will not be saved")
            sd = None

    mqtt = None
    if cfg.get("mqtt.enabled", False):
        mqtt = MQTTManager(cfg)
        mqtt.connect()

    while True:
        try:
            _cycle(cfg, wifi, cam, sd, mqtt)
        except Exception as e:
            log.error("Cycle failed: %s", e)

        if sleep_mode == "deep":
            log.info("Deep sleeping for %d seconds...", sleep_time)
            wifi.stop()
            led.off()
            if sd: sd.unmount()
            if mqtt: mqtt.disconnect()
            gc.collect()
            machine.deepsleep(sleep_time * 1000)
            return

        log.info("Sleeping %d seconds (light mode)...", sleep_time)
        gc.collect()
        time.sleep(sleep_time)


if __name__ == "__main__":
    from esp32cam import Config
    try:
        _cfg = Config()
        _cfg.load()
        run(_cfg)
    except Exception as e:
        log.critical("Unhandled error: %s", e)
        time.sleep(60)
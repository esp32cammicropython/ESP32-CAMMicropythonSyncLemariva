"""
SD Card management for ESP32-CAM (lemariva firmware, SPI mode).

Mounting (with retry), directories, and memory-safe image saving.

Pin sources, in order of precedence:
1. config overrides: sd.sck / sd.mosi / sd.miso / sd.cs
2. the board variant table (lib/esp32cam/board.py)
3. AI-Thinker defaults: SCK=14, MOSI(CMD)=15, MISO(D0)=2, CS(D3)=13

The previous version hard-coded CS=13/SCK=14/MOSI=15/MISO=2 while the board
table claimed CS=5/MOSI=13 -- and nothing told the tank-monitor code that
GPIO 14/15 were taken. Pins are now defined in ONE place (the board table)
and the tank defaults avoid them.

Removed: the boot-attempt counter (boot_count_read/write) -- no component
ever called it; the /sd/.bootcount file it created was dead weight.

Copyright (C) 2026 ESP32-CAM Suite Contributors
License: GPL-3.0-or-later
"""

import os
import time
import gc
from .log import get_logger

log = get_logger("sd")

# AI-Thinker ESP32-CAM SD pins in SPI mode (slot 1; HS2 wiring:
# CLK=14, CMD=15, D0=2, D3=13). Fallback only -- the board table is the
# source of truth and config overrides win.
SD_DEFAULTS = {"sck": 14, "mosi": 15, "miso": 2, "cs": 13}

_pins_cache = None


def _resolve_pins():
    """Resolve (sck, mosi, miso, cs) once: defaults <- board <- config."""
    global _pins_cache
    if _pins_cache is not None:
        return _pins_cache

    pins = dict(SD_DEFAULTS)
    cfg = None
    try:
        from .config import get_config
        cfg = get_config()
    except Exception:
        cfg = None

    # Board variant table
    try:
        from .board import Board
        variant = cfg.get("board.variant") if cfg else None
        sd_cfg = Board(variant).get_sd_config()
        if sd_cfg:
            for src, dst in (("clk", "sck"), ("mosi", "mosi"),
                             ("miso", "miso"), ("cs", "cs")):
                if sd_cfg.get(src) is not None:
                    pins[dst] = int(sd_cfg[src])
    except Exception as e:
        log.debug("board SD config unavailable (%s); using defaults", e)

    # Config overrides win
    if cfg is not None:
        for key in ("sck", "mosi", "miso", "cs"):
            v = cfg.get("sd." + key)
            if v is not None:
                pins[key] = int(v)

    _pins_cache = pins
    log.info("SD pins: SCK=%d MOSI=%d MISO=%d CS=%d",
             pins["sck"], pins["mosi"], pins["miso"], pins["cs"])
    return pins


class SDManager:
    """
    SD Card manager.

    Usage:
        sd = SDManager()
        if sd.mount():
            sd.save_image(jpeg_bytes, "doorbell")
            sd.unmount()
    """

    def __init__(self, mount_point="/sd", gallery_dir="/sd/captures"):
        self.mount_point = mount_point
        self.gallery_dir = gallery_dir
        self.is_mounted = False
        self._sd = None

    def _new_card(self):
        import machine  # local: keeps this module importable on a host
        pins = _resolve_pins()
        try:
            return machine.SDCard(slot=1, cs=pins["cs"], sck=pins["sck"],
                                  mosi=pins["mosi"], miso=pins["miso"])
        except Exception as e:
            log.warning("SDCard with explicit pins failed: %s; trying "
                        "slot defaults", e)
            return machine.SDCard(slot=1)

    def mount(self):
        """Mount the SD card (with one retry). Returns True if mounted."""
        if self.is_mounted:
            return True

        try:
            os.stat(self.mount_point)
            self.is_mounted = True
            log.info("SD card already mounted at %s", self.mount_point)
            self._ensure_dir(self.gallery_dir)
            return True
        except OSError:
            pass

        log.info("Mounting SD card...")
        for attempt in (1, 2):
            sd = None
            try:
                sd = self._new_card()
                os.mount(sd, self.mount_point)
                self._sd = sd
                self.is_mounted = True
                log.info("SD card mounted at %s", self.mount_point)
                self._ensure_dir(self.gallery_dir)
                return True
            except Exception as e:
                log.error("SD mount attempt %d failed: %s", attempt, e)
                if sd is not None:
                    try:
                        sd.deinit()
                    except Exception:
                        pass
                time.sleep_ms(200)

        self.is_mounted = False
        return False

    def unmount(self):
        """Unmount and release the SPI bus / pins."""
        if self.is_mounted:
            try:
                os.umount(self.mount_point)
            except Exception as e:
                log.error("Failed to unmount SD card: %s", e)
            self.is_mounted = False
        if self._sd is not None:
            try:
                self._sd.deinit()
            except Exception:
                pass
            self._sd = None
        log.info("SD card unmounted")

    def _ensure_dir(self, path):
        try:
            os.mkdir(path)
        except OSError as e:
            if e.args and e.args[0] == 17:  # EEXIST
                pass
            else:
                raise

    def save_image(self, jpeg_bytes, prefix="capture"):
        """Save JPEG bytes with a timestamp. Returns path or None."""
        if not self.is_mounted:
            log.error("SD card not mounted")
            return None

        gc.collect()

        try:
            ts = time.localtime()
            filename = "%s_%04d%02d%02d_%02d%02d%02d.jpg" % (
                prefix, ts[0], ts[1], ts[2], ts[3], ts[4], ts[5]
            )
            filepath = self.gallery_dir + "/" + filename

            log.info("Saving image to %s (%d bytes)", filepath,
                     len(jpeg_bytes))

            with open(filepath, "wb") as f:
                f.write(jpeg_bytes)

            log.info("Image saved successfully")
            return filepath

        except Exception as e:
            log.error("Failed to save image to SD: %s", e)
            return None
        finally:
            gc.collect()

    def list_images(self, limit=20):
        """List recent images (newest first)."""
        if not self.is_mounted:
            return []
        try:
            files = os.listdir(self.gallery_dir)
            jpgs = [f for f in files if f.endswith(".jpg")]
            jpgs.sort(reverse=True)
            return jpgs[:limit]
        except Exception as e:
            log.error("Failed to list images: %s", e)
            return []

    def get_image_path(self, filename):
        return self.gallery_dir + "/" + filename

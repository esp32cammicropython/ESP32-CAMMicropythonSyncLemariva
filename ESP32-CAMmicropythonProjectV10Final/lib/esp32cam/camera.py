"""
High-level camera wrapper for ESP32-CAM (lemariva/micropython-camera-driver).

Wraps the module-level lemariva camera API (camera.init(0), camera.capture(),
camera.framesize(...), camera.quality(...)) with robust error handling,
guarded imports (so this module imports cleanly on a CPython host / CI),
and configuration-driven sensor tuning.

Quality convention (lemariva firmware): 1-63, LOWER = better. The value
from config is used verbatim -- no re-mapping.

Copyright (C) 2026 ESP32-CAM Suite Contributors
License: GPL-3.0-or-later
"""

import gc
from .log import get_logger

log = get_logger("camera")

# Guarded: on a host (tests/CI) or wrong firmware the module still imports.
try:
    import camera as _cam_mod
    CAMERA_MODULE_AVAILABLE = True
except ImportError:
    CAMERA_MODULE_AVAILABLE = False
    log.warning(
        "camera module not available - flash the lemariva "
        "micropython-camera-driver firmware (see docs/INSTALL.md). "
        "Camera features are disabled.")

# Frame size mapping (config string -> camera module constant name).
# Constants are resolved dynamically at runtime, so a firmware build that
# lacks one logs a warning instead of raising AttributeError.
FRAME_SIZES = {
    "96x96": "FRAME_96X96",
    "QQVGA": "FRAME_QQVGA",
    "QCIF": "FRAME_QCIF",
    "HQVGA": "FRAME_HQVGA",
    "QVGA": "FRAME_QVGA",
    "240x240": "FRAME_240X240",
    "CIF": "FRAME_CIF",
    "HVGA": "FRAME_HVGA",
    "VGA": "FRAME_VGA",
    "SVGA": "FRAME_SVGA",
    "XGA": "FRAME_XGA",
    "HD": "FRAME_HD",
    "SXGA": "FRAME_SXGA",
    "UXGA": "FRAME_UXGA",
}

DEFAULT_FRAME_SIZE = "SVGA"

FRAME_SIZE_PRESETS = {
    "low": "QVGA",
    "medium": "SVGA",
    "high": "XGA",
    "max": "UXGA",
}

# Numeric config values follow the esp32-camera enum order; names are
# accepted too.
SPECIAL_EFFECTS_ORDER = ("EFFECT_NONE", "EFFECT_NEG", "EFFECT_BW",
                         "EFFECT_RED", "EFFECT_GREEN", "EFFECT_BLUE",
                         "EFFECT_RETRO")
SPECIAL_EFFECT_NAMES = {
    "none": "EFFECT_NONE", "negative": "EFFECT_NEG",
    "grayscale": "EFFECT_BW", "red": "EFFECT_RED",
    "green": "EFFECT_GREEN", "blue": "EFFECT_BLUE",
    "retro": "EFFECT_RETRO",
}

WB_MODES_ORDER = ("WB_NONE", "WB_SUNNY", "WB_CLOUDY", "WB_OFFICE", "WB_HOME")
WB_MODE_NAMES = {
    "none": "WB_NONE", "sunny": "WB_SUNNY", "cloudy": "WB_CLOUDY",
    "office": "WB_OFFICE", "home": "WB_HOME",
}


class CameraError(Exception):
    """Camera operation error."""
    pass


class Camera:
    """
    High-level camera interface over the lemariva camera module.

    Usage:
        board = Board("ai_thinker")
        cam = Camera(board)
        cam.init()
        jpeg = cam.capture()
        cam.deinit()
    """

    def __init__(self, board=None):
        self.board = board
        self._initialized = False
        self._quality = 12
        self._frame_size = DEFAULT_FRAME_SIZE

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _resolve_const(self, const_name):
        """Resolve a camera module constant by name; None if unsupported."""
        if not CAMERA_MODULE_AVAILABLE:
            return None
        return getattr(_cam_mod, const_name, None)

    def _resolve_effect(self, value):
        """Accept an int (enum order) or a name for special_effect."""
        if isinstance(value, int):
            if 0 <= value < len(SPECIAL_EFFECTS_ORDER):
                return SPECIAL_EFFECTS_ORDER[value]
            return None
        return SPECIAL_EFFECT_NAMES.get(str(value).lower())

    def _resolve_wb(self, value):
        """Accept an int (enum order) or a name for wb_mode."""
        if isinstance(value, int):
            if 0 <= value < len(WB_MODES_ORDER):
                return WB_MODES_ORDER[value]
            return None
        return WB_MODE_NAMES.get(str(value).lower())

    def _set_framesize(self, size_name):
        if size_name not in FRAME_SIZES:
            raise ValueError("Unknown frame size: %s" % size_name)
        self._frame_size = size_name
        if self._initialized and CAMERA_MODULE_AVAILABLE:
            const = self._resolve_const(FRAME_SIZES[size_name])
            if const is None:
                log.warning("Firmware has no %s constant; size not changed",
                            FRAME_SIZES[size_name])
                return
            try:
                _cam_mod.framesize(const)
                log.debug("Frame size set to %s", size_name)
            except Exception as e:
                log.error("Failed to set frame size: %s", e)

    def _set_quality(self, quality):
        q = max(1, min(63, int(quality)))
        self._quality = q
        if self._initialized and CAMERA_MODULE_AVAILABLE:
            try:
                _cam_mod.quality(q)
                log.debug("Quality set to %d", q)
            except Exception as e:
                log.error("Failed to set quality: %s", e)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def init(self, frame_size=None, quality=None):
        """
        Initialize the camera hardware.

        Args:
            frame_size: Frame size name (e.g. "SVGA") or None for default
            quality: JPEG quality 1-63 (lower = better) or None for default

        Returns:
            True if successful

        Raises:
            CameraError: If initialization fails
        """
        if self._initialized:
            log.warning("Camera already initialized")
            return True

        if not CAMERA_MODULE_AVAILABLE:
            raise CameraError(
                "camera module not available. Flash the lemariva "
                "micropython-camera-driver firmware (see docs/INSTALL.md).")

        log.info("Initializing camera (lemariva API)...")

        try:
            result = _cam_mod.init(0)
            if not result:
                raise CameraError("camera.init(0) returned False")
        except CameraError:
            raise
        except Exception as e:
            raise CameraError("Camera init failed: %s" % e)

        self._initialized = True

        # Apply size/quality afterwards; the hardware is up, so failures
        # here are logged, not fatal.
        if frame_size:
            self._set_framesize(frame_size)
        if quality is not None:
            self._set_quality(quality)

        log.info("Camera initialized (%s, quality=%d)",
                 self._frame_size, self._quality)
        return True

    def deinit(self):
        """Deinitialize the camera and release resources."""
        if not self._initialized:
            return

        log.info("Deinitializing camera...")
        if CAMERA_MODULE_AVAILABLE:
            try:
                _cam_mod.deinit()
            except Exception as e:
                log.debug("camera deinit: %s", e)

        self._initialized = False
        gc.collect()
        log.info("Camera deinitialized")

    # ------------------------------------------------------------------
    # Capture
    # ------------------------------------------------------------------
    def capture(self):
        """
        Capture a single frame.

        Returns:
            JPEG bytes or None if capture failed
        """
        if not self._initialized:
            raise CameraError("Camera not initialized")

        gc.collect()

        try:
            jpeg = _cam_mod.capture()
            if jpeg is None:
                log.warning("Capture returned None")
                return None

            log.debug("Captured %d bytes", len(jpeg))
            return jpeg

        except Exception as e:
            log.error("Capture failed: %s", e)
            return None

    def capture_to_file(self, filepath):
        """
        Capture a frame and save to file.
        Optimized for speed to avoid WDT resets during flash I/O.
        """
        if not self._initialized:
            raise CameraError("Camera not initialized")

        gc.collect()
        jpeg = None
        try:
            jpeg = _cam_mod.capture()
            if jpeg is None:
                log.warning("Capture returned None")
                return False

            with open(filepath, "wb") as f:
                f.write(jpeg)

            log.info("Saved capture to %s (%d bytes)", filepath, len(jpeg))
            return True

        except Exception as e:
            log.error("Failed to save capture: %s", e)
            return False
        finally:
            jpeg = None
            gc.collect()

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def set_quality(self, quality):
        """Set JPEG quality (1-63, lower = better)."""
        if not (1 <= int(quality) <= 63):
            raise ValueError("Quality must be 1-63")
        self._set_quality(quality)

    def set_frame_size(self, size_name):
        """Set frame size by name (e.g. "SVGA", "VGA", "XGA")."""
        self._set_framesize(size_name)

    def set_brightness(self, level):
        """Set brightness (-2 to 2)."""
        if self._initialized and CAMERA_MODULE_AVAILABLE:
            try:
                _cam_mod.brightness(int(level))
            except Exception as e:
                log.error("Failed to set brightness: %s", e)

    def set_contrast(self, level):
        """Set contrast (-2 to 2)."""
        if self._initialized and CAMERA_MODULE_AVAILABLE:
            try:
                _cam_mod.contrast(int(level))
            except Exception as e:
                log.error("Failed to set contrast: %s", e)

    def set_saturation(self, level):
        """Set saturation (-2 to 2)."""
        if self._initialized and CAMERA_MODULE_AVAILABLE:
            try:
                _cam_mod.saturation(int(level))
            except Exception as e:
                log.error("Failed to set saturation: %s", e)

    def set_hmirror(self, enable):
        """Enable/disable horizontal mirror."""
        if self._initialized and CAMERA_MODULE_AVAILABLE:
            try:
                _cam_mod.mirror(bool(enable))
            except Exception as e:
                log.error("Failed to set mirror: %s", e)

    def set_vflip(self, enable):
        """Enable/disable vertical flip."""
        if self._initialized and CAMERA_MODULE_AVAILABLE:
            try:
                _cam_mod.flip(bool(enable))
            except Exception as e:
                log.error("Failed to set flip: %s", e)

    def set_special_effect(self, effect):
        """
        Set special effect. Accepts the enum-order int (0-6, matching the
        esp32-camera order) or a name ("none", "negative", "grayscale",
        "red", "green", "blue", "retro").
        """
        const_name = self._resolve_effect(effect)
        if const_name is None:
            raise ValueError("Unknown effect: %r" % (effect,))
        const = self._resolve_const(const_name)
        if const is None:
            log.warning("Firmware has no %s constant", const_name)
            return
        if self._initialized and CAMERA_MODULE_AVAILABLE:
            try:
                _cam_mod.speffect(const)
            except Exception as e:
                log.error("Failed to set special effect: %s", e)

    def set_white_balance(self, wb):
        """
        Set white balance mode. Accepts the enum-order int (0-4) or a name
        ("none", "sunny", "cloudy", "office", "home").
        """
        const_name = self._resolve_wb(wb)
        if const_name is None:
            raise ValueError("Unknown white balance: %r" % (wb,))
        const = self._resolve_const(const_name)
        if const is None:
            log.warning("Firmware has no %s constant", const_name)
            return
        if self._initialized and CAMERA_MODULE_AVAILABLE:
            try:
                _cam_mod.whitebalance(const)
            except Exception as e:
                log.error("Failed to set white balance: %s", e)

    def apply_image_settings(self, cfg):
        """
        Apply camera.* tuning keys from config (brightness, contrast,
        saturation, special_effect, wb_mode, hmirror, vflip). Keys the
        lemariva module does not implement would be skipped silently, so
        DEFAULTS only contains keys this API actually supports.
        """
        if not self._initialized or not cfg:
            return
        cam_cfg = cfg.get("camera", {})
        for key, value in cam_cfg.items():
            if key in ("frame_size", "quality"):
                continue
            try:
                if key == "brightness":
                    self.set_brightness(value)
                elif key == "contrast":
                    self.set_contrast(value)
                elif key == "saturation":
                    self.set_saturation(value)
                elif key == "special_effect":
                    self.set_special_effect(value)
                elif key == "wb_mode":
                    self.set_white_balance(value)
                elif key == "hmirror":
                    if value:
                        self.set_hmirror(True)
                elif key == "vflip":
                    if value:
                        self.set_vflip(True)
            except Exception as e:
                log.debug("Could not apply camera.%s: %s", key, e)

    def is_initialized(self):
        """Check if camera is initialized."""
        return self._initialized

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.deinit()
        return False

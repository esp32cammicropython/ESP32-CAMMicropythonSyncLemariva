# Hardware Guide

## AI-Thinker ESP32-CAM Pin Map

### Camera (Fixed, do not reassign)
- **PWDN:** 32
- **XCLK:** 0
- **SIOD (SDA):** 26
- **SIOC (SCL):** 27
- **Y9..Y2:** 35, 34, 39, 36, 21, 19, 18, 5
- **VSYNC:** 25
- **HREF:** 23
- **PCLK:** 22

### microSD (SPI Mode)
- **CS:** 13
- **SCK:** 14 ⚠️ *(See GPIO 14 Conflict below)*
- **MOSI:** 15
- **MISO:** 2

### Other
- **White Flash LED:** 4 *(Also SD DATA1)*
- **Red Status LED:** 33 *(Inverted logic, not broken out)*

### Actually Free GPIOs (stock board, SD enabled)
- **12** *(boot-strap pin: pulled HIGH at reset changes the flash voltage - avoid external pull-ups)*
- **3** *(U0RXD - free only if you never need serial input)*
- **2, 13, 14, 15** belong to the SD card; **4** is the flash LED; **0** is XCLK/boot-strap; **1** is U0TXD.
- **GPIO 32 is PWDN, GPIO 34/35/36/39 are the camera data bus** - they are NOT available, contrary to older advice in this document.

---

## ⚠️ The GPIO 14 Conflict
GPIO 14 is the SD card clock (SCK). Early designs attempted to use it as a wake button for the Doorbell app. However, a pressed button can short the SPI clock during bus activity, causing intermittent, seemingly random SD mount failures.

**Resolution:** The Doorbell app uses the **RST/EN** button as the trigger. This produces a clean, reliable hardware reset that the lemariva firmware handles perfectly. No GPIO is claimed for wake by default. The same conflict is why the Tank Monitor's ultrasonic sensor defaults to **GPIO 12/13**, configurable via `tank_monitor.trig_pin`/`echo_pin` (the old defaults were 14/15 - the SD clock and command lines themselves).

---

## Doorbell Button Wiring
To use the device as a doorbell, wire a momentary button to trigger a hardware reset:
```text
RST pad ──┬── [ momentary button ] ──┬── GND
          │   (external, panel mount) │
     (onboard RST button still works)
```
Each press = one full cycle (capture → SD → MQTT → deep sleep).

---

## Battery Voltage Divider

**Read this before wiring anything.** The previous version of this guide
recommended GPIO 35 - that is camera data line Y9/D7. Wiring a divider to
it breaks the camera, and the same is true for GPIO 34/36/39; GPIO 32 is
the camera PWDN line. ADC2 pins (e.g., 12/13) cannot be read while WiFi
is active. **The stock AI-Thinker therefore has no usable ADC1 input.**

Realistic options:

1. **Custom board / different module** (e.g., a board that breaks out
   ADC1 pins): wire the divider to a genuinely free ADC1 GPIO and set
   `battery.adc_pin` accordingly.
2. **No battery monitoring** on the stock board - keep
   `battery.enabled: false`.

For custom wiring, the divider math is unchanged:

```text
Battery (+) ────[ 100 kΩ ]────┬────[ 100 kΩ ]──── GND
                              │
                              └──── free ADC1 GPIO
```
- Two equal resistors → `divider_ratio: 2.0` in `config.json`.
- 4.2V battery → 2.1V at the pin (safe for the 3.3V ADC).
- 100 kΩ keeps quiescent drain minimal (~21 µA).

---

## Power Requirements
The ESP32-CAM draws ~180 mA idle, and **300–400 mA peaks** during WiFi TX with the flash LED on.
- **Recommended:** 5V / 2A wall adapter into the 5V pin, or a high-quality MB USB baseboard.
- **Avoid:** PC USB ports with long, thin cables, or powering via the 3.3V pin from a weak USB-TTL regulator. These cause brownout resets during camera init or WiFi connect.
- **Pro Tip:** Solder a 470 µF electrolytic capacitor across the 5V and GND pins close to the board to smooth out TX spikes.

---

## Flashing Wiring (USB-TTL, no MB baseboard)

| USB-TTL | ESP32-CAM |
|---|---|
| 5V | 5V |
| GND | GND |
| TX | U0R (GPIO 3) |
| RX | U0T (GPIO 1) |
| — | **GPIO 0 → GND** (flash mode) |

Sequence: jumper GPIO 0 to GND → power on → flash → **remove the jumper** → press RST.

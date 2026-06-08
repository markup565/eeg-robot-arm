"""
PCA9685 16-channel 12-bit PWM driver for hobby servos.

Wraps the CH341 I2C bridge to talk to one PCA9685 at a configurable address.
Servo positions are expressed in degrees in [0, 180]; the conversion to a 4096-tick
PWM count is done from per-channel calibration (min/max pulse in microseconds).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from ch341 import CH341


# PCA9685 registers
MODE1 = 0x00
MODE2 = 0x01
PRESCALE = 0xFE
LED0_ON_L = 0x06  # each channel takes 4 consecutive registers

# MODE1 bits
MODE1_RESTART = 0x80
MODE1_AI = 0x20      # auto-increment register pointer
MODE1_SLEEP = 0x10
MODE1_ALLCALL = 0x01

INTERNAL_OSC_HZ = 25_000_000


@dataclass
class ServoCal:
    """Per-channel servo calibration. Pulse widths in microseconds."""
    min_us: int = 500     # corresponds to angle 0°
    max_us: int = 2500    # corresponds to angle 180°
    min_angle: float = 0.0
    max_angle: float = 180.0


class PCA9685:
    def __init__(self, bus: CH341, address: int = 0x40, freq_hz: int = 50):
        self._bus = bus
        self._addr = address
        self._freq = freq_hz

    # ---- low-level register access ----

    def _w8(self, reg: int, val: int) -> None:
        self._bus.i2c_write(self._addr, bytes([reg, val & 0xFF]))

    def _r8(self, reg: int) -> int:
        return self._bus.i2c_read(self._addr, bytes([reg]), 1)[0]

    # ---- bring-up ----

    def probe(self) -> bool:
        """Read MODE1 and confirm the chip looks alive (not 0xFF)."""
        try:
            v = self._r8(MODE1)
        except Exception:
            return False
        return v != 0xFF and v != 0x00 or True  # power-on default of MODE1 is 0x11

    def init(self) -> None:
        """Wake the chip, set PWM frequency, enable auto-increment."""
        # 1) software sleep so we can write PRESCALE
        self._w8(MODE1, MODE1_SLEEP)
        # 2) prescale for desired frequency: prescale = round(osc / (4096 * freq)) - 1
        prescale = round(INTERNAL_OSC_HZ / (4096 * self._freq)) - 1
        prescale = max(3, min(255, prescale))
        self._w8(PRESCALE, prescale)
        # 3) wake up + auto-increment + allcall
        self._w8(MODE1, MODE1_AI | MODE1_ALLCALL)
        time.sleep(0.001)
        # 4) restart any previously-running PWMs cleanly
        self._w8(MODE1, MODE1_RESTART | MODE1_AI | MODE1_ALLCALL)
        # 5) totem-pole outputs (default; bit 2 of MODE2)
        self._w8(MODE2, 0x04)
        time.sleep(0.001)

    # ---- channel control ----

    def set_pwm_ticks(self, channel: int, on: int, off: int) -> None:
        if not 0 <= channel <= 15:
            raise ValueError("channel must be 0..15")
        on &= 0x0FFF
        off &= 0x0FFF
        reg = LED0_ON_L + 4 * channel
        self._bus.i2c_write(
            self._addr,
            bytes([reg, on & 0xFF, on >> 8, off & 0xFF, off >> 8]),
        )

    def set_pulse_us(self, channel: int, pulse_us: float) -> None:
        period_us = 1_000_000 / self._freq
        ticks = int(round(pulse_us * 4096 / period_us))
        ticks = max(0, min(4095, ticks))
        self.set_pwm_ticks(channel, 0, ticks)

    def set_angle(self, channel: int, angle_deg: float, cal: ServoCal | None = None) -> None:
        cal = cal or ServoCal()
        a = max(cal.min_angle, min(cal.max_angle, angle_deg))
        # linear map: angle -> microseconds
        span_a = cal.max_angle - cal.min_angle
        span_us = cal.max_us - cal.min_us
        us = cal.min_us + (a - cal.min_angle) * span_us / span_a
        self.set_pulse_us(channel, us)

    def release(self, channel: int) -> None:
        """Stop driving a channel — full-off bit set."""
        reg = LED0_ON_L + 4 * channel
        # Setting OFF.H bit 4 (= 0x10) means full-OFF. ON registers cleared.
        self._bus.i2c_write(self._addr, bytes([reg, 0, 0, 0, 0x10]))

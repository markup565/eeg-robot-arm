"""
RGB status LED (channels 13/14/15 on the PCA9685) helper.

Maps friendly names to color tuples and writes them as 12-bit PWM.
"""

from __future__ import annotations

from arm_config import RGB_LED
from pca9685 import PCA9685


# 12-bit PWM range: 0 = off, 4095 = full on
MAX_PWM = 4095

NAMED = {
    "off":     (0, 0, 0),
    "red":     (255, 0, 0),
    "green":   (0, 255, 0),
    "blue":    (0, 0, 255),
    "yellow":  (255, 200, 0),
    "cyan":    (0, 200, 255),
    "magenta": (255, 0, 255),
    "white":   (255, 255, 255),
    "orange":  (255, 80, 0),
}


class RgbLed:
    def __init__(self, chip: PCA9685):
        self._chip = chip

    def set_rgb(self, r: int, g: int, b: int) -> None:
        # accept 0..255 OR 0..4095; auto-scale.
        def scale(x: int) -> int:
            x = max(0, min(4095, x))
            if x <= 255:
                x = int(x * MAX_PWM / 255)
            return x
        self._chip.set_pwm_ticks(RGB_LED["red"],   0, scale(r))
        self._chip.set_pwm_ticks(RGB_LED["green"], 0, scale(g))
        self._chip.set_pwm_ticks(RGB_LED["blue"],  0, scale(b))

    def set(self, name: str) -> None:
        if name not in NAMED:
            raise ValueError(f"unknown color '{name}'. Known: {list(NAMED)}")
        self.set_rgb(*NAMED[name])

    def off(self) -> None:
        self.set("off")

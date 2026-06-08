"""
Cycle the RGB LED through named colors. Visual confirmation that
the I2C link is alive and channels 13/14/15 really are R/G/B.
"""

import time

from ch341 import CH341, I2C_SPEED_STD_100K
from pca9685 import PCA9685
from rgb_led import RgbLed


COLOR_SEQUENCE = ["red", "green", "blue", "yellow", "cyan", "magenta", "white", "off"]


def main() -> None:
    with CH341(index=0) as bus:
        bus.set_i2c_speed(I2C_SPEED_STD_100K)
        chip = PCA9685(bus, address=0x40)
        chip.init()
        led = RgbLed(chip)
        try:
            for color in COLOR_SEQUENCE:
                print(f"  -> {color}")
                led.set(color)
                time.sleep(0.8)
        finally:
            led.off()
            print("LED off.")


if __name__ == "__main__":
    main()

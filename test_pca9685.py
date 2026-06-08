"""
Step 2: confirm PCA9685 is reachable, read identifying registers,
and try a *very small* PWM blip on channel 0 only.

This does NOT command any servo to move to extreme positions — it only
checks that the chip accepts writes and we can read them back.
"""

import time

from ch341 import CH341, I2C_SPEED_STD_100K
from pca9685 import PCA9685, MODE1, PRESCALE


def main() -> None:
    with CH341(index=0) as bus:
        bus.set_i2c_speed(I2C_SPEED_STD_100K)

        # Try the most common addresses for PCA9685.
        for addr in (0x40, 0x41, 0x42, 0x43, 0x70):
            chip = PCA9685(bus, address=addr)
            try:
                mode1 = chip._r8(MODE1)
            except Exception as e:
                print(f"0x{addr:02X}: read failed ({e})")
                continue

            if mode1 == 0xFF:
                print(f"0x{addr:02X}: bus reads 0xFF — nothing there")
                continue

            print(f"0x{addr:02X}: MODE1 = 0x{mode1:02X}  <- looks like a real device")

            # Sanity: write PRESCALE for 50 Hz, read back, confirm.
            chip.init()
            ps = chip._r8(PRESCALE)
            mode1_after = chip._r8(MODE1)
            print(f"           after init: MODE1=0x{mode1_after:02X}  PRESCALE=0x{ps:02X}  (expect ~0x79 for 50Hz)")

            # Release every channel so nothing twitches.
            for ch in range(16):
                chip.release(ch)
            print("           all 16 channels released (no PWM driving)")
            return

        print("No PCA9685 found at 0x40/0x41/0x42/0x43/0x70.")
        print("Check power: green terminal V+ needs separate 5–6V supply for servos.")


if __name__ == "__main__":
    main()

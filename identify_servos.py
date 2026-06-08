"""
Auto-sweep servo identifier.

Walks channels 0..15 and wiggles each one with TINY movements (around 1500us).
You watch the arm and write down which joint twitched on which channel.

Each channel gets a clear banner so you have time to look up.
"""

from __future__ import annotations

import sys
import time

from ch341 import CH341, I2C_SPEED_STD_100K
from pca9685 import PCA9685


CENTER_US = 1500
WIGGLE_US = 80          # very small — won't slam into mechanical limits
WIGGLE_REPEATS = 4
WIGGLE_DELAY_S = 0.35
PAUSE_BEFORE_CHANNEL_S = 1.5


def banner(text: str) -> None:
    line = "=" * 60
    print(f"\n{line}\n>>> {text}\n{line}", flush=True)


def wiggle(chip: PCA9685, ch: int) -> None:
    chip.set_pulse_us(ch, CENTER_US)
    time.sleep(0.5)
    for _ in range(WIGGLE_REPEATS):
        chip.set_pulse_us(ch, CENTER_US + WIGGLE_US)
        time.sleep(WIGGLE_DELAY_S)
        chip.set_pulse_us(ch, CENTER_US - WIGGLE_US)
        time.sleep(WIGGLE_DELAY_S)
    chip.set_pulse_us(ch, CENTER_US)
    time.sleep(0.4)


def main() -> None:
    print("=" * 60)
    print("AUTO SERVO SWEEP")
    print("=" * 60)
    print("- Make sure V+ (5-6V external) is connected to PCA9685")
    print("- Put the arm in a roughly mid-range posture")
    print("- Watch the arm and write down which joint moves on which channel")
    print("- Ctrl+C aborts (all channels released)")
    print()
    print("Starting in 5 seconds...")
    time.sleep(5)

    with CH341(index=0) as bus:
        bus.set_i2c_speed(I2C_SPEED_STD_100K)
        chip = PCA9685(bus, address=0x40)
        chip.init()
        for ch in range(16):
            chip.release(ch)

        try:
            for ch in range(16):
                banner(f"CHANNEL {ch}  ({ch + 1}/16)  -- WATCH NOW")
                time.sleep(PAUSE_BEFORE_CHANNEL_S)
                wiggle(chip, ch)
                chip.release(ch)
                print(f"    channel {ch} done.")
        except KeyboardInterrupt:
            print("\n[interrupted]")
        finally:
            for ch in range(16):
                chip.release(ch)
            print("\nAll 16 channels released. Arm is limp.")
            print("Tell me which channel(s) made which joint move.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n[error] {e}", file=sys.stderr)
        try:
            with CH341(index=0) as bus:
                bus.set_i2c_speed(I2C_SPEED_STD_100K)
                chip = PCA9685(bus, address=0x40)
                for ch in range(16):
                    chip.release(ch)
        except Exception:
            pass
        sys.exit(1)

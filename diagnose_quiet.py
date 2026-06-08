"""
Diagnose channels that didn't visibly move during the first sweep.

Strategy: instead of a tiny wiggle around 1500us, do a SLOW ramp
across the whole servo range (about 800us .. 2200us), so even servos
that are stuck against a mechanical limit will sweep past their
current position and visibly move.

The ramp is slow (50us steps with 30ms between steps) so a healthy
servo will track it smoothly without jerking.

Edit CHANNELS_TO_TEST below to match the channels you've already
ruled in or out.
"""

from __future__ import annotations

import sys
import time

from ch341 import CH341, I2C_SPEED_STD_100K
from pca9685 import PCA9685


# Channels we already know are alive — skip them.
KNOWN_ALIVE = {2, 3}

# How wide to sweep on a "quiet" channel.
# Kept conservative — we don't know mechanical limits yet.
SAFE_MIN_US = 1100
SAFE_MAX_US = 1900
STEP_US = 25
STEP_DELAY_S = 0.04

PAUSE_BEFORE_CHANNEL_S = 2.0


def slow_ramp(chip: PCA9685, ch: int) -> None:
    # start at center, then ramp down, then up, then back to center
    chip.set_pulse_us(ch, 1500)
    time.sleep(0.5)

    # center -> min
    for us in range(1500, SAFE_MIN_US - 1, -STEP_US):
        chip.set_pulse_us(ch, us)
        time.sleep(STEP_DELAY_S)
    time.sleep(0.4)

    # min -> max
    for us in range(SAFE_MIN_US, SAFE_MAX_US + 1, STEP_US):
        chip.set_pulse_us(ch, us)
        time.sleep(STEP_DELAY_S)
    time.sleep(0.4)

    # max -> center
    for us in range(SAFE_MAX_US, 1500 - 1, -STEP_US):
        chip.set_pulse_us(ch, us)
        time.sleep(STEP_DELAY_S)
    time.sleep(0.3)


def main() -> None:
    targets = [c for c in range(16) if c not in KNOWN_ALIVE]
    print("=" * 60)
    print("QUIET-CHANNEL DIAGNOSTIC")
    print("=" * 60)
    print(f"Skipping known-alive channels: {sorted(KNOWN_ALIVE)}")
    print(f"Probing: {targets}")
    print("Sweep range: 900us..2100us, slow ramp (50us steps, 30ms each)")
    print("Watch for ANY motion -- creak, twitch, or smooth move.")
    print()
    print("Starting in 5 seconds. Ctrl+C to abort.")
    time.sleep(5)

    with CH341(index=0) as bus:
        bus.set_i2c_speed(I2C_SPEED_STD_100K)
        chip = PCA9685(bus, address=0x40)
        chip.init()
        for ch in range(16):
            chip.release(ch)

        try:
            for ch in targets:
                print(f"\n{'=' * 60}\n>>> CHANNEL {ch}  -- slow ramp NOW\n{'=' * 60}", flush=True)
                time.sleep(PAUSE_BEFORE_CHANNEL_S)
                slow_ramp(chip, ch)
                chip.release(ch)
                print(f"    channel {ch} done, released.")
        except KeyboardInterrupt:
            print("\n[interrupted]")
        finally:
            for ch in range(16):
                chip.release(ch)
            print("\nAll channels released.")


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

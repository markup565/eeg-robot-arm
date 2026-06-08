"""
Verify the saved calibration by slowly sweeping each joint from min_us
to max_us (and back) and watching for stall sounds / mechanical hits.

The arm moves SLOWLY (10 us steps, 50 ms/step). Press Ctrl+C if anything
sounds wrong.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from ch341 import CH341, I2C_SPEED_STD_100K
from pca9685 import PCA9685
from arm_config import ARM


CAL_FILE = Path(__file__).parent / "calibration.json"
STEP_US = 10
STEP_DELAY_S = 0.05
SETTLE_S = 0.6


def slow_seek(chip: PCA9685, ch: int, current: int, target: int) -> int:
    if target == current:
        return current
    direction = 1 if target > current else -1
    cur = current
    while cur != target:
        cur += direction * STEP_US
        if (direction > 0 and cur > target) or (direction < 0 and cur < target):
            cur = target
        chip.set_pulse_us(ch, cur)
        time.sleep(STEP_DELAY_S)
    return cur


def main() -> None:
    cal = json.loads(CAL_FILE.read_text(encoding="utf-8"))

    # Check every joint, but skip the comment field.
    joints_to_test = [name for name in ARM if name in cal]
    print("Verifying calibrated joints:", joints_to_test)
    print()
    print("For each joint we go: 1500 -> min -> max -> 1500.")
    print("If any joint groans/stalls/hits a stop, Ctrl+C immediately.")
    print()
    input("Press Enter to start... ")

    with CH341(index=0) as bus:
        bus.set_i2c_speed(I2C_SPEED_STD_100K)
        chip = PCA9685(bus, address=0x40)
        chip.init()

        try:
            for joint_name in joints_to_test:
                spec = ARM[joint_name]
                c = cal[joint_name]
                lo, hi = c["min_us"], c["max_us"]

                print(f"\n--- {joint_name} (ch{spec.channel}): sweeping {lo}us -> {hi}us ---")
                # bring to 1500 first (gentle start)
                chip.set_pulse_us(spec.channel, 1500)
                time.sleep(SETTLE_S)

                # 1500 -> midpoint inside [lo, hi] if 1500 is outside
                start = max(lo, min(hi, 1500))
                if start != 1500:
                    print(f"    1500 is outside [{lo},{hi}] -- entering range at {start} us first")
                    slow_seek(chip, spec.channel, 1500, start)
                    time.sleep(SETTLE_S)

                cur = start
                print(f"    going to MIN = {lo} us")
                cur = slow_seek(chip, spec.channel, cur, lo)
                time.sleep(SETTLE_S)

                print(f"    going to MAX = {hi} us")
                cur = slow_seek(chip, spec.channel, cur, hi)
                time.sleep(SETTLE_S)

                print(f"    returning to 1500 us")
                target_home = max(lo, min(hi, 1500))
                slow_seek(chip, spec.channel, cur, target_home)
                time.sleep(SETTLE_S)

                chip.release(spec.channel)
                print(f"    {joint_name} OK, channel released.")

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

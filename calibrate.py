"""
Interactive servo calibrator (Windows only — uses msvcrt).

Controls (one keypress, no Enter):
    UP arrow / k    : pulse += 10 us
    DOWN arrow / j  : pulse -= 10 us
    PAGE UP   / K   : pulse += 50 us
    PAGE DOWN / J   : pulse -= 50 us
    n               : save current pulse as MIN
    m               : save current pulse as MAX
    h               : back to 1500 us (HOME, slowly)
    q               : quit and save

The file calibration.json is updated when you press q.

We start at 1500us and ramp slowly so the servo doesn't slam to a new pose.
On exit, the channel is released (no power applied).

Safety:
  - hard caps at 600..2400 us (typical hobby servo electrical range)
  - any uncaught error releases all channels
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import msvcrt

from ch341 import CH341, I2C_SPEED_STD_100K
from pca9685 import PCA9685
from arm_config import ARM


CAL_FILE = Path(__file__).parent / "calibration.json"
HARD_MIN_US = 600
HARD_MAX_US = 2400
SMALL_STEP = 10
BIG_STEP = 50


def load_cal() -> dict:
    if CAL_FILE.exists():
        try:
            return json.loads(CAL_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def save_cal(data: dict) -> None:
    CAL_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"  saved -> {CAL_FILE}")


def slow_seek(chip: PCA9685, ch: int, current: int, target: int, step: int = 10, dt: float = 0.03) -> int:
    """Move from `current` to `target` in small steps. Returns the new pulse."""
    if target == current:
        return current
    direction = 1 if target > current else -1
    cur = current
    while cur != target:
        cur += direction * step
        if (direction > 0 and cur > target) or (direction < 0 and cur < target):
            cur = target
        chip.set_pulse_us(ch, cur)
        time.sleep(dt)
    return cur


def read_key() -> str:
    """Read a single keypress. Arrow keys come as a 2-byte sequence on Windows."""
    ch = msvcrt.getch()
    if ch in (b"\x00", b"\xe0"):  # extended key prefix on Windows
        second = msvcrt.getch()
        return {
            b"H": "UP",
            b"P": "DOWN",
            b"I": "PGUP",
            b"Q": "PGDN",
        }.get(second, "")
    try:
        return ch.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def calibrate_joint(joint_name: str) -> None:
    if joint_name not in ARM:
        print(f"unknown joint '{joint_name}'. Known: {list(ARM)}")
        return
    spec = ARM[joint_name]

    print(f"\n=== calibrating '{joint_name}' (channel {spec.channel}) ===")
    print("Controls:")
    print("  UP/DOWN arrows or k/j : +/- 10 us")
    print("  PGUP/PGDN  or  K/J    : +/- 50 us")
    print("  n  : save current pulse as MIN")
    print("  m  : save current pulse as MAX")
    print("  h  : ramp back to 1500 us (HOME)")
    print("  q  : quit and save")
    print()
    print("Strategy: move slowly outward in each direction. As soon as the")
    print("servo starts to STRAIN (gentle hum, slight tremor) -- back off")
    print("a step or two and press 'n' or 'm' there. Don't push to the stall.")
    print()
    input("Press Enter to start at 1500 us ... ")

    cal = load_cal()
    existing = cal.get(joint_name, {})
    saved_min = existing.get("min_us")
    saved_max = existing.get("max_us")

    pulse = 1500
    with CH341(index=0) as bus:
        bus.set_i2c_speed(I2C_SPEED_STD_100K)
        chip = PCA9685(bus, address=0x40)
        chip.init()
        # easy start: ramp from "release" to 1500 over ~0.5 s
        chip.set_pulse_us(spec.channel, pulse)
        time.sleep(0.6)

        try:
            while True:
                lo = f"{saved_min}" if saved_min is not None else "--"
                hi = f"{saved_max}" if saved_max is not None else "--"
                print(f"  pulse = {pulse} us   [saved min={lo}  max={hi}]   ", end="\r", flush=True)
                key = read_key()

                if key in ("UP", "k"):
                    target = min(HARD_MAX_US, pulse + SMALL_STEP)
                elif key in ("DOWN", "j"):
                    target = max(HARD_MIN_US, pulse - SMALL_STEP)
                elif key in ("PGUP", "K"):
                    target = min(HARD_MAX_US, pulse + BIG_STEP)
                elif key in ("PGDN", "J"):
                    target = max(HARD_MIN_US, pulse - BIG_STEP)
                elif key == "h":
                    print()
                    print("  ramping HOME (1500 us)...")
                    pulse = slow_seek(chip, spec.channel, pulse, 1500)
                    continue
                elif key == "n":
                    saved_min = pulse
                    print()
                    print(f"  >>> saved MIN = {pulse} us")
                    continue
                elif key == "m":
                    saved_max = pulse
                    print()
                    print(f"  >>> saved MAX = {pulse} us")
                    continue
                elif key == "q":
                    print()
                    print("  quitting...")
                    break
                else:
                    continue

                pulse = slow_seek(chip, spec.channel, pulse, target, step=2, dt=0.005)

            # back to home before release, so the servo doesn't snap on next run
            print("  returning to 1500 us...")
            slow_seek(chip, spec.channel, pulse, 1500)
            time.sleep(0.3)

        finally:
            chip.release(spec.channel)
            print(f"  channel {spec.channel} released.")

    if saved_min is None and saved_max is None:
        print("\n  no limits saved -- calibration.json unchanged for this joint.")
        return

    if saved_min is not None and saved_max is not None and saved_min >= saved_max:
        print(f"\n  ERROR: min ({saved_min}) >= max ({saved_max}). Discarding.")
        return

    cal[joint_name] = {
        "channel": spec.channel,
        "min_us": saved_min if saved_min is not None else existing.get("min_us", 1100),
        "max_us": saved_max if saved_max is not None else existing.get("max_us", 1900),
    }
    save_cal(cal)
    print(f"  '{joint_name}' -> min={cal[joint_name]['min_us']}us, max={cal[joint_name]['max_us']}us")


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        print(f"\nUsage: python calibrate.py <joint>")
        print(f"Known joints: {list(ARM)}")
        return
    for joint in sys.argv[1:]:
        try:
            calibrate_joint(joint)
        except Exception as e:
            print(f"\n[error in {joint}] {e}", file=sys.stderr)
            try:
                with CH341(index=0) as bus:
                    bus.set_i2c_speed(I2C_SPEED_STD_100K)
                    chip = PCA9685(bus, address=0x40)
                    for ch in range(16):
                        chip.release(ch)
            except Exception:
                pass


if __name__ == "__main__":
    main()

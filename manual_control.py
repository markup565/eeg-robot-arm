"""
Manual keyboard teleop for the arm.

Layout (single keypress, no Enter):
    a / d   : base   left / right
    w / s   : shoulder up / down
    q / e   : elbow  fold / extend
    z / x   : gripper close / open
    SPACE   : HOME pose
    r       : READY pose
    p       : PARK pose
    1..9    : speed select  (1 = slow, 9 = fast)
    g       : print joint status
    L       : LED color cycle
    ?       : help
    ESC / Q : quit (releases everything)

Movement is incremental: each keypress nudges the joint by ~5% of its range.
The motion is smooth (we ramp the pulse over a few PWM periods).
"""

from __future__ import annotations

import sys
import time

import msvcrt

from arm import Arm


HELP = __doc__

LED_CYCLE = ["green", "blue", "magenta", "cyan", "yellow", "white", "off"]


KEY_TO_JOINT = {
    "a": ("base", -1),
    "d": ("base", +1),
    "w": ("shoulder", +1),
    "s": ("shoulder", -1),
    "q": ("elbow", -1),
    "e": ("elbow", +1),
    "x": ("gripper", +1),
    "z": ("gripper", -1),
}


def read_key() -> str:
    ch = msvcrt.getch()
    if ch in (b"\x00", b"\xe0"):
        msvcrt.getch()
        return ""
    if ch == b"\x1b":  # ESC
        return "ESC"
    try:
        return ch.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def main() -> None:
    print(HELP)
    print("Connecting to arm...")
    with Arm() as arm:
        arm.led("green")

        # start at HOME so we know where we are
        print("Going HOME...")
        arm.go("home", speed_us_per_s=300)
        time.sleep(0.3)

        step = 0.05            # 5% of joint range per keypress
        speed = 600.0          # us/s
        led_idx = 0

        print("Ready. Press '?' for help, ESC or Q to quit.")
        while True:
            k = read_key()
            if not k:
                continue
            if k in ("ESC", "Q"):
                print("\nquitting...")
                break
            if k == "?":
                print(HELP)
                continue
            if k == "g":
                status = arm.joint_status()
                print()
                for name, s in status.items():
                    print(f"  {name:9}  ch{s['channel']:2}  pulse={s['pulse_us']:4} us  "
                          f"frac={s['fraction']:.2f}  range=[{s['min_us']},{s['max_us']}]")
                continue
            if k == " ":
                arm.led("yellow")
                arm.go("home", speed_us_per_s=speed)
                arm.led("green")
                continue
            if k == "r":
                arm.led("cyan")
                arm.go("ready", speed_us_per_s=speed)
                arm.led("green")
                continue
            if k == "p":
                arm.led("magenta")
                arm.go("park", speed_us_per_s=speed)
                arm.led("green")
                continue
            if k.isdigit() and "1" <= k <= "9":
                speed = 100 + (int(k) - 1) * 200  # 100 .. 1700 us/s
                print(f"  speed -> {speed:.0f} us/s")
                continue
            if k == "L":
                led_idx = (led_idx + 1) % len(LED_CYCLE)
                color = LED_CYCLE[led_idx]
                arm.led(color)
                print(f"  LED -> {color}")
                continue
            if k in KEY_TO_JOINT:
                joint, sign = KEY_TO_JOINT[k]
                cur = arm.get_joint_fraction(joint)
                new = max(0.0, min(1.0, cur + sign * step))
                arm.set_joint(joint, new, speed_us_per_s=speed)
                print(f"  {joint:9} -> frac={new:.2f}")
                continue
            # else ignore

        arm.led("off")
        print("LED off, all servos released.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n[error] {e}", file=sys.stderr)
        sys.exit(1)

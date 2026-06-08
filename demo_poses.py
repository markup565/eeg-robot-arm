"""
Run a small choreography of preset poses with LED status.

Sequence:
  yellow LED + go HOME
  green  LED + go READY
  cyan   LED + open / close gripper a few times
  blue   LED + go HOME
  off    LED + release all servos
"""

import time

from arm import Arm


def main() -> None:
    with Arm() as arm:
        print("starting up...")
        arm.led("yellow")
        print("  -> HOME (mid of every joint)")
        arm.go("home", speed_us_per_s=300)
        time.sleep(0.6)

        arm.led("green")
        print("  -> READY (raised)")
        arm.go("ready", speed_us_per_s=350)
        time.sleep(0.8)

        arm.led("cyan")
        print("  -> open / close gripper x3")
        for _ in range(3):
            arm.grip_open()
            time.sleep(0.4)
            arm.grip_close()
            time.sleep(0.4)

        arm.led("blue")
        print("  -> back to HOME")
        arm.go("home", speed_us_per_s=300)
        time.sleep(0.6)

        arm.led("off")
        print("done. releasing.")


if __name__ == "__main__":
    main()

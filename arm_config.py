"""
Arm configuration template for a 4-DOF servo arm driven by a PCA9685
PWM controller.

The channel map below is what worked on the reference hardware. If your
robot wires its servos to different PCA9685 channels, edit this file
after running `python identify_servos.py` to discover your own mapping.

Default channel map (reference hardware):
  ch 0  = base       (rotation around vertical)
  ch 1  = gripper    (open/close claw)
  ch 2  = elbow      (extends/folds the forearm)
  ch 3  = shoulder   (raises/lowers the upper arm)
  ch 13 = LED blue   (optional)
  ch 14 = LED red    (optional)
  ch 15 = LED green  (optional)

See docs/calibration.md for the full discovery + calibration workflow.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class JointSpec:
    name: str
    channel: int
    # pulse widths in microseconds. These get tightened by calibrate.py.
    # Defaults are intentionally narrow — better to under-reach than slam a stop.
    min_us: int = 1100
    max_us: int = 1900
    home_us: int = 1500
    invert: bool = False


ARM = {
    "base":     JointSpec(name="base",     channel=0),
    "gripper":  JointSpec(name="gripper",  channel=1),
    "elbow":    JointSpec(name="elbow",    channel=2),
    "shoulder": JointSpec(name="shoulder", channel=3),
}


RGB_LED = {
    "blue":  13,
    "red":   14,
    "green": 15,
}


def joint(name: str) -> JointSpec:
    return ARM[name]


def all_servo_channels() -> list[int]:
    return [j.channel for j in ARM.values()]


def is_led_channel(ch: int) -> bool:
    return ch in RGB_LED.values()

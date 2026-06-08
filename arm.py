"""
High-level arm controller.

Wraps:
  - CH341 USB-I2C bridge
  - PCA9685 PWM driver
  - per-joint calibration (loaded from calibration.json)
  - RGB status LED

Provides:
  - smooth, bounded joint motion (set_joint, move_to)
  - predefined poses: HOME (safe), READY (raised, ready for tasks), PARK (lowered)
  - context manager that always releases servos and turns LED off on exit

Usage:
    with Arm() as arm:
        arm.led("green")
        arm.go("home")
        arm.set_joint("base", 0.5)        # 0.0 = min, 1.0 = max
        arm.move_to(base=0.7, shoulder=0.4, elbow=0.5, gripper=0.0)
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

from ch341 import CH341, I2C_SPEED_STD_100K
from pca9685 import PCA9685
from arm_config import ARM, RGB_LED, JointSpec
from rgb_led import RgbLed


CAL_FILE = Path(__file__).parent / "calibration.json"


@dataclass
class JointState:
    spec: JointSpec
    min_us: int
    max_us: int
    pulse_us: int  # last commanded pulse

    @property
    def mid_us(self) -> int:
        return (self.min_us + self.max_us) // 2

    def clamp(self, us: int) -> int:
        return max(self.min_us, min(self.max_us, us))

    def fraction_to_us(self, f: float) -> int:
        f = max(0.0, min(1.0, f))
        return int(round(self.min_us + f * (self.max_us - self.min_us)))

    def us_to_fraction(self, us: int) -> float:
        span = self.max_us - self.min_us
        if span <= 0:
            return 0.5
        return (us - self.min_us) / span


# Predefined poses, expressed as joint fractions in [0..1].
# "home" = compact, low-stress posture for power-on/off.
# "ready" = elbow folded back, shoulder mid-up, ready for vision tasks.
POSES = {
    "home":  {"base": 0.5, "shoulder": 0.5, "elbow": 0.5, "gripper": 0.5},
    "ready": {"base": 0.5, "shoulder": 0.7, "elbow": 0.3, "gripper": 0.5},
    "park":  {"base": 0.5, "shoulder": 0.0, "elbow": 1.0, "gripper": 0.5},
    "open":  {"gripper": 1.0},
    "close": {"gripper": 0.0},
}


class Arm:
    def __init__(self, ch341_index: int = 0, address: int = 0x40, freq_hz: int = 50):
        self._bus = CH341(index=ch341_index)
        self._address = address
        self._freq = freq_hz
        self._chip: PCA9685 | None = None
        self._led: RgbLed | None = None
        self._joints: dict[str, JointState] = {}

    # ---- lifecycle ----

    def open(self) -> None:
        self._bus.open()
        self._bus.set_i2c_speed(I2C_SPEED_STD_100K)
        self._chip = PCA9685(self._bus, address=self._address, freq_hz=self._freq)
        self._chip.init()
        self._led = RgbLed(self._chip)
        self._load_calibration()
        # quietly release every channel — nothing should move yet
        for ch in range(16):
            self._chip.release(ch)

    def close(self) -> None:
        # release all servos AND turn LED off, then close USB
        if self._chip is not None:
            for ch in range(16):
                try:
                    self._chip.release(ch)
                except Exception:
                    pass
        self._bus.close()

    def __enter__(self) -> "Arm":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---- calibration ----

    def _load_calibration(self) -> None:
        if not CAL_FILE.exists():
            raise RuntimeError(f"calibration file not found: {CAL_FILE}. Run calibrate.py first.")
        cal = json.loads(CAL_FILE.read_text(encoding="utf-8"))

        for name, spec in ARM.items():
            entry = cal.get(name)
            if entry is None:
                # use the conservative defaults baked into JointSpec
                self._joints[name] = JointState(
                    spec=spec,
                    min_us=spec.min_us,
                    max_us=spec.max_us,
                    pulse_us=(spec.min_us + spec.max_us) // 2,
                )
                continue
            min_us = int(entry["min_us"])
            max_us = int(entry["max_us"])
            if min_us >= max_us:
                raise ValueError(f"calibration for '{name}' is invalid: min={min_us} max={max_us}")
            self._joints[name] = JointState(
                spec=spec,
                min_us=min_us,
                max_us=max_us,
                pulse_us=(min_us + max_us) // 2,
            )

    # ---- LED ----

    def led(self, color: str) -> None:
        if self._led is None:
            return
        self._led.set(color)

    def led_off(self) -> None:
        if self._led is not None:
            self._led.off()

    # ---- low-level joint motion ----

    def _write_pulse(self, joint_name: str, target_us: int) -> None:
        js = self._joints[joint_name]
        target_us = js.clamp(target_us)
        self._chip.set_pulse_us(js.spec.channel, target_us)
        js.pulse_us = target_us

    def smooth_to_us(self, joint_name: str, target_us: int, speed_us_per_s: float = 400.0) -> None:
        """Move one joint to target pulse smoothly. Default speed ~400 us/s."""
        js = self._joints[joint_name]
        target_us = js.clamp(target_us)
        start_us = js.pulse_us
        if target_us == start_us:
            return

        delta = abs(target_us - start_us)
        duration = max(0.05, delta / speed_us_per_s)
        # 50 Hz update rate is plenty for 50 Hz PWM servos.
        steps = max(1, int(duration * 50))
        dt = duration / steps
        for i in range(1, steps + 1):
            f = i / steps
            us = int(round(start_us + (target_us - start_us) * f))
            self._write_pulse(joint_name, us)
            time.sleep(dt)

    def set_joint(self, joint_name: str, fraction: float, speed_us_per_s: float = 400.0) -> None:
        """fraction 0..1 maps to min_us..max_us within the calibrated range."""
        js = self._joints[joint_name]
        target_us = js.fraction_to_us(fraction)
        self.smooth_to_us(joint_name, target_us, speed_us_per_s=speed_us_per_s)

    def get_joint_fraction(self, joint_name: str) -> float:
        js = self._joints[joint_name]
        return js.us_to_fraction(js.pulse_us)

    # ---- multi-joint motion ----

    def move_to(self, *, speed_us_per_s: float = 400.0, **fractions: float) -> None:
        """Move several joints in parallel toward their target fractions.

        We use the SLOWEST joint as the time budget so they all finish together.
        """
        targets: dict[str, tuple[int, int]] = {}
        max_duration = 0.0
        for name, frac in fractions.items():
            if name not in self._joints:
                raise ValueError(f"unknown joint: {name}")
            js = self._joints[name]
            start = js.pulse_us
            target = js.fraction_to_us(frac)
            targets[name] = (start, target)
            duration = abs(target - start) / speed_us_per_s
            max_duration = max(max_duration, duration)

        if max_duration <= 0:
            return

        steps = max(1, int(max_duration * 50))
        dt = max_duration / steps
        for i in range(1, steps + 1):
            f = i / steps
            for name, (start, target) in targets.items():
                us = int(round(start + (target - start) * f))
                self._write_pulse(name, us)
            time.sleep(dt)

    def go(self, pose_name: str, speed_us_per_s: float = 400.0) -> None:
        if pose_name not in POSES:
            raise ValueError(f"unknown pose '{pose_name}'. Known: {list(POSES)}")
        self.move_to(speed_us_per_s=speed_us_per_s, **POSES[pose_name])

    # ---- gripper convenience ----

    def grip_open(self, speed_us_per_s: float = 600.0) -> None:
        self.set_joint("gripper", 1.0, speed_us_per_s=speed_us_per_s)

    def grip_close(self, speed_us_per_s: float = 600.0) -> None:
        self.set_joint("gripper", 0.0, speed_us_per_s=speed_us_per_s)

    # ---- status ----

    def joint_status(self) -> dict[str, dict]:
        out = {}
        for name, js in self._joints.items():
            out[name] = {
                "channel": js.spec.channel,
                "pulse_us": js.pulse_us,
                "min_us": js.min_us,
                "max_us": js.max_us,
                "fraction": js.us_to_fraction(js.pulse_us),
            }
        return out

    def release_all(self) -> None:
        for ch in range(16):
            self._chip.release(ch)

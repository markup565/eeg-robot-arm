# Hardware

This project is **not specific to a single robot brand**. It drives any 4-servo
robotic arm whose servos are wired to an NXP **PCA9685** PWM controller that is
reachable from a host computer over I²C.

This page describes the reference hardware the author used and the requirements
your own setup needs to meet. For the practical setup steps, see
[`calibration.md`](calibration.md).

## Logical topology

```
[Host PC, Python]
     │  USB
     ▼
[USB-I²C bridge]                 ◀── any chip that exposes basic I²C R/W
     │  I²C @ 100 kHz
     ▼
[PCA9685 PWM driver, 0x40]       ◀── REQUIRED — the script writes here directly
     │  16 channels of PWM @ 50 Hz
     ▼
[4 servos + (optional) RGB LED]
```

The robot itself has **no microcontroller and no firmware** — the host computer
talks to the PCA9685 directly. This is what makes the entire stack pure Python.

## Reference hardware (what the author used)

| Component | Role | Notes |
|---|---|---|
| 4-DOF servo arm | base · shoulder · elbow · gripper | A Russian educational kit. Any equivalent 4-servo arm works. |
| WCH **CH341A** | USB → I²C bridge, parallel mode (PID `5512`) | Driven by `ch341.py` through `CH341DLLA64.DLL` |
| NXP **PCA9685** | 16-channel 12-bit PWM @ 50 Hz, I²C address `0x40` | Driven by `pca9685.py` |
| Standard hobby servos (×4) | Joints | ~600–2400 µs pulse range |
| RGB LED (3 channels) | Status indicator | Optional — code disables it gracefully if missing |
| External 5–6 V PSU | Servo power | Wired to PCA9685 V+ terminal |

## What your hardware needs

To run this code as-is your robot must satisfy:

1. **PCA9685 PWM driver** at I²C address `0x40`. (Other addresses work — edit `arm.py`.)
2. **Servos on some PCA9685 channels** — exact channel numbers don't matter,
   you discover them with `identify_servos.py` and write them into
   `arm_config.py`.
3. **PWM at 50 Hz** with pulse widths between ~600 and ~2400 µs. Standard hobby
   servos already accept this.
4. **A way to reach the PCA9685 from your computer over I²C.** The reference
   uses CH341A; any USB-I²C adapter works if you write a thin replacement for
   `ch341.py` that exposes `read(addr, n)` and `write(addr, bytes)`.
5. **External servo power** on the PCA9685 V+ rail (USB alone is not enough).

If your robot has more than 4 joints or fewer, edit the `ARM` dict in
`arm_config.py`. The EEG-to-robot mapping in `eeg_to_robot_live.py` references
joint names (`base`, `shoulder`, `elbow`, `gripper`); if you rename them or add
new ones you'll touch that file too.

## Reference channel map

What the author discovered on the reference hardware after running
`identify_servos.py`:

| PCA9685 ch | Function | Calibrated pulse range |
|:--:|---|---:|
| 0 | base (yaw) | 1000–2360 µs |
| 1 | gripper (open/close) | 640–2400 µs |
| 2 | elbow (extend/fold) | 1490–2400 µs |
| 3 | shoulder (raise/lower) | 600–1410 µs |
| 4–12 | unused | — |
| 13 | RGB LED — blue | PWM 0..4095 |
| 14 | RGB LED — red | PWM 0..4095 |
| 15 | RGB LED — green | PWM 0..4095 |

The RGB LED on channels 13/14/15 was initially mistaken for three more servos
during identification — none of them moved on sweep, of course, because they
were lighting up instead.

**Your channel map will likely differ.** Use `identify_servos.py` to find your
own.

## Driver gotcha (Windows + CH341A)

If you use a CH341A USB-I²C bridge on Windows, WCH ships two driver families:
`CH341SER` for UART/serial mode and `CH341PAR` for parallel/I²C mode. PID
`5512` is parallel mode, so only **CH341PAR** works.

- Download: <http://www.wch-ic.com/downloads/CH341PAR_EXE.html>
- After install, `C:\Windows\System32\CH341DLLA64.DLL` should be present.
- Device Manager should show `USB-EPP/I²C... CH341A` with status OK.

Installing the more common `CH341SER` leaves the device in an Error state.

## Power

Two power rails, both required for normal operation:

| Rail | Source | Connects to |
|---|---|---|
| Logic 3.3/5 V | USB from host | I²C bridge, PCA9685 logic |
| Servo power 5–6 V | **External PSU on PCA9685 V+ terminal** | servo motors |

> ⚠️ USB power alone is **not** enough for hobby servos under load. The PCA9685
> breakout has a green screw terminal labelled V+ for the servo power rail.

## High-level API

`arm.py` provides a `Arm` class with a context manager (`with Arm() as arm:`).
The context manager guarantees `release_all()` on exit, so a Ctrl-C or crash
never leaves servos energized.

```python
from arm import Arm

with Arm() as arm:
    arm.go("ready", speed_us_per_s=300)
    arm.set_joint("base", 0.7, speed_us_per_s=200)         # one joint
    arm.move_to(base=0.5, shoulder=0.6, elbow=0.4,         # parallel + synced
                gripper=0.0, speed_us_per_s=250)
```

`set_joint(name, fraction, speed_us_per_s=...)` takes a `fraction` in `0..1`,
which is mapped to microseconds via the calibrated range. `move_to(**fractions)`
moves several joints in parallel and synchronizes them so they all reach their
targets at the same instant.

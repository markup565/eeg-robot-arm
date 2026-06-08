# Calibration walkthrough

End-to-end setup for **your own** 4-DOF servo arm. Follow this once per robot;
afterwards your `arm_config.py` and `calibration.json` are saved and the EEG
demo just works.

If your hardware matches the reference exactly, you can skip everything here
and run `python eeg_to_robot_live.py --subject 7` — the shipped defaults
already work. But for any new arm, walk this path first.

> ⚠️ Servos can grind themselves to death against mechanical stops. Power the
> servos from an external 5–6 V supply (not USB) and **be ready to cut power**
> the moment you hear gear noise during the sweep steps. The calibration script
> is interactive specifically so you can stop the moment a joint hits a stop.

---

## Step 0 — Prerequisites

- Robot wired up: 4 servos to a PCA9685, external 5–6 V on V+, signal & GND
  to the controller channels.
- USB-I²C bridge connected to host. Driver installed (for the reference
  CH341A on Windows, that's `CH341PAR`, not `CH341SER` — see
  [`hardware.md`](hardware.md)).
- `pip install -r requirements.txt` already done in the project directory.

---

## Step 1 — Confirm the I²C bus is alive

```bash
python test_connect.py
```

Expected output: a list of detected I²C addresses including **`0x40`**
(default PCA9685 address). If `0x40` is missing:

- check 5 V logic power to the PCA9685 board
- check SDA / SCL aren't swapped
- check the USB-I²C bridge driver is loaded (on Windows: `USB-EPP/I²C...
  CH341A` should be visible in Device Manager)

If your PCA9685 is at a different address (some boards have address jumpers),
edit the `address=0x40` default in `arm.py`.

---

## Step 2 — Confirm the chip identity

```bash
python test_pca9685.py
```

Expected output:

```
0x40: MODE1 = 0x11  <- looks like a real device
       after init: MODE1=0x21  PRESCALE=0x79  (expect ~0x79 for 50 Hz)
       all 16 channels released (no PWM driving)
```

`MODE1 = 0x11` is the PCA9685 power-on default — that's the chip's signature.
If you get this, you can talk to the controller, and 50 Hz PWM is set up
correctly. (Some USB-I²C DLLs lie and report success on a bus error — the
`MODE1` value is the honest check.)

---

## Step 3 — Test the RGB LED (optional)

If your board has an RGB LED on three of the PCA9685 channels (channels 13/14/15
on the reference hardware):

```bash
python test_rgb.py
```

Expected: a visible color sweep through red → green → blue → yellow → cyan →
magenta → white → off. If you don't have an LED, skip this step.

---

## Step 4 — Discover which channel drives which joint

```bash
python identify_servos.py
```

This sweeps every PCA9685 channel by ±80 µs from a 1500 µs centre. Watch the
arm — note **which physical joint moves on which channel number**.

Example, from the reference hardware:

| Channel that moved | Joint that moved | Direction observed |
|:--:|---|---|
| 2 | elbow | extended / folded forearm |
| 3 | shoulder | raised / lowered upper arm |

If a channel does nothing, it might be:

1. **Truly empty** (unwired) — ignore.
2. **Tied to an LED**, not a servo — only PWM duty changes, no motion.
3. **A servo that needs a wider sweep** to overcome stiction.

For case 3, run:

```bash
python diagnose_quiet.py
```

This does a slower, wider sweep (1100–1900 µs) on channels you suspect.

After this step you should know:

- which channels drive `base`, `shoulder`, `elbow`, `gripper`
- which channels (if any) are LEDs

---

## Step 5 — Write your channel map into `arm_config.py`

Open `arm_config.py` and edit the `ARM` dict so each joint name maps to the
channel number you discovered:

```python
ARM = {
    "base":     JointSpec(name="base",     channel=0),
    "gripper":  JointSpec(name="gripper",  channel=1),
    "elbow":    JointSpec(name="elbow",    channel=2),
    "shoulder": JointSpec(name="shoulder", channel=3),
}
```

If you have an RGB LED, update `RGB_LED` likewise. If you don't, set the values
to channels that don't exist (e.g. `99`) — the code will silently skip LED
calls.

---

## Step 6 — Calibrate safe pulse-width limits, one joint at a time

```bash
python calibrate.py base
python calibrate.py shoulder
python calibrate.py elbow
python calibrate.py gripper
```

The calibrator is interactive. Keys:

| Key | Action |
|---|---|
| ↑ / ↓ | step ±10 µs |
| PgUp / PgDn | step ±50 µs |
| `n` | save current pulse as the **MIN** for this joint |
| `m` | save current pulse as the **MAX** for this joint |
| `h` | go home (1500 µs) |
| `q` | quit |

Process for each joint:

1. Start at home (1500 µs).
2. Step downward (↓ / PgDn) until **just before** the joint hits a mechanical
   stop or starts to gear-grind. Back off one step. Press `n`.
3. Press `h` to go back home.
4. Step upward (↑ / PgUp) until **just before** the upper stop. Back off one
   step. Press `m`.
5. Press `q`. The script writes the new min/max to `calibration.json`.

> ⚠️ If you hear gear noise at any point, **cut power immediately** and back
> off. Don't trust visual judgment alone for the stops — listen.

For your safety, the calibrator clamps the absolute range to 600–2400 µs and
refuses to save if `min ≥ max`.

---

## Step 7 — Verify the full motion sweep

```bash
python verify_calibration.py
```

This goes through each joint from min to max and back, slowly. If any joint
sounds stressed or stutters, jump back to Step 6 for that joint and tighten
the limit by 20–50 µs.

Once `verify_calibration.py` runs silently end-to-end, your robot is ready.

---

## Step 8 — Sanity-check with a simple choreography

```bash
python demo_poses.py
```

This runs HOME → READY → gripper × 3 → HOME with LED status colors. No EEG yet
— just confirms the high-level `Arm` API and your calibration play nicely
together.

For free-form joystick-style control:

```bash
python manual_control.py
```

(Keys: `a/d` base, `w/s` shoulder, `q/e` elbow, `z/x` gripper, SPACE = HOME,
`r` = READY, `1`–`9` = speed, `?` = full help.)

---

## Step 9 — Now run the EEG demo

```bash
python download_data.py
python eeg_to_robot_live.py --subject 7
```

The live matplotlib window opens and the arm starts moving from the recorded
brain signal. See the main [README](../README.md) for runtime options.

---

## Troubleshooting

### "No device at 0x40"
- PCA9685 not powered (5 V logic missing)
- I²C wires swapped (SDA/SCL)
- Wrong USB-I²C bridge driver

### "MODE1 != 0x11"
- Some other device responded at 0x40 — check no address conflict
- I²C bus noise — try a slower speed in `ch341.py` (`I2C_SPEED_STD_100K` is
  already conservative)

### A joint grinds during calibration
- Cut servo power immediately
- Tighten the corresponding limit by 50–100 µs and retry
- If the joint has a hard stop very close to the centre, lower `home_us` in
  `arm_config.py`

### Arm jerks violently on startup
- Some servos snap to whatever pulse the PCA9685 outputs at boot. The `Arm.open()`
  method calls `release()` on every channel before driving anything; if your
  servos still jerk, add a small motion limit in `set_joint` or move the
  external servo power switch downstream of the script start.

### Live demo runs but the arm doesn't move
- You passed `--dry-run` (which intentionally skips opening the USB)
- The calibration file is missing or its `min == max` for some joint — check
  `calibration.json`

---

When in doubt, the safest debug loop is:
1. `release_all` (servos go floppy)
2. Move the joint by hand to where you want it
3. Read `joint_status()` to see what pulse width corresponds to that position
4. Use that as your new home / limit

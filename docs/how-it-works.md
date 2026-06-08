# How it works

From a 4-second slice of raw EEG to a moving servo, in seven steps.

## 1. Read the window

Every 2 seconds, the script grabs a 4-second window of the EEG recording (50%
overlap). At 160 Hz sampling rate, that's 640 samples × 64 channels.

```python
window = data[:, i * step_n : i * step_n + win_n]   # (64, 640)
```

Only four channels are actually used: **C3, C4, Fp1, Fp2**.

## 2. Compute power in three frequency bands

For each electrode, the script runs a Hann-windowed FFT and integrates the power
spectral density across three bands of interest:

| Band | Range | What it reflects |
|---|---|---|
| **µ (mu)** | 8–13 Hz | Idle motor cortex. Drops when that region engages. |
| **α (alpha)** | 8–13 Hz | Relaxation, occipital. Same numeric range as mu, different anatomy. |
| **β (beta)** | 13–30 Hz | Alertness, active concentration. |

```python
def band_power(x, fs, lo, hi):
    spec = np.fft.rfft(x * np.hanning(len(x)))
    freqs = np.fft.rfftfreq(len(x), 1 / fs)
    psd = (np.abs(spec) ** 2) / (fs * (np.hanning(len(x)) ** 2).sum())
    return np.log10(psd[(freqs >= lo) & (freqs <= hi)].mean() + 1e-12)
```

## 3. Compute lateralization

This is the heart of the demo. The motor cortex controls the body
**contralaterally** — the left hemisphere drives the right hand and vice versa.
When a person *imagines* moving a hand, the µ rhythm over the *opposite* motor
cortex desynchronizes and drops in power. This is called **event-related
desynchronization** (ERD).

C3 sits over the left motor cortex. C4 sits over the right. So:

| Imagined movement | What drops | Lateralization sign |
|---|---|---|
| **Right hand** | µ at C3 (left cortex) | `C4 − C3 > 0` |
| **Left hand** | µ at C4 (right cortex) | `C4 − C3 < 0` |

```python
lateralization = mu_C4 - mu_C3
```

## 4. Detect frontal artifacts (blinks)

Eye-blinks produce a large, fast deflection on the frontal electrodes Fp1 and
Fp2. We average them and look at the peak amplitude in microvolts:

```python
eog_peak = max(abs((fp1 + fp2) / 2 * 1e6))
```

If `eog_peak > 220 µV` (with 8 s debounce), it triggers a gripper toggle.

## 5. Map features to joint targets

Absolute mapping through `tanh` (no accumulation). This way the arm never drifts
into a corner and stays there — every command is computed fresh from the current
signal.

```python
# base — direct from lateralization
new_base = 0.5 - tanh(lateralization * 2.5) * 0.5

# alpha and beta — relative to a running EMA baseline,
# so the arm responds to *changes* in the subject's own rhythm
alpha_baseline = ema(prev_baseline, alpha)
new_elbow = 0.5 + tanh((alpha - alpha_baseline) * 3.0) * 0.4

beta_baseline = ema(prev_baseline, beta)
new_shoulder = 0.5 + tanh((beta - beta_baseline) * 3.0) * 0.3
```

The EMA baseline is critical. The raw `log10` power values sit around –11 (the
EDF stores volts, not microvolts), so absolute mapping would clip everything to
one extreme. By tracking each subject's own running mean, we map *deviations*
into the joint range — and the arm always has somewhere to go.

## 6. Send to servos

A single `move_to()` call drives all four joints in parallel, synchronized:

```python
arm.move_to(speed_us_per_s=250, base=0.62, shoulder=0.55,
            elbow=0.40, gripper=0.0)
```

Under the hood: each fraction is converted to microseconds via the calibrated
range, then to PCA9685 PWM ticks at 50 Hz, then written over I²C through the
CH341A USB bridge.

## 7. Repeat

The window slides 2 seconds forward and the loop runs again. ~10 commands per
20 seconds of EEG. Across all three motor-imagery runs (R04 + R08 + R12) of one
subject, that's about 7 minutes of physical motion.

---

## Why does it look so "meaningful"?

Two honest reasons, neither of them magic:

1. **The recording itself was structured.** Subjects were shown left/right cues
   on a screen every ~4 seconds. The arm follows the structure of the
   *experiment*, not anyone's intent.
2. **EMA baseline + tanh smoothing** makes adjacent windows correlated.

To prove it isn't a hidden loop, run `--shuffle` and watch the dynamic range of
every joint collapse:

| Metric | Normal (S007) | `--shuffle` |
|---|---|---|
| Lateralization range | −0.41 … +0.10 | −0.16 … +0.03 |
| Base joint range | 0.38 … 0.89 | 0.47 … 0.69 |
| Alpha delta | ±0.39 | ±0.11 |

Shuffling destroys the temporal structure of the EEG. If the arm were following
a cycle, the shuffle would change nothing. It doesn't.

---

## What this demo is NOT

- **Not real-time decoding of your brain.** It's playback of a recording.
- **Not a trained classifier.** The mapping is hand-engineered physiology, not
  machine learning. (A real BCI would train a per-subject classifier from
  calibration trials.)
- **Not a mind reader.** Even with a live headband, EEG carries ~1–5 bits per
  second of useful information. You can get a handful of distinct commands out
  of it, not free-form thought.
- **Not motor-imagery-only.** The same mapping picks up real movement just as
  well as imagined movement, because the underlying cortical signal is similar.

What it *is*: a complete, honest, end-to-end pipeline from raw scalp voltage to
physical motion. Swap the EDF reader for a live headband stream and the rest of
the code keeps working unchanged.

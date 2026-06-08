# 🧠🦾 eeg-robot-arm

> **Control a 4-DOF robotic arm in real time from a real human EEG recording.**
> Brain activity → physical motion, from raw signal to servo PWM, in pure Python — end to end.

<div align="center">

<a href="https://github.com/markup565/eeg-robot-arm/blob/main/assets/demo.mp4">
  <img src="assets/demo-poster.jpg" width="300" alt="▶ Watch the demo — EEG controlling a robotic arm">
</a>

<sub>🎥 <b><a href="https://github.com/markup565/eeg-robot-arm/blob/main/assets/demo.mp4">▶ Click to play the demo</a></b></sub>

</div>

---

## 🕹️ A person from 2009 is moving a robot in 2026. How?

This arm isn't moving because of me — it's driven by the **brain of a person I've never met**. 🧠

And the recording is no accident. It was made at the **Wadsworth Center**, a New York State
research lab, back in **2009**. One hundred and nine people wore a cap with **64 electrodes**
and, on cue from a screen, imagined moving their **left or right hand**.

Why? Scientists were learning to read *movement intention* straight from the brain — so that
one day a person who can't move (someone paralyzed, say) could control a prosthesis or a
computer with **thought alone**. The recordings were released openly. I took one — and wired
it to my robotic arm. 🦾

> 💬 **Honestly, no hype:** this is **not** mind-reading — it's *playback* of a recording.
> Reading thoughts in real time from a cheap device isn't possible yet; that's the limit of
> physics. But three or four commands by sheer intention — that's **already real**. And that's
> what I'm building next.

---

## 🧬 How it works — real science, in plain words

EEG is just voltage on the scalp. Each **4-second window** is split into power across a few
frequency bands at four electrodes: **C3** and **C4** sit over the left and right motor cortex;
**Fp1 / Fp2** sit on the forehead.

- 👀 I watch two spots over the motor cortex — **C3** (left) and **C4** (right).
- 🌊 When a person imagines moving a hand, the **mu rhythm** (~8–12 Hz) **drops in the opposite
  hemisphere**. This is *event-related desynchronization* — the brain dims its background rhythm
  right where it's preparing the movement (the body is controlled *contralaterally*).
- ↔️ I measure the **difference between hemispheres** — `lateralization = power(C4) − power(C3)` —
  and it rotates the **base** of the arm left or right.
- 💪 A calm **alpha** rhythm extends the **elbow**, a focused **beta** rhythm raises the
  **shoulder**, and a sharp **blink spike** on the frontal electrodes closes the **gripper**.

Result: a physical arm dancing under a brain that hasn't existed in this room for over a decade.

> This is **playback** — the EEG was recorded in 2009, not from your brain right now. But the
> entire downstream pipeline (signal → features → command → motor) is **real-time and identical**
> to what a live BCI would use. This repo is the foundation for a live-brain version that plugs
> into a consumer EEG headband.

Full physiology and signal-processing details: [`docs/how-it-works.md`](docs/how-it-works.md).

---

## 📄 Scientific paper (the BCI2000 method everything is built on)

> Schalk G, McFarland DJ, Hinterberger T, Birbaumer N, Wolpaw JR.
> **BCI2000: A General-Purpose Brain-Computer Interface (BCI) System.**
> *IEEE Transactions on Biomedical Engineering*, 51(6):1034–1043, 2004.
> DOI: [10.1109/TBME.2004.827072](https://doi.org/10.1109/TBME.2004.827072)

- 🔗 [IEEE Xplore (official publication)](https://ieeexplore.ieee.org/document/1300799)
- 🔗 [PubMed (article record)](https://pubmed.ncbi.nlm.nih.gov/15188875/)
- 📕 [Open-access PDF](https://belsten.github.io/doc/BCI2000_A_General-Purpose_Brain-Computer.pdf)

## 💾 The dataset (what we downloaded)

**EEG Motor Movement/Imagery Dataset** (eegmmidb) on PhysioNet — 109 subjects, 64 channels @ 160 Hz:

- 🔗 [physionet.org/content/eegmmidb/1.0.0](https://physionet.org/content/eegmmidb/1.0.0/)

The dataset is **not bundled** in this repo (it's ~200 MB). `download_data.py` pulls it for you.
See [`docs/data-source.md`](docs/data-source.md) for the full attribution and license.

---

## 🚀 Quick start

```bash
pip install -r requirements.txt
python download_data.py                 # pulls the PhysioNet dataset into ./data/ (~200 MB, one time)
python eeg_to_robot_live.py --subject 7 # run the live demo (subjects 7 and 29 = strongest signal)
```

No robot connected? Run **visualization only**:

```bash
python eeg_to_robot_live.py --subject 7 --dry-run
```

A matplotlib window opens with rolling **C3/C4** traces, **band-power** bars and live **servo
positions** — the exact view shown in the demo above. The arm starts moving immediately (~7 min
per subject).

---

## 🛠️ What's in the box

| Layer | Component |
|---|---|
| **Robot** | Any 4-DOF servo arm driven by a **PCA9685** servo controller |
| **Control board** | Any board exposing a PCA9685 (16-ch 12-bit PWM @ 50 Hz, I²C `0x40`). Reference HW: WCH **CH341A** USB→I²C bridge (parallel mode, PID `5512`) |
| **Host** | Python 3.10+. Windows for the reference hardware (`CH341DLLA64.DLL` via `ctypes`); Linux/macOS via libusb is on the roadmap |
| **EEG source** | PhysioNet *EEG Motor Movement/Imagery Dataset*, 64 channels @ 160 Hz |
| **Signal stack** | MNE-Python (EDF I/O), NumPy (FFT, band power), matplotlib (live viz) |

**Not tied to a specific robot brand** — it drives any 4-servo arm on a PCA9685. If your arm
differs, run `python identify_servos.py` then edit `arm_config.py`. Full walkthrough:
[`docs/hardware.md`](docs/hardware.md) and [`docs/calibration.md`](docs/calibration.md).

No machine-learning frameworks. No cloud. **~600 lines of Python total.**

---

## ⚙️ CLI options

| Flag | Default | Description |
|---|---|---|
| `--subject N` | 7 | EEG subject (1–109; 7 and 29 have the strongest signal) |
| `--runs 4,8,12` | 4,8,12 | PhysioNet motor-imagery run numbers to concatenate |
| `--max-windows N` | 0 (all) | Limit the number of 4-second windows |
| `--dry-run` | off | Don't open USB to the robot — visualization only |
| `--no-viz` | off | Headless console only — no matplotlib window |
| `--speed F` | 250.0 | Servo motion speed in µs/sec (slow=100, normal=400) |
| `--pause F` | 0.4 | Extra seconds between commands |
| `--shuffle` | off | Verification mode: permute time samples (arm should go incoherent — proves it really uses EEG) |
| `--shuffle-seed N` | 0 | Seed for `--shuffle`; 0 = system entropy |

---

## ✅ Is this really EEG, not a hidden loop?

Use `--shuffle` to randomly permute the recording's time samples before running. The mapping is
deterministic, so a hidden cycle would still move the arm the same way. It doesn't — under
`--shuffle` the dynamic range of every joint collapses by ~2.5× and the arm hovers near center.

```bash
python eeg_to_robot_live.py --subject 7
python eeg_to_robot_live.py --subject 7 --shuffle --shuffle-seed 42
```

A/B these side by side and the difference is obvious.

---

## 🗺️ Roadmap

- [ ] **Live mode**: stream from a consumer EEG headband (OpenBCI / Neiry / Cerelog) instead of replaying a file
- [ ] Per-subject calibrated classifier (CSP+LDA or a small CNN), trained in ~10 min
- [ ] SSVEP paradigm for headbands without C3/C4 electrodes
- [ ] Linux/macOS port (replace the Windows-only CH341 DLL with libusb)

---

## 📜 License & credits

Code: **[MIT](LICENSE)** — do whatever you want, just keep the attribution.

EEG recordings come from the **PhysioNet EEG Motor Movement/Imagery Dataset** (eegmmidb),
created at the **BCI R&D Program, Wadsworth Center, New York State Department of Health** using
the [BCI2000](https://www.bci2000.org/) system. The dataset is distributed under the
[Open Data Commons Attribution License](https://physionet.org/content/eegmmidb/view-license/1.0.0/) —
you must credit PhysioNet and the BCI2000 paper if you use it.

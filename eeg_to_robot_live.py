"""
EEG -> ROBOT live demo (with on-screen visualization).

Same idea as eeg_to_robot.py, but:
  * live matplotlib panel:
      - rolling 8-second window of C3 / C4 raw signals (uV)
      - bar chart of band powers (mu_C3, mu_C4, alpha, beta)
      - bar chart of current arm joint positions (base / shoulder / elbow / gripper)
      - text panel with the latest decision and blink amplitude
  * --runs lets you stitch several PhysioNet runs together for a long demo
      (default 4,8,12 = the three motor-imagery runs of every subject -> ~7 min)
  * --subject 7 / 29 are the "strong-signal" defaults (clear motor imagery in Path B)

Run examples:
  python eeg_to_robot_live.py --subject 7                           # full ~7 min demo on real arm
  python eeg_to_robot_live.py --subject 29 --dry-run                # no arm, just visualization
  python eeg_to_robot_live.py --subject 7 --max-windows 30 --no-viz # short headless smoke test
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np

import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt

from mne.io import read_raw_edf

from arm import Arm


# ------------------------------------------------------------------
#  EEG processing  (same math as eeg_to_robot.py)
# ------------------------------------------------------------------

SFREQ = 160.0
WIN_S = 4.0
STEP_S = 2.0
VIEW_S = 8.0   # rolling raw-signal window shown on screen


def band_power(x: np.ndarray, fs: float, lo: float, hi: float) -> float:
    n = x.shape[-1]
    win = np.hanning(n)
    spec = np.fft.rfft(x * win, axis=-1)
    freqs = np.fft.rfftfreq(n, 1 / fs)
    psd = (np.abs(spec) ** 2) / (fs * (win ** 2).sum())
    mask = (freqs >= lo) & (freqs <= hi)
    return float(np.log10(psd[mask].mean() + 1e-12))


def find_channel(raw, candidates: list[str]) -> int | None:
    names = [c.lower().rstrip(".") for c in raw.ch_names]
    for cand in candidates:
        c = cand.lower().rstrip(".")
        if c in names:
            return names.index(c)
    return None


def analyze_window(window: np.ndarray, ch_idx: dict[str, int]) -> dict:
    out: dict = {}
    c3 = window[ch_idx["c3"]] if "c3" in ch_idx else None
    c4 = window[ch_idx["c4"]] if "c4" in ch_idx else None
    fp1 = window[ch_idx["fp1"]] if "fp1" in ch_idx else None
    fp2 = window[ch_idx["fp2"]] if "fp2" in ch_idx else None

    if c3 is not None and c4 is not None:
        mu_c3 = band_power(c3, SFREQ, 8, 13)
        mu_c4 = band_power(c4, SFREQ, 8, 13)
        out["mu_c3"] = mu_c3
        out["mu_c4"] = mu_c4
        out["lateralization"] = mu_c4 - mu_c3
        beta_avg = (band_power(c3, SFREQ, 13, 30) + band_power(c4, SFREQ, 13, 30)) / 2
        alpha_avg = (band_power(c3, SFREQ, 8, 13) + band_power(c4, SFREQ, 8, 13)) / 2
        out["beta"] = beta_avg
        out["alpha"] = alpha_avg

    if fp1 is not None and fp2 is not None:
        eog = (fp1 + fp2) / 2 * 1e6   # to microvolts
        out["eog_peak_uv"] = float(np.max(np.abs(eog)))

    return out


def _ema_baseline(prev_state: dict, key: str, value: float, alpha: float = 0.05) -> float:
    """Exponential moving average baseline. On first call returns the value
    itself (so the deviation = 0 and the joint stays at center). After that
    it drifts slowly so the arm always responds to *changes* in band power
    relative to the subject's own running mean."""
    base = prev_state.get(key)
    if base is None:
        base = value
    base = (1 - alpha) * base + alpha * value
    prev_state[key] = base
    return base


def features_to_targets(feat: dict, prev_state: dict, t_start: float) -> tuple[dict, str]:
    """Compute absolute target positions for every joint that has a signal.

    Returns (targets dict, human text). Targets are 0..1 fractions.
    Absolute mapping (no accumulation) + baseline-relative scaling, so
    the arm responds to *deviations* in EEG, not to absolute log-PSD values
    (which sit around -11 because the EDF stores volts, not microvolts).
    """
    targets: dict = {}
    notes: list[str] = []

    # 1) lateralization -> base position  (strongest, most direct signal)
    if "lateralization" in feat:
        lat = feat["lateralization"]
        # tanh squashes large lat values into [-1, +1], then we map to [0..1]
        # negative lat (LEFT-cortex stronger) -> imagined LEFT -> base toward 0.0
        new_base = 0.5 - float(np.tanh(lat * 2.5)) * 0.5
        targets["base"] = new_base
        if abs(lat) > 0.05:
            direction = "RIGHT" if lat > 0 else "LEFT"
            notes.append(f"lat {lat:+.2f} -> base {direction} {new_base:.2f}")
        else:
            notes.append(f"lat {lat:+.2f} -> base ctr {new_base:.2f}")

    # 2) alpha (relaxation) -> elbow.  Use deviation from running mean.
    if "alpha" in feat:
        alpha = feat["alpha"]
        baseline = _ema_baseline(prev_state, "alpha_base", alpha)
        new_elbow = 0.5 + float(np.tanh((alpha - baseline) * 3.0)) * 0.4
        new_elbow = max(0.1, min(0.9, new_elbow))
        targets["elbow"] = new_elbow
        notes.append(f"alpha d{(alpha-baseline):+.2f} -> elbow {new_elbow:.2f}")

    # 3) beta (alertness) -> shoulder.  Same idea.
    if "beta" in feat:
        beta = feat["beta"]
        baseline = _ema_baseline(prev_state, "beta_base", beta)
        new_sh = 0.5 + float(np.tanh((beta - baseline) * 3.0)) * 0.3
        new_sh = max(0.3, min(0.8, new_sh))
        targets["shoulder"] = new_sh
        notes.append(f"beta d{(beta-baseline):+.2f} -> shldr {new_sh:.2f}")

    # 4) strong blink (with 8s debounce) -> gripper TOGGLE
    last_blink_t = prev_state.get("last_blink_t", -100.0)
    eog = feat.get("eog_peak_uv", 0.0)
    if eog > 220 and t_start - last_blink_t > 8.0:
        new_grip = 0.0 if prev_state.get("gripper", 0.5) > 0.5 else 1.0
        prev_state["gripper"] = new_grip
        prev_state["last_blink_t"] = t_start
        targets["gripper"] = new_grip
        notes.append(f"BLINK {eog:.0f}uV -> gripper {'OPEN' if new_grip > 0.5 else 'CLOSE'}")

    # update tracked positions
    for k, v in targets.items():
        prev_state[k] = v

    if not targets:
        return {}, "no usable channels"

    return targets, "  |  ".join(notes)


# ------------------------------------------------------------------
#  Live visualization
# ------------------------------------------------------------------

class LiveViz:
    def __init__(self, view_s: float = VIEW_S):
        plt.ion()
        self.fig = plt.figure(figsize=(13, 8))
        try:
            self.fig.canvas.manager.set_window_title("EEG -> ROBOT live")
        except Exception:
            pass

        gs = self.fig.add_gridspec(3, 2, height_ratios=[2.5, 2.0, 0.7])

        # --- raw EEG ---
        self.ax_eeg = self.fig.add_subplot(gs[0, :])
        self.ax_eeg.set_title("Raw EEG (rolling 8 s)   --   C3 (left motor cortex, blue)   vs   C4 (right motor cortex, red)")
        self.ax_eeg.set_xlabel("time, s")
        self.ax_eeg.set_ylabel("amplitude, uV")
        self.ax_eeg.grid(True, alpha=0.3)
        self.line_c3, = self.ax_eeg.plot([], [], color="#1f77b4", lw=1.0, label="C3")
        self.line_c4, = self.ax_eeg.plot([], [], color="#d62728", lw=1.0, label="C4")
        self.ax_eeg.legend(loc="upper right")

        # --- band powers ---
        self.ax_bands = self.fig.add_subplot(gs[1, 0])
        self.ax_bands.set_title("Band powers (log10 PSD)")
        self.bands_x = ["mu_C3", "mu_C4", "alpha", "beta"]
        self.bars_bands = self.ax_bands.bar(
            self.bands_x, [0.0] * len(self.bands_x),
            color=["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e"],
        )
        self.ax_bands.set_ylim(-2.0, 2.0)
        self.ax_bands.axhline(0, color="k", lw=0.5)
        self.ax_bands.grid(True, axis="y", alpha=0.3)

        # --- arm joints ---
        self.ax_arm = self.fig.add_subplot(gs[1, 1])
        self.ax_arm.set_title("Arm joint positions (0..1)")
        self.joints_x = ["base", "shoulder", "elbow", "gripper"]
        self.bars_arm = self.ax_arm.barh(
            self.joints_x, [0.5] * len(self.joints_x),
            color=["#9467bd", "#8c564b", "#e377c2", "#7f7f7f"],
        )
        self.ax_arm.set_xlim(0, 1)
        self.ax_arm.invert_yaxis()
        self.ax_arm.grid(True, axis="x", alpha=0.3)

        # --- text panel ---
        self.ax_text = self.fig.add_subplot(gs[2, :])
        self.ax_text.axis("off")
        self.txt = self.ax_text.text(
            0.01, 0.5, "starting...", fontsize=11, family="monospace",
            verticalalignment="center",
        )

        self.fig.tight_layout()

        self.view_n = int(view_s * SFREQ)
        self.buf_c3: deque[float] = deque(maxlen=self.view_n)
        self.buf_c4: deque[float] = deque(maxlen=self.view_n)
        self.t_end_buf = 0.0

        plt.show(block=False)
        try:
            self.fig.canvas.draw_idle()
            self.fig.canvas.flush_events()
        except Exception:
            pass

    def push_signal(self, c3_chunk: np.ndarray, c4_chunk: np.ndarray, t_end_of_chunk: float) -> None:
        self.buf_c3.extend((c3_chunk * 1e6).tolist())
        self.buf_c4.extend((c4_chunk * 1e6).tolist())
        self.t_end_buf = t_end_of_chunk

    def update(self, feat: dict, state: dict, decision_text: str, header_text: str) -> None:
        if len(self.buf_c3) > 0:
            n = len(self.buf_c3)
            t_left = max(0.0, self.t_end_buf - n / SFREQ)
            t = np.linspace(t_left, self.t_end_buf, n)
            c3v = list(self.buf_c3)
            c4v = list(self.buf_c4)
            self.line_c3.set_data(t, c3v)
            self.line_c4.set_data(t, c4v)
            self.ax_eeg.set_xlim(t[0], t[-1] if t[-1] > t[0] else t[0] + 1.0)
            ymax = max(20.0, max(abs(min(c3v)), abs(max(c3v)),
                                 abs(min(c4v)), abs(max(c4v))) * 1.1)
            self.ax_eeg.set_ylim(-ymax, ymax)

        vals = [feat.get("mu_c3", 0.0), feat.get("mu_c4", 0.0),
                feat.get("alpha", 0.0), feat.get("beta", 0.0)]
        for bar, v in zip(self.bars_bands, vals):
            bar.set_height(v)

        for bar, name in zip(self.bars_arm, self.joints_x):
            bar.set_width(state.get(name, 0.5))

        eog = feat.get("eog_peak_uv", 0.0)
        full = (
            f"{header_text}\n"
            f"{decision_text}\n"
            f"blink_peak: {eog:5.0f} uV   (>200 uV = gripper toggle)"
        )
        self.txt.set_text(full)

        try:
            self.fig.canvas.draw_idle()
            self.fig.canvas.flush_events()
        except Exception:
            pass

    def close(self) -> None:
        try:
            plt.close(self.fig)
        except Exception:
            pass


# ------------------------------------------------------------------
#  Main
# ------------------------------------------------------------------

def find_edf(subject: int, run: int) -> Path:
    """Look for the EDF file under ./data/ (run download_data.py to fetch it)."""
    base = Path(__file__).resolve().parent / "data"
    matches = list(base.rglob(f"S{subject:03d}R{run:02d}.edf"))
    if not matches:
        raise FileNotFoundError(
            f"S{subject:03d}R{run:02d}.edf not found under {base}.\n"
            f"Run `python download_data.py` first to fetch the PhysioNet dataset."
        )
    return matches[0]


def load_subject(subject: int, runs: list[int]):
    parts = []
    raw0 = None
    for r in runs:
        path = find_edf(subject, r)
        print(f"  loading {path.name}")
        raw = read_raw_edf(str(path), preload=True, verbose="WARNING")
        if raw0 is None:
            raw0 = raw
        parts.append(raw.get_data())
    data = np.concatenate(parts, axis=1)
    return raw0, data


def parse_runs(s: str) -> list[int]:
    return [int(x) for x in s.split(",") if x.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--subject", type=int, default=7,
                    help="EEG subject (7 / 29 = strong motor imagery in Path B)")
    ap.add_argument("--runs", type=parse_runs, default=[4, 8, 12],
                    help="comma-separated list of motor-imagery runs (default: 4,8,12)")
    ap.add_argument("--max-windows", type=int, default=0,
                    help="0 = process every window in the loaded data")
    ap.add_argument("--dry-run", action="store_true",
                    help="just print decisions, do not move the arm")
    ap.add_argument("--no-viz", action="store_true",
                    help="disable live matplotlib visualization")
    ap.add_argument("--speed", type=float, default=250.0,
                    help="us/sec for arm movements (slow=100, normal=400)")
    ap.add_argument("--pause", type=float, default=0.4,
                    help="extra seconds to sleep between commands")
    ap.add_argument("--shuffle", action="store_true",
                    help="VERIFICATION MODE: randomly permute time samples before running. "
                         "If the arm motion still looks meaningful with --shuffle, there is a bug. "
                         "If it looks chaotic and uncoordinated, the EEG mapping is real.")
    ap.add_argument("--shuffle-seed", type=int, default=0,
                    help="seed for --shuffle (0 = use system entropy)")
    args = ap.parse_args()

    print(f"Subject S{args.subject:03d}, runs {args.runs}")
    raw, data = load_subject(args.subject, args.runs)
    n_total = data.shape[1]
    total_s = n_total / SFREQ
    print(f"  {len(raw.ch_names)} channels, {total_s:.1f}s total ({total_s/60:.2f} min)")

    if args.shuffle:
        rng = np.random.default_rng(None if args.shuffle_seed == 0 else args.shuffle_seed)
        perm = rng.permutation(data.shape[1])
        data = data[:, perm]
        print(f"  *** SHUFFLE MODE: time samples randomly permuted (seed={args.shuffle_seed}) ***")
        print(f"  *** if motion still looks meaningful -- there's a bug in the code     ***")

    ch_idx: dict[str, int] = {}
    for label, alts in {
        "c3":  ["C3", "C3.."],
        "c4":  ["C4", "C4.."],
        "fp1": ["Fp1", "Fp1."],
        "fp2": ["Fp2", "Fp2."],
    }.items():
        i = find_channel(raw, alts)
        if i is not None:
            ch_idx[label] = i
            print(f"  using {label} -> ch {i} ({raw.ch_names[i]})")

    win_n = int(WIN_S * SFREQ)
    step_n = int(STEP_S * SFREQ)
    n_windows_avail = (n_total - win_n) // step_n + 1
    n_windows = n_windows_avail if args.max_windows <= 0 else min(args.max_windows, n_windows_avail)
    est_min = n_windows * (STEP_S + args.pause) / 60
    print(f"\nWill process {n_windows} windows of {WIN_S}s (step {STEP_S}s)")
    print(f"Estimated wall-clock duration: ~{est_min:.1f} min\n")

    arm = None
    if not args.dry_run:
        print("Opening arm v1...")
        arm = Arm()
        arm.open()
        print("  going to neutral READY pose...")
        arm.go("ready", speed_us_per_s=args.speed)
        time.sleep(0.5)
    else:
        print("[dry-run] arm NOT opened -- only printing decisions / drawing viz")

    viz = None
    if not args.no_viz:
        try:
            viz = LiveViz()
            print("[viz] live window opened\n")
        except Exception as e:
            print(f"[warn] could not start visualization: {e}")
            viz = None

    state: dict = {"base": 0.5, "shoulder": 0.5, "elbow": 0.5, "gripper": 0.5}

    print("=" * 72)
    print("EEG -> ROBOT mapping legend:")
    print("  C4_mu - C3_mu > +0.05  (imagined RIGHT)  -> base rotates RIGHT")
    print("  C3_mu - C4_mu > +0.05  (imagined LEFT)   -> base rotates LEFT")
    print("  alpha (relaxation)                       -> elbow extends")
    print("  blink Fp1/Fp2 > 200 uV                   -> gripper toggle")
    print("=" * 72 + "\n")

    try:
        for i in range(n_windows):
            t_start = i * step_n / SFREQ
            t_end = t_start + WIN_S
            window = data[:, i * step_n: i * step_n + win_n]

            feat = analyze_window(window, ch_idx)
            targets, text = features_to_targets(feat, state, t_start)

            print(f"[{i+1:3d}/{n_windows}] t={t_start:6.1f}s..{t_end:6.1f}s  -> {text}", flush=True)

            if arm is not None and targets:
                arm.move_to(speed_us_per_s=args.speed, **targets)

            if viz is not None and "c3" in ch_idx and "c4" in ch_idx:
                chunk_start = i * step_n
                chunk_end = chunk_start + step_n
                viz.push_signal(
                    data[ch_idx["c3"], chunk_start:chunk_end],
                    data[ch_idx["c4"], chunk_start:chunk_end],
                    (i + 1) * STEP_S,
                )
            if viz is not None:
                header = f"S{args.subject:03d}  window {i+1}/{n_windows}  t={t_start:.1f}-{t_end:.1f}s"
                viz.update(feat, state, text, header)

            time.sleep(args.pause)

    except KeyboardInterrupt:
        print("\n[interrupted]")
    finally:
        if arm is not None:
            print("\nReleasing servos...")
            arm.go("home", speed_us_per_s=args.speed)
            time.sleep(0.5)
            arm.close()
            print("Done.")
        if viz is not None:
            viz.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n[error] {e}", file=sys.stderr)
        sys.exit(1)

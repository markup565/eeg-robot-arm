"""
Download the PhysioNet EEG Motor Movement/Imagery Dataset into ./data/.

By default fetches 30 subjects, runs 4/8/12 (left vs right hand motor imagery).
About 200 MB. Skips files that already exist.

Subjects 7 and 29 give the cleanest motor-imagery signal — recommended for demos.

Usage:
    python download_data.py                  # default: subjects 1..30, runs 4,8,12
    python download_data.py --subjects 7 29  # only the strong-signal subjects
    python download_data.py --subjects 1     # one subject for a quick test

Dataset: PhysioNet eegmmidb v1.0.0
Citation: Schalk G et al. IEEE TBME 51(6):1034-1043, 2004.
License: Open Data Commons Attribution.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mne.datasets import eegbci


DATA_DIR = Path(__file__).resolve().parent / "data"
MOTOR_IMAGERY_RUNS = [4, 8, 12]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--subjects", type=int, nargs="+", default=list(range(1, 31)),
        help="Subject numbers to download (1..109 available). Default: 1..30",
    )
    ap.add_argument(
        "--runs", type=int, nargs="+", default=MOTOR_IMAGERY_RUNS,
        help="Run numbers (4/8/12 = motor imagery). Default: 4 8 12",
    )
    args = ap.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {len(args.subjects)} subjects, runs {args.runs}")
    print(f"Target: {DATA_DIR}")
    print()

    for subj in args.subjects:
        print(f"  S{subj:03d} ...", end=" ", flush=True)
        files = eegbci.load_data(
            subjects=subj,
            runs=args.runs,
            path=str(DATA_DIR),
            update_path=False,
            verbose="WARNING",
        )
        print(f"{len(files)} files")

    print("\nDone. Now try:")
    print("    python eeg_to_robot_live.py --subject 7")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[interrupted]")
        sys.exit(1)

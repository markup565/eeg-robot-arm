# Data source

This project uses the **EEG Motor Movement/Imagery Dataset** (eegmmidb) from
PhysioNet, version 1.0.0.

## Dataset specifics

| Property | Value |
|---|---|
| Subjects | 109 healthy volunteers |
| Channels | 64 electrodes (international 10-10 system) |
| Sampling rate | 160 Hz |
| Resolution | 24-bit |
| File format | EDF+ |
| Total size | ~2.7 GB (full set), ~200 MB for the 30-subject subset used here |
| Runs per subject | 14 (we use the three motor-imagery runs: R04, R08, R12) |
| Recording software | [BCI2000](https://www.bci2000.org/) |
| Published | 2009 |

The runs used here (R04, R08, R12) all follow the same paradigm: a subject sits
in front of a screen, and a cue arrow appears on the left or right every
~4 seconds. They imagine opening and closing the corresponding hand (or actually
do it, in other runs).

## Who created it

The data was recorded by **Gerwin Schalk and colleagues** at the
**BCI R&D Program, Wadsworth Center, New York State Department of Health**
in Albany, New York. The Wadsworth Center is a public-health laboratory of
New York State; it is not a university.

Other contributors named on the dataset page include W.A. Sarnacki (data
collection), Aditya Joshi (compilation), Dennis J. McFarland, and Jonathan R.
Wolpaw — the latter being one of the pioneers of non-invasive BCI research.

## Citations (required by the license)

If you use this data in a paper, blog post, demo, or video, you must cite
**both** the BCI2000 paper and PhysioNet itself.

```
Schalk G, McFarland DJ, Hinterberger T, Birbaumer N, Wolpaw JR.
BCI2000: A General-Purpose Brain-Computer Interface (BCI) System.
IEEE Transactions on Biomedical Engineering 51(6):1034–1043, 2004.
doi:10.1109/TBME.2004.827072
```

```
Goldberger AL, Amaral LAN, Glass L, Hausdorff JM, Ivanov PCh, Mark RG,
Mietus JE, Moody GB, Peng C-K, Stanley HE.
PhysioBank, PhysioToolkit, and PhysioNet: Components of a New Research Resource
for Complex Physiologic Signals.
Circulation 101(23):e215–e220, 2000.
```

## License

The dataset is distributed under the
[Open Data Commons Attribution License (ODC-By) v1.0](https://physionet.org/content/eegmmidb/view-license/1.0.0/).

You can use, share, and adapt the data freely, including for commercial purposes,
as long as you provide attribution. See the license page for exact terms.

## Why these subjects

Not every brain produces a clean motor-imagery signal. The phenomenon called
**BCI illiteracy** describes the ~28% of healthy people whose EEG does not show
clear cortical lateralization during imagined movement. This is empirically
established and not fixable by software.

Across our 30-subject pool, we measured classification accuracy (CSP + LDA,
5-fold CV) per subject and found that **subjects S007 and S029** had the
cleanest signal — they sit well above 85% accuracy on the "left vs. right hand
imagery" task, vs. ~50% (chance level) for the weakest subjects.

These are the recommended defaults in `eeg_to_robot_live.py`:

```bash
python eeg_to_robot_live.py --subject 7
python eeg_to_robot_live.py --subject 29
```

## How to download

The dataset is fetched programmatically via MNE-Python's `eegbci.load_data()`,
which knows the PhysioNet URL layout. See [`../download_data.py`](../download_data.py).

## Links

- [Dataset page on PhysioNet](https://physionet.org/content/eegmmidb/1.0.0/)
- [BCI2000 paper (IEEE Xplore)](https://ieeexplore.ieee.org/document/1300799/)
- [BCI2000 paper (open PDF mirror)](https://belsten.github.io/doc/BCI2000_A_General-Purpose_Brain-Computer.pdf)
- [BCI2000 software](https://www.bci2000.org/)
- [Wadsworth Center](https://www.wadsworth.org/)
- [MNE-Python eegbci helper](https://mne.tools/stable/generated/mne.datasets.eegbci.load_data.html)

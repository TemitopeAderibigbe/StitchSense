# StitchSense

**Detecting risky lifting posture with a sensorized high-visibility vest.** CS 4605, Georgia Tech, Fall 2026.

StitchSense classifies each lift as **safe (squat)** or **risky (stoop)** from the tilt of the wearer's upper back. Phones running [Sensor Logger](https://apps.apple.com/us/app/sensor-logger/id1531582925) act as the vest's sensors.

| Folder | What it is |
|---|---|
| [`analysis/`](analysis/) | Jupyter notebooks. Part 1: the threshold rule. Part 2: the activity classifier. They go from raw phone recordings to every result and figure. |
| [`live_demo/`](live_demo/) | Real-time demo. The phone streams to a laptop, which shows SAFE or RISKY after each lift, plus the classifier's current activity. |
| [`docs/recording_protocol.md`](docs/recording_protocol.md) | How to record and label new activity data. |
| [`docs/figures/`](docs/figures/) | Key figures used below. |

## Results so far

Four people, 43 scored lifts (21 squats, 22 stoops), labeled from the scripted lift order and checked against video.

- **43 / 43** lifts classified correctly with a single rule on the upper-back phone.
- **43 / 43** in a leave-one-subject-out (LOSO) check: the threshold is chosen from three people and tested on the fourth.
- Squats bend at most **44°** past each person's standing angle and stoops at least **60°**. The cutoff, **50°**, sits in the middle of that gap.

![Bend above standing for every lift, four people](docs/figures/fig4_across_people.png)

## Part 2: activity classifier (in progress)

Feedback from our TA and mentor: two activities make the task too easy. We're expanding to classify **continuous activity**, closer to how a worker actually moves: `standing`, `walking`, `squat_lift`, `stoop_lift`, and (exploratory) `bend_no_lift`. A single angle cutoff can't separate these, so [`analysis/activity_classifier.ipynb`](analysis/activity_classifier.ipynb) trains a random forest on 2-second windows of tilt, acceleration and rotation, evaluated with LOSO against the part 1 rule as a baseline.

Status with the current data (11/5 trials plus one walking sample from Chamon, recorded through the live demo on 12/3):
- Upper-back random forest: **43 / 43** lifts correct (LOSO). On standing, squat and stoop, the threshold rule is just as good, because those three are easy to separate.
- Walking is now in the model, so the live demo recognizes it. It can't be validated yet: with only one person's walking, LOSO has no other walking to learn from. More people walking, plus bending without lifting, are next ([protocol](docs/recording_protocol.md)).
- The live demo runs the exported model alongside the rule. A live session can be added as training data with `live_demo/log_to_csv.py`.

## Method

1. **Tilt angle.** From each orientation sample, θ = arccos(2(q<sub>y</sub>q<sub>z</sub> + q<sub>w</sub>q<sub>x</sub>)), the angle between the phone's long axis and vertical. We don't use the app's pitch angle, which is unreliable with the phone upright (gimbal lock).
2. **Standing angle θ₀.** Each person's upright angle, the median θ at the moments between lifts. In the live demo, it is first set by a 3-second Calibrate.
3. **Lifts.** Peaks in θ with at least 10° prominence that rise at least 15° above θ₀.
4. **Decision.** Bend Δθ = peak − θ₀. If **Δθ ≥ 50°**, the lift is **risky (stoop)**. Otherwise it is **safe (squat)**.

![Method](docs/figures/fig2_method_formulas.png)
![Decision logic](docs/figures/fig5_decision_logic.png)

## Quick start

Both parts need only Python 3.8+. On Windows use `py`; on Mac use `python3`.

**Analysis notebook:** see [`analysis/README.md`](analysis/README.md).
```
cd analysis
py -m pip install -r requirements.txt
```
Then open `StitchSense_analysis.ipynb` in VS Code (Jupyter extension) and click **Run All**. The saved notebook already shows all its outputs, so you can also read it directly on GitHub.

**Live demo:** see [`live_demo/README.md`](live_demo/README.md). No installs needed.
```
cd live_demo
py live_demo.py                                                   # dashboard at http://localhost:8000
py replay_phone.py sample_trial --calibrate-at 51 --start 45      # rehearse with a recorded trial
```
For a live run, point Sensor Logger's HTTP Push at the URL `live_demo.py` prints, with the phone and laptop on the same hotspot.

![Live dashboard](docs/figures/live_dashboard.png)

## Data

`analysis/data/<person>/<position>/Orientation.csv` holds raw Sensor Logger exports (about 100 Hz) from three phone positions: upper back, lower back and front of pelvis. The pilot (10/24) has the upper back only. Morgan's lower-back phone stopped logging during her trial. Trial videos are kept out of this repo.

## Limitations

- The activity classifier has walking from only one person, and no bending without lifting yet.

- Four people so far. At the edges the margins are a few degrees, so more participants will show whether 50° holds.
- In the recorded trials a teammate held the back phones in place by hand. Testing in the loose vest is next.
- Lift windows and labels are set by hand per trial.
- A deep bag put-down is a real stoop, so it is flagged risky. Put-downs are excluded from the accuracy numbers.

## Team

Rachel McBride, Chamon Easley, Temitope Aderibigbe, Morgan Collins. Mentor: Ishita Datta. TA: Rossy Dang.

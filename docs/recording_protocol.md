# Recording protocol: activity data (walking, lifting, bending)

Used for the activity classifier (`analysis/activity_classifier.ipynb`). One continuous recording per person, about 3 minutes.

## Setup (once)

- **Phones:** three, in the same spots as before: upper back (between the shoulder blades), lower back, and front of the pelvis. Portrait, screen facing out, top of the phone toward the head. Tape or vest-mount them so nobody has to hold them.
- **Sensor Logger:** turn on **Orientation, Accelerometer and Gyroscope** (Gravity too, as a backup), at about 100 Hz. Turn **auto-lock off** on every phone.
- **Video:** one side-view camera, landscape, the whole body in frame, started **before** the phones so the sync rotations are on video.
- **Load:** the same bag for everyone. Write down its rough weight.
- **Space:** about 5 m of clear floor to walk, with the bag at one end.

## Script per person

Leave about 2 s standing upright between steps, and between reps. Clear pauses make labeling much easier.

| # | Do this | Label |
|---|---|---|
| 1 | Start all phones and the video. **Stand still 5 s.** | `calibrate` (and `standing`) |
| 2 | 3 quick body rotations (sync), then stand 3 s | not labeled |
| 3 | Walk to the bag (~5 m), stop, stand 2 s | `walking`, then `standing` |
| 4 | **5 squat lifts**, the same way as the 11/5 trials | `squat_lift` |
| 5 | Walk away and back (~5 m each way), stand 2 s | `walking`, `standing` |
| 6 | **5 stoop lifts** | `stoop_lift` |
| 7 | Walk away and back, stand 2 s | `walking`, `standing` |
| 8 | *(optional)* **5 bends without lifting**: bend as if to pick something up, touch the floor, stand back up | `bend_no_lift` |
| 9 | Stand still 3 s, stop the phones, then the video | `standing` |

If time allows, do the whole script twice per person. More people beats more reps per person, because the evaluation leaves one person out at a time.

## After recording

1. Export each phone and unzip it. Copy `Orientation.csv`, `Accelerometer.csv` and `Gyroscope.csv` into `analysis/data/<name>/upper/`, `lower/` and `pelvis/`.
2. Note any problems (a phone stopped, a botched rep) on the log sheet. Don't delete anything.
3. **Labels:** create `analysis/labels/<name>.csv`:
   ```
   start_s,end_s,activity
   3.0,7.5,calibrate
   3.0,7.5,standing
   21.2,27.8,walking
   ...
   ```
   Times are seconds on the **upper-back phone's** clock (its `seconds_elapsed` column). Use the video to find what happened, and `plot_labels('<name>')` in the notebook to line each range up with the tilt and acceleration. For lifts, cover just the bend itself (from leaving upright to back upright). Leave unclear moments unlabeled.
4. Add the recording to `RECORDINGS` in the notebook (for example `'rachel_1205': 'rachel'`) and click **Run All**.

## Quick alternative: record through the live demo

For upper-back-only data (for example a walking sample), just run the live demo while the person does the activities. Every push is saved to `live_log_<date>_<time>.jsonl`. Convert it with:
```
py live_demo/log_to_csv.py live_demo/live_log_<date>_<time>.jsonl analysis/data/<recording>/upper
```
Then label it as in step 3. Note the times of each activity while recording: that's much easier than working them out afterward.

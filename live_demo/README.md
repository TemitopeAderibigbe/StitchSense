# StitchSense live demo

The upper-back phone streams to a laptop over Wi-Fi. The laptop classifies each lift as it happens and shows SAFE or RISKY in a browser.
You only need Python 3.8 or newer on the laptop. Nothing else to install.

It runs two classifiers side by side:
- **Threshold rule:** bend past standing ≥ 55° = risky. This is the main SAFE/RISKY verdict. (It was 50°; raised on 12/3 after Temmy's squats bent about 50° past standing. See step 7b of the classifier notebook.)
- **Activity classifier:** the random forest from `analysis/activity_classifier.ipynb`, saved in `model/activity_model.json`. It shows the current activity and its own call for every lift. It runs in plain Python (`features.py`), so there's still nothing to install. Use `--no-model` to turn it off.

**Windows:** type `py` instead of `python3` in every command below (for example `py live_demo.py`).
**Mac:** use `python3` as written.

## 1. Rehearse on the laptop alone (no phone needed)

```
python3 live_demo.py
```
Open http://localhost:8000 in a browser. In a second terminal:
```
python3 replay_phone.py sample_trial --calibrate-at 51 --start 45
```
That replays Temmy's 11/5 trial in real time. It should end with 5 safe squats, then the bag put-down and 6 stoops all flagged risky, with the classifier column agreeing.

## 2. Same network

The phone and the laptop must be on the same Wi-Fi. Campus Wi-Fi (eduroam) often blocks devices from talking to each other, so use a **phone hotspot** and connect both the laptop and the upper-back phone to it. The streaming phone can be the hotspot itself.

## 3. Start the laptop side

```
python3 live_demo.py
```
It prints a line like `Phone push URL:  http://172.20.10.3:8000/data`.

- **Mac:** click **Allow** if the system asks about incoming connections.
- **Windows:** when the Windows Defender Firewall pop-up appears, tick **both** Private and Public networks and click **Allow access**. Windows often treats a phone hotspot as a Public network, so allowing Private alone would quietly block the phone. If you dismissed the pop-up, go to Settings → Network & internet → your hotspot connection → set **Network profile type** to **Private**, then restart the script.

## 4. Set up Sensor Logger on the upper-back phone

- Settings (gear icon) → **Data Streaming** → turn on **HTTP Push**, and paste the push URL from step 3.
  (If your version labels it differently, look for "HTTP Push" or "Push URL".)
- In the sensor list, make sure **Orientation**, **Accelerometer** and **Gyroscope** are on. The rule only needs orientation (gravity works as a backup), but the activity classifier needs all three. The bottom panel shows which sensors arrive.
- Press record. Data streams while the phone is recording.

The bottom panel of the dashboard shows which phones it is hearing from and which sensors arrive. If it says "waiting for phone data", check the network and the URL.

## 5. Running the demo

1. Put the vest on with the phone in place.
2. Have the person stand still, press **Calibrate**, and wait 3 seconds. If the status shows "calibration not steady", do it again.
3. Do the lifts. Leave a short pause (about 1 second upright) between lifts.
4. Optional: press **Sound** to get a high beep on risky lifts.

**Only turn on HTTP Push on the upper-back phone.** If several phones stream, the dashboard follows the first one that sends tilt data (it switches only if that phone goes quiet for 3 s), which might not be the upper back.
To lock onto one phone, run `py live_demo.py --device <deviceId>` with the id shown in the dashboard's bottom panel. The upper-back iPhone 15 from the 11/5 trials is `a6ab44fa-d177-4db9-9ad8-77e2c0910f57`.

Every push is also saved to `live_log_<date>.jsonl`, so a live run can still be analyzed later. `py log_to_csv.py <log> <folder>` turns a log into Sensor Logger-style CSVs for the analysis notebook.

## The rule (same as the offline analysis)

- theta = upper-back tilt from vertical = arccos(2(qy·qz + qw·qx)), or arccos(−gy/|g|) from gravity
- theta0 = standing angle: set by Calibrate, then kept up to date as the median of the last 5 upright moments between lifts
- A lift is a peak at least 10° above the valleys around it and at least 15° above theta0
- rise = peak − theta0. If rise ≥ 55°, the lift is RISKY (stoop). Otherwise it is SAFE (squat)

Each lift appears about one batch (around 1 s) after you start standing back up.

## The activity classifier

- Every 0.5 s, the last 2 s of upper-back data becomes 16 features (tilt, tilt above standing, tilt speed, acceleration and rotation statistics: see `features.py`) and goes through the random forest.
- The "Current activity" panel shows the majority of the last 3 windows, with the forest's confidence for each activity: standing, walking, squat lift, stoop lift, twisting.
- While the classifier says twisting or walking, the rule doesn't update its standing angle from those low points, because they aren't upright standing. Without this, a twist right before a lift could make the lift look deeper than it was.
- For each lift, the windows centered on the bend vote. A lift-type majority gives SAFE or RISKY. Otherwise the cell shows what the model thought it was instead (for example, "standing").
- It needs a calibration first, because the tilt-above-standing features use θ₀ from the Calibrate button.
- To use a newly trained model, rerun `analysis/activity_classifier.ipynb`. It overwrites `model/activity_model.json`. Restart `live_demo.py` to load it.

# StitchSense live demo

The upper-back phone streams to a laptop over Wi-Fi. The laptop classifies each lift as it happens and shows SAFE or RISKY in a browser.
You only need Python 3.8 or newer on the laptop. Nothing else to install.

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
That replays Temmy's 11/5 trial in real time. It should end with 5 safe squats, then the bag put-down and 6 stoops all flagged risky.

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
- In the sensor list, make sure **Orientation** is on. Gravity also works as a backup.
- Press record. Data streams while the phone is recording.

The bottom panel of the dashboard shows which phones it is hearing from and which sensors arrive. If it says "waiting for phone data", check the network and the URL.

## 5. Running the demo

1. Put the vest on with the phone in place.
2. Have the person stand still, press **Calibrate**, and wait 3 seconds. If the status shows "calibration not steady", do it again.
3. Do the lifts. Leave a short pause (about 1 second upright) between lifts.
4. Optional: press **Sound** to get a high beep on risky lifts.

**Only turn on HTTP Push on the upper-back phone.** If several phones stream, the dashboard follows the first one that sends tilt data (it switches only if that phone goes quiet for 3 s), which might not be the upper back.
To lock onto one phone, run `py live_demo.py --device <deviceId>` with the id shown in the dashboard's bottom panel. The upper-back iPhone 15 from the 11/5 trials is `a6ab44fa-d177-4db9-9ad8-77e2c0910f57`.

Every push is also saved to `live_log_<date>.jsonl`, so a live run can still be analyzed later.

## The rule (same as the offline analysis)

- theta = upper-back tilt from vertical = arccos(2(qy·qz + qw·qx)), or arccos(−gy/|g|) from gravity
- theta0 = standing angle: set by Calibrate, then kept up to date as the median of the last 5 upright moments between lifts
- A lift is a peak at least 10° above the valleys around it and at least 15° above theta0
- rise = peak − theta0. If rise ≥ 50°, the lift is RISKY (stoop). Otherwise it is SAFE (squat)

Each lift appears about one batch (around 1 s) after you start standing back up.

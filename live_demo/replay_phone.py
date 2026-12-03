#!/usr/bin/env python3
"""
Pretend to be the phone: replay a recorded Sensor Logger export into live_demo.py.
Lets you rehearse the demo and test the laptop side with no phone.

  python3 replay_phone.py <export folder with Orientation.csv> --calibrate-at 52 --speed 1
  (run live_demo.py first, and open http://localhost:8000)

Sends orientation, plus Accelerometer.csv and Gyroscope.csv when the folder has them
(the activity classifier needs all three, like the real phone sends).
"""
import argparse, csv, json, os, time, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument('folder', help='Sensor Logger export folder (contains Orientation.csv)')
ap.add_argument('--url', default='http://localhost:8000')
ap.add_argument('--speed', type=float, default=1.0, help='1 = real time, 5 = five times faster')
ap.add_argument('--batch', type=float, default=1.0, help='seconds of data per push (the phone default is about 1 s)')
ap.add_argument('--calibrate-at', type=float, default=None, help='recording second to press Calibrate at (person standing still)')
ap.add_argument('--device-id', default='replay-upper-back', help='pretend phone id')
ap.add_argument('--start', type=float, default=0.0)
ap.add_argument('--end', type=float, default=1e9)
a = ap.parse_args()

SENSORS = [('Orientation.csv', 'orientation', ('qw', 'qx', 'qy', 'qz', 'roll', 'pitch', 'yaw')),
           ('Accelerometer.csv', 'accelerometer', ('x', 'y', 'z')),
           ('Gyroscope.csv', 'gyroscope', ('x', 'y', 'z'))]

items = []   # (seconds_elapsed, payload item) for every sensor, merged in time order
for fname, name, keys in SENSORS:
    path = os.path.join(a.folder, fname)
    if not os.path.exists(path):
        if name == 'orientation':
            raise SystemExit(f'{path} not found')
        print(f'no {fname}: sending without {name}')
        continue
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            t = float(r['seconds_elapsed'])
            if a.start <= t <= a.end:
                items.append((t, {'name': name, 'time': int(r['time']), 'values': {k: float(r[k]) for k in keys}}))
items.sort(key=lambda x: x[0])


def post(path, obj):
    req = urllib.request.Request(a.url + path, data=json.dumps(obj).encode(), headers={'Content-Type': 'application/json'})
    return urllib.request.urlopen(req, timeout=5).read()


msg_id, i, calibrated = 0, 0, a.calibrate_at is None
while i < len(items):
    t_batch = items[i][0]
    batch = []
    while i < len(items) and items[i][0] < t_batch + a.batch:
        batch.append(items[i][1])
        i += 1
    post('/data', {'messageId': msg_id, 'sessionId': 'replay', 'deviceId': a.device_id, 'payload': batch})
    msg_id += 1
    if not calibrated and t_batch + a.batch >= a.calibrate_at:
        post('/calibrate', {}); calibrated = True
        print(f'pressed Calibrate at {t_batch + a.batch:.0f} s')
    time.sleep(a.batch / a.speed)
print('replay finished')

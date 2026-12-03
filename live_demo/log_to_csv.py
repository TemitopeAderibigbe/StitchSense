#!/usr/bin/env python3
"""
Turn a live-demo log (live_log_<date>_<time>.jsonl) back into Sensor Logger-style CSV files,
so a live session can be added to the analysis like any other recording.

  py log_to_csv.py live_log_20261203_170820.jsonl ../analysis/data/chamon_1203/upper

Writes Orientation.csv, Accelerometer.csv and Gyroscope.csv. seconds_elapsed counts from the
first orientation sample, matching how the notebook lines recordings up.
If the log has more than one phone, pick one with --device (the ids are listed when you run it).
"""
import argparse, csv, json, os
from collections import Counter

SPEC = {'orientation': ('Orientation.csv', ['qz', 'qy', 'qx', 'qw', 'roll', 'pitch', 'yaw']),
        'accelerometer': ('Accelerometer.csv', ['z', 'y', 'x']),
        'gyroscope': ('Gyroscope.csv', ['z', 'y', 'x'])}

ap = argparse.ArgumentParser()
ap.add_argument('log', help='live_log_*.jsonl written by live_demo.py')
ap.add_argument('out', help='folder to write the CSV files into')
ap.add_argument('--device', help='deviceId to keep (default: the phone with the most data)')
a = ap.parse_args()

msgs = []
with open(a.log, encoding='utf-8') as f:
    for line in f:
        line = line.strip()
        if line:
            msgs.append(json.loads(line))

counts = Counter(m.get('deviceId') for m in msgs)
print('phones in log:', ', '.join(f'{d} ({n} pushes)' for d, n in counts.items()))
device = a.device or counts.most_common(1)[0][0]
print('using', device)

rows = {name: {} for name in SPEC}
for m in msgs:
    if m.get('deviceId') != device:
        continue
    for item in m.get('payload', []):
        name = str(item.get('name', '')).lower()
        if name in rows:
            rows[name][int(item['time'])] = item['values']   # keyed by time: drops duplicates

if not rows['orientation']:
    raise SystemExit('no orientation data for that phone')
t0 = min(rows['orientation'])
os.makedirs(a.out, exist_ok=True)
for name, (fname, keys) in SPEC.items():
    with open(os.path.join(a.out, fname), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['time', 'seconds_elapsed'] + keys)
        for t in sorted(rows[name]):
            v = rows[name][t]
            w.writerow([t, (t - t0) / 1e9] + [v.get(k, '') for k in keys])
    print(f'{fname}: {len(rows[name])} samples')

times = sorted(rows['orientation'])
gaps = [(round((times[k] - t0) / 1e9, 1), round((times[k + 1] - times[k]) / 1e9, 1))
        for k in range(len(times) - 1) if times[k + 1] - times[k] > 0.5e9]
print(f'length {(times[-1] - t0) / 1e9:.1f} s' + (f'; gaps (start s, length s): {gaps}' if gaps else '; no gaps'))

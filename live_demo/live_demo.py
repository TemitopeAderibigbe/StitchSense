#!/usr/bin/env python3
"""
StitchSense live demo: classify lifts in real time from Sensor Logger's HTTP Push.

  python3 live_demo.py              # then open http://localhost:8000 on the laptop
  Phone (Sensor Logger) push URL:   http://<laptop-ip>:8000/data

No installs needed: Python 3.8+ standard library only.

How it decides (same rule as our offline analysis):
  theta(t)  = tilt of the phone's long axis from vertical
              from orientation:  arccos( 2*(qy*qz + qw*qx) )
              or from gravity:   arccos( -gy / |g| )
  theta0    = person's standing angle: median of 3 s standing still after "Calibrate",
              then kept up to date as the median of the last 5 upright moments between lifts
  a lift    = a peak that rises >= 10 deg above the valleys around it (prominence)
              and >= 15 deg above theta0
  rise      = peak - theta0
  rise >= 55 deg  -> RISKY (stoop)   else  -> SAFE (squat)

Activity classifier (optional, on by default when model/activity_model.json exists):
  every 0.5 s the last 2 s of upper-back data (tilt, acceleration, rotation) is turned into
  the same features used in analysis/activity_classifier.ipynb and classified by the exported
  random forest (plain Python, see features.py). The dashboard shows the current activity and,
  for every lift, the model's call next to the threshold rule's call.
"""
import argparse, json, math, os, socket, statistics, sys, threading, time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import features as F   # shared with the analysis notebook

THRESHOLD = 55.0    # deg above standing -> risky (was 50; raised 12/3, see analysis/activity_classifier.ipynb step 7b)
MIN_RISE = 15.0     # deg above standing to count as a lift at all
PROMINENCE = 10.0   # deg the angle must drop after a peak (and rise after a valley)
CALIB_SECONDS = 3.0
CALIB_MAX_SPREAD = 10.0   # deg: if the angle moves more than this while calibrating, warn
SWITCH_AFTER_SILENT_S = 3.0  # follow another phone if the current one sends no tilt data for this long
WINDOW_SECONDS = 20.0
MODEL_BUFFER_S = 8.0      # seconds of tilt/acc/gyro kept for the classifier
LIFT_LABELS = {'stoop_lift': 'RISKY', 'squat_lift': 'SAFE'}


# ---------------------------------------------------------------- the math
tilt_from_quaternion = F.tilt_from_quaternion   # arccos( 2*(qy*qz + qw*qx) )
tilt_from_gravity = F.tilt_from_gravity         # arccos( -gy / |g| )


class LiftDetector:
    """Online peak detector with hysteresis (equivalent to a 10-degree prominence)."""
    def __init__(self, threshold=THRESHOLD, min_rise=MIN_RISE, prominence=PROMINENCE):
        self.threshold, self.min_rise, self.prom = threshold, min_rise, prominence
        self.theta0 = None           # current standing angle used for decisions
        self.calib = None            # standing angle from the 3 s calibration
        self.valleys = []            # upright moments between lifts
        self.freeze_baseline = False # set while the classifier says twisting/walking: dips then aren't standing
        self.reset_tracking()
        self.lifts = []

    def reset_tracking(self):
        self.looking_for_peak = True
        self.ext_val = -1e9          # running max (when looking for a peak) or min (for a valley)
        self.ext_t = None

    def set_baseline(self, theta0):
        self.theta0 = self.calib = theta0
        self.valleys = []
        self.reset_tracking()

    def _update_baseline(self, valley):
        # After calibrating, keep theta0 honest: median of the last 5 upright moments between lifts
        # (the same definition the offline analysis uses). Falls back to the calibration value.
        # While the person is twisting or walking, low points aren't upright standing, so skip them.
        if self.freeze_baseline:
            return
        self.valleys.append(valley)
        recent = self.valleys[-5:]
        if len(recent) >= 2:
            self.theta0 = statistics.median(recent)

    def update(self, t, theta):
        """Feed one sample. Returns a lift dict when a lift is confirmed, else None."""
        if self.theta0 is None:
            return None
        if self.looking_for_peak:
            if theta > self.ext_val:
                self.ext_val, self.ext_t = theta, t
            elif theta < self.ext_val - self.prom:          # dropped 10 deg from the max: peak confirmed
                peak, peak_t = self.ext_val, self.ext_t
                self.looking_for_peak, self.ext_val, self.ext_t = False, theta, t
                rise = peak - self.theta0
                if rise >= self.min_rise:
                    lift = {'n': len(self.lifts) + 1, 'time': peak_t, 'peak': round(peak, 1),
                            'rise': round(rise, 1),
                            'label': 'RISKY' if rise >= self.threshold else 'SAFE'}
                    self.lifts.append(lift)
                    return lift
        else:
            if theta < self.ext_val:
                self.ext_val, self.ext_t = theta, t
            elif theta > self.ext_val + self.prom:          # rose 10 deg from the min: valley confirmed
                self._update_baseline(self.ext_val)
                self.looking_for_peak, self.ext_val, self.ext_t = True, theta, t
        return None


# ---------------------------------------------------------------- shared state
class State:
    def __init__(self, device=None, log_path=None, model=None):
        self.lock = threading.Lock()
        self.model = model               # features.ForestModel or None
        self._reset_model_buffers()
        self.det = LiftDetector()
        self.device = device             # deviceId being classified
        self.pinned = device is not None # True when chosen with --device
        self.devices = {}                # deviceId -> {'last_seen', 'source', 'n'}
        self.samples = []                # (t, theta) for the chosen device, last WINDOW_SECONDS
        self.calib_until = None
        self.calib_vals = []
        self.calib_warning = None
        self.last_payload_names = []
        self.t_first = None
        self.log = open(log_path, 'a') if log_path else None

    def ingest(self, body):
        msg = json.loads(body)
        if self.log:
            self.log.write(json.dumps(msg) + '\n'); self.log.flush()
        dev = str(msg.get('deviceId', 'unknown'))
        items = msg.get('payload', [])
        with self.lock:
            self.last_payload_names = sorted({str(i.get('name')) for i in items})
            now = time.time()
            info = self.devices.setdefault(dev, {'n': 0, 'source': None, 'last_seen': 0, 'last_data': 0})
            info['last_seen'] = now
            orient = [i for i in items if str(i.get('name', '')).lower() == 'orientation']
            grav = [i for i in items if str(i.get('name', '')).lower() == 'gravity']
            pts = []
            if orient:
                info['source'] = 'orientation'
                for i in orient:
                    v = i['values']
                    pts.append((float(i['time']) / 1e9, tilt_from_quaternion(v['qw'], v['qx'], v['qy'], v['qz'])))
            elif grav:
                info['source'] = 'gravity'
                for i in grav:
                    v = i['values']
                    pts.append((float(i['time']) / 1e9, tilt_from_gravity(v['x'], v['y'], v['z'])))
            pts.sort()
            acc = sorted((float(i['time']) / 1e9, F.magnitude(i['values']['x'], i['values']['y'], i['values']['z']))
                         for i in items if str(i.get('name', '')).lower() == 'accelerometer')
            gyr_items = sorted((i for i in items if str(i.get('name', '')).lower() == 'gyroscope'), key=lambda i: float(i['time']))
            gyr = [(float(i['time']) / 1e9, F.magnitude(i['values']['x'], i['values']['y'], i['values']['z'])) for i in gyr_items]
            # twist: rotation about the vertical axis needs the orientation at the same moment
            quats = {int(i['time']): i['values'] for i in orient}
            last_q = orient[-1]['values'] if orient else None
            twist = []
            for i in gyr_items:
                q = quats.get(int(i['time']), last_q)
                if q is not None:
                    v = i['values']
                    twist.append((float(i['time']) / 1e9,
                                  F.vertical_rotation(q['qw'], q['qx'], q['qy'], q['qz'], v['x'], v['y'], v['z'])))
            info['n'] += len(pts)
            if pts:
                info['last_data'] = now
            # Which phone to classify: the pinned one (--device), otherwise follow a phone that is
            # actually sending tilt data, and switch only if the current one has gone quiet for 3 s.
            if not self.pinned and pts and dev != self.device:
                cur = self.devices.get(self.device)
                if cur is None or now - cur.get('last_data', 0) > SWITCH_AFTER_SILENT_S:
                    self.device = dev
                    self.samples, self.t_first = [], None
                    self.det, self.calib_until, self.calib_warning = LiftDetector(), None, None
                    self._reset_model_buffers()
            if dev != self.device:
                return
            for t, th in pts:
                if self.t_first is None:
                    self.t_first = t
                self.samples.append((t, th))
                if self.calib_until is not None:
                    if t <= self.calib_until:
                        self.calib_vals.append(th)
                    else:
                        if self.calib_vals:
                            self.det.set_baseline(statistics.median(self.calib_vals))
                            spread = max(self.calib_vals) - min(self.calib_vals)
                            self.calib_warning = (f'calibration not steady (moved {spread:.0f} deg): '
                                                  'stand still and press Calibrate again') if spread > CALIB_MAX_SPREAD else None
                        self.calib_until = None
                self.det.freeze_baseline = self.activity in ('twisting', 'walking')
                lift = self.det.update(t, th)
                if lift:
                    lift['t_rel'] = round(lift['time'] - self.t_first, 1)
            if self.samples:
                cut = self.samples[-1][0] - WINDOW_SECONDS
                while self.samples and self.samples[0][0] < cut:
                    self.samples.pop(0)
            if self.model is not None:
                self._add_model_data(pts, acc, gyr, twist)
                self._classify_windows()

    # ------------------------------------------------------------ activity classifier
    def _reset_model_buffers(self):
        self.buf = {'tilt': ([], []), 'acc': ([], []), 'gyro': ([], []), 'twist': ([], [])}   # (times, values)
        self.next_end = None             # end time of the next window to classify
        self.preds = []                  # (window end, activity, probabilities)
        self.activity = None

    def _add_model_data(self, pts, acc, gyr, twist):
        for key, new in (('tilt', pts), ('acc', acc), ('gyro', gyr), ('twist', twist)):
            ts, vs = self.buf[key]
            for t, v in new:
                if not ts or t > ts[-1]:
                    ts.append(t); vs.append(v)
            cut = ts[-1] - MODEL_BUFFER_S if ts else 0
            k = 0
            while k < len(ts) and ts[k] < cut:
                k += 1
            del ts[:k]; del vs[:k]

    def _classify_windows(self):
        if self.det.calib is None or self.calib_until is not None:
            return                                   # the model needs a calibrated standing angle
        ends = [self.buf[k][0][-1] for k in self.buf if self.buf[k][0]]
        if len(ends) < 4:
            return                                   # needs orientation, accelerometer and gyroscope
        latest = min(ends)
        if self.next_end is None:
            self.next_end = latest
        while self.next_end <= latest:
            (tt, tv), (at, av), (gt, gv), (wt, wv) = (self.buf['tilt'], self.buf['acc'],
                                                      self.buf['gyro'], self.buf['twist'])
            f = F.window_features(tt, tv, at, av, gt, gv, wt, wv, self.next_end, self.det.calib)
            if f is not None:
                label, probs = self.model.predict(f)
                self.preds.append((self.next_end, label, probs))
                del self.preds[:-60]
                recent = [p[1] for p in self.preds[-3:]]
                self.activity = Counter(recent).most_common(1)[0][0]   # majority of the last 3 windows
            self.next_end += F.STEP_S
        # the model's call for each lift: vote of the windows centred on the bend
        for lift in self.det.lifts:
            if 'model' in lift or latest < lift['time'] + 1.0:
                continue
            votes = [lab for end, lab, _ in self.preds
                     if lift['time'] - 1.5 <= end - F.WINDOW_S / 2 <= lift['time'] + 1.0]
            lift_votes = [v for v in votes if v in LIFT_LABELS]
            if lift_votes:
                call = Counter(lift_votes).most_common(1)[0][0]
                lift['model'], lift['model_label'] = LIFT_LABELS[call], call
            else:
                lift['model'] = 'NOT A LIFT' if votes else 'NO DATA'
                lift['model_label'] = Counter(votes).most_common(1)[0][0] if votes else None

    def calibrate(self):
        with self.lock:
            now = self.samples[-1][0] if self.samples else None
            if now is None:
                return False
            self.calib_until = now + CALIB_SECONDS
            self.calib_vals = []
            self.det = LiftDetector()       # fresh run: clears the lift list
            self.preds, self.next_end, self.activity = [], None, None
            return True

    def snapshot(self):
        with self.lock:
            st = 'waiting for phone data'
            if self.samples:
                st = 'calibrating: stand still' if self.calib_until is not None else (
                     'press Calibrate' if self.det.theta0 is None else (self.calib_warning or 'ready'))
            stride = max(1, len(self.samples) // 400)
            return {
                'status': st, 'theta0': self.det.theta0, 'threshold': THRESHOLD, 'min_rise': MIN_RISE,
                'theta': self.samples[-1][1] if self.samples else None,
                'samples': [(round(t - self.samples[-1][0], 2), round(v, 1)) for t, v in self.samples[::stride]],
                'lifts': self.det.lifts[-30:],
                'device': self.device,
                'devices': {k: {'source': v['source'], 'n': v['n'], 'age_s': round(time.time() - v['last_seen'], 1)}
                            for k, v in self.devices.items()},
                'payload_names': self.last_payload_names,
                'model': None if self.model is None else {
                    'classes': self.model.classes,
                    'activity': self.activity,
                    'probs': dict(zip(self.model.classes, [round(p, 3) for p in self.preds[-1][2]])) if self.preds else {},
                    'waiting_for': None if self.det.calib is not None else 'calibration',
                    'sensors': {k: bool(v[0]) for k, v in self.buf.items()},
                },
            }


# ---------------------------------------------------------------- web server
PAGE = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dashboard.html'), encoding='utf-8').read()

def make_handler(state):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass
        def _send(self, code, body, ctype='application/json'):
            b = body.encode() if isinstance(body, str) else body
            self.send_response(code); self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if self.path in ('/', '/index.html'):
                self._send(200, PAGE, 'text/html; charset=utf-8')
            elif self.path.startswith('/state'):
                self._send(200, json.dumps(state.snapshot()))
            else:
                self._send(404, '{}')
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get('Content-Length', 0) or 0))
            if self.path.startswith('/data'):
                try:
                    state.ingest(body); self._send(200, '{"ok":true}')
                except Exception as e:
                    print('bad payload:', e); self._send(400, json.dumps({'error': str(e)}))
            elif self.path.startswith('/calibrate'):
                self._send(200, json.dumps({'ok': state.calibrate()}))
            elif self.path.startswith('/device'):
                with state.lock:
                    state.device = json.loads(body or b'{}').get('device') or None
                    state.samples = []
                self._send(200, '{"ok":true}')
            else:
                self._send(404, '{}')
    return H


def local_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('10.255.255.255', 1)); ips.add(s.getsockname()[0]); s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(i for i in ips if not i.startswith('127.'))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8000)
    ap.add_argument('--device', help='deviceId of the upper-back phone (default: first phone that pushes)')
    ap.add_argument('--log', default=time.strftime('live_log_%Y%m%d_%H%M%S.jsonl'), help='raw payload log file')
    ap.add_argument('--model', default=os.path.join(HERE, 'model', 'activity_model.json'),
                    help='activity model exported by analysis/activity_classifier.ipynb')
    ap.add_argument('--no-model', action='store_true', help='threshold rule only')
    a = ap.parse_args()
    model = None
    if not a.no_model and os.path.exists(a.model):
        model = F.ForestModel.load(a.model)
        print(f'Activity model loaded: {", ".join(model.classes)}')
    elif not a.no_model:
        print(f'No activity model at {a.model}: running the threshold rule only')
    state = State(device=a.device, log_path=a.log, model=model)
    srv = ThreadingHTTPServer(('0.0.0.0', a.port), make_handler(state))
    print(f'Dashboard:  http://localhost:{a.port}')
    for ip in local_ips() or ['<your-laptop-ip>']:
        print(f'Phone push URL:  http://{ip}:{a.port}/data')
    print(f'Raw data is also saved to {a.log}.  Ctrl+C to stop.')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\nstopped')

"""
StitchSense activity features and model, shared by the analysis notebook and the live demo.

Python standard library only, so the live demo still needs no installs.

A *window* is the last WINDOW_S seconds of one phone's data. For each window we compute a
small set of numbers (features) from three sensors:

  tilt   angle of the phone's long axis from vertical (deg), from orientation or gravity
  acc    user acceleration magnitude (gravity removed), from the accelerometer
  gyro   rotation speed magnitude, from the gyroscope
  twist  rotation about the vertical axis (gyroscope turned into the world frame with the
         orientation), i.e. turning or twisting the torso left and right

The classifier (a random forest trained in analysis/activity_classifier.ipynb) is saved as
JSON and evaluated here with plain Python, so the live demo can use it without scikit-learn.
"""
import json
import math
from bisect import bisect_left

WINDOW_S = 2.0   # seconds of data per window
STEP_S = 0.5     # a new window every STEP_S seconds

FEATURE_NAMES = [
    'tilt_mean', 'tilt_std', 'tilt_min', 'tilt_max', 'tilt_range',
    'rise_max', 'rise_mean',             # tilt above the person's standing angle (theta0)
    'tilt_speed_mean', 'tilt_speed_max',  # how fast the tilt changes (deg/s)
    'acc_mean', 'acc_std', 'acc_max', 'acc_cross_rate',  # cross_rate: mean crossings per s (steps)
    'gyro_mean', 'gyro_std', 'gyro_max',
    'twist_rate_mean', 'twist_rate_max',  # rotation about the vertical axis (deg/s)
    'twist_swing',                        # how far the heading swings within the window (deg)
]


# ---------------------------------------------------------------- angles
def tilt_from_quaternion(qw, qx, qy, qz):
    uz = 2.0 * (qy * qz + qw * qx)
    return math.degrees(math.acos(max(-1.0, min(1.0, uz))))


def tilt_from_gravity(gx, gy, gz):
    n = math.sqrt(gx * gx + gy * gy + gz * gz) or 1.0
    return math.degrees(math.acos(max(-1.0, min(1.0, -gy / n))))


def vertical_rotation(qw, qx, qy, qz, gx, gy, gz):
    """Rotation rate about the world's vertical axis (rad/s): the phone's gyroscope reading
    (device frame) rotated into the world frame with the orientation quaternion. Positive and
    negative mean turning one way or the other."""
    return (2.0 * (qx * qz - qw * qy) * gx + 2.0 * (qy * qz + qw * qx) * gy
            + (1.0 - 2.0 * (qx * qx + qy * qy)) * gz)


# ---------------------------------------------------------------- small stats helpers
def _mean(v):
    return sum(v) / len(v)


def _std(v):
    m = _mean(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))


def _slice(times, values, t0, t1):
    """values whose time is in [t0, t1). times must be sorted."""
    i, j = bisect_left(times, t0), bisect_left(times, t1)
    return times[i:j], values[i:j]


def window_features(tilt_t, tilt_v, acc_t, acc_mag, gyro_t, gyro_mag, twist_t, twist_v, t_end, theta0,
                    window_s=WINDOW_S, min_samples=20):
    """Features for the window [t_end - window_s, t_end) of ONE phone.

    tilt_t/tilt_v, acc_t/acc_mag, gyro_t/gyro_mag: sorted times (s) and values.
    twist_t/twist_v: vertical rotation rate (rad/s, from vertical_rotation).
    theta0: the person's standing tilt (from calibration).
    Returns a list in FEATURE_NAMES order, or None if any sensor has too little data.
    """
    t0 = t_end - window_s
    tt, tv = _slice(tilt_t, tilt_v, t0, t_end)
    _, av = _slice(acc_t, acc_mag, t0, t_end)
    _, gv = _slice(gyro_t, gyro_mag, t0, t_end)
    wt, wv = _slice(twist_t, twist_v, t0, t_end)
    if len(tv) < min_samples or len(av) < min_samples or len(gv) < min_samples or len(wv) < min_samples:
        return None
    # heading: add up the vertical rotation over the window; a twist swings it back and forth
    heading, h = [0.0], 0.0
    for k in range(1, len(wv)):
        h += wv[k] * (wt[k] - wt[k - 1])
        heading.append(h)
    rates = [abs(math.degrees(r)) for r in wv]
    speeds = []
    for k in range(1, len(tv)):
        dt = tt[k] - tt[k - 1]
        if dt > 0:
            speeds.append(abs(tv[k] - tv[k - 1]) / dt)
    # smooth the speed a little (phone jitter makes single-sample speeds noisy)
    if len(speeds) >= 5:
        speeds = [_mean(speeds[k:k + 5]) for k in range(len(speeds) - 4)]
    am = _mean(av)
    crossings = sum(1 for k in range(1, len(av)) if (av[k - 1] - am) * (av[k] - am) < 0)
    tmin, tmax, tmean = min(tv), max(tv), _mean(tv)
    return [
        tmean, _std(tv), tmin, tmax, tmax - tmin,
        tmax - theta0, tmean - theta0,
        _mean(speeds) if speeds else 0.0, max(speeds) if speeds else 0.0,
        am, _std(av), max(av), crossings / window_s,
        _mean(gv), _std(gv), max(gv),
        _mean(rates), max(rates), math.degrees(max(heading) - min(heading)),
    ]


def magnitude(x, y, z):
    return math.sqrt(x * x + y * y + z * z)


# ---------------------------------------------------------------- model (random forest as JSON)
class ForestModel:
    """A scikit-learn random forest exported to JSON, evaluated in plain Python."""

    def __init__(self, data):
        self.classes = data['classes']
        self.feature_names = data['feature_names']
        self.positions = data['positions']          # e.g. ['upper']
        self.trees = data['trees']
        self.meta = data.get('meta', {})

    @classmethod
    def load(cls, path):
        with open(path, encoding='utf-8') as f:
            return cls(json.load(f))

    def predict_proba(self, x):
        total = [0.0] * len(self.classes)
        for tree in self.trees:
            node = 0
            left, right, feat, thr, value = tree['left'], tree['right'], tree['feature'], tree['threshold'], tree['value']
            while left[node] != -1:
                node = left[node] if x[feat[node]] <= thr[node] else right[node]
            for k, p in enumerate(value[node]):
                total[k] += p
        n = len(self.trees)
        return [p / n for p in total]

    def predict(self, x):
        p = self.predict_proba(x)
        k = max(range(len(p)), key=p.__getitem__)
        return self.classes[k], p


def export_forest(rf, classes, feature_names, positions, meta=None):
    """Turn a fitted sklearn RandomForestClassifier into a JSON-able dict for ForestModel."""
    trees = []
    for est in rf.estimators_:
        t = est.tree_
        value = []
        for row in t.value[:, 0, :]:
            s = float(row.sum()) or 1.0
            value.append([round(float(v) / s, 6) for v in row])
        trees.append({'left': t.children_left.tolist(), 'right': t.children_right.tolist(),
                      'feature': t.feature.tolist(), 'threshold': [round(float(v), 6) for v in t.threshold],
                      'value': value})
    return {'classes': list(classes), 'feature_names': list(feature_names), 'positions': list(positions),
            'window_s': WINDOW_S, 'step_s': STEP_S, 'trees': trees, 'meta': meta or {}}

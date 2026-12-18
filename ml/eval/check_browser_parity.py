"""Python-browser numeric parity check (Jira SB-84).

Feeds identical numeric landmark/mask sequences to the Python training code and to the
browser modules, and compares the results value by value:

    Python:     temporary .npz -> train_baseline.load_clip -> clip_features
                -> handover.model_scores
    JavaScript: frontend/scripts/parity-runner.mjs -> features.js extractFeatures
                -> inference.js predict (and captureSession.js for the capture limits)

Run from the repository root:

    python ml/eval/check_browser_parity.py                         # fabricated model
    python ml/eval/check_browser_parity.py --handover <private>    # SB-83 model + vectors
    python ml/eval/check_browser_parity.py --handover <private> --npz-dir <private>

Without --handover the model is fabricated (fixed seed), so anyone can run the check.
--handover checks both SHA-256 values first and then uses the SB-83 runtime model and
its nine parity vectors. --npz-dir also runs real SB-50 landmark files read-only and
prints aggregates only. Nothing is written unless --out is given; --out refuses paths
inside the repository that are not gitignored.

Exit code: 0 every required case passed, 1 a mismatch or a failed side, 2 a setup
problem (no node, wrong checksum, refused path, PARITY_FEATURES_MODULE set).

Same-video / different-extractor comparisons belong to SB-76, not to this check.
Tolerances and their reasons: docs/frontend/SB-84_Python_Browser_Parity.md.
"""

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "ml" / "train"))
import handover as ho  # noqa: E402
import train_baseline as tb  # noqa: E402

RUNNER = REPO / "frontend" / "scripts" / "parity-runner.mjs"
FEATURES_JS = REPO / "frontend" / "src" / "recognition" / "features.js"
INFERENCE_JS = REPO / "frontend" / "src" / "recognition" / "inference.js"
TRAIN_PY = REPO / "ml" / "train" / "train_baseline.py"
MODULE_ENV = "PARITY_FEATURES_MODULE"
MODEL_FILE = "runtime-model-sb64-all365-v1.json"
VECTORS_FILE = "parity-vectors-sb64-all365-v1.json"
MODEL_SHA256 = "75e769786b3b853e3259b6e2ba7800cb6803f2bbb484970005a5a7f39e2bff19"
VECTORS_SHA256 = "f0ac2b92ba7c52ab5cdec74c4d90c86a773af303abd38632b72dd0ff0128343f"

# Tolerances, fixed before the measurements (reasons in the SB-84 record).
FEAT_ATOL = 1e-6        # features: |js - py| <= FEAT_ATOL + FEAT_RTOL * |py|  (SB-73 rule)
FEAT_RTOL = 1e-6
LR_ATOL = 1e-9          # LR on identical vectors (SB-83 / SB-74)
LR_SUM_RTOL = 1e-12     # ... plus LR_SUM_RTOL * sum_j |coef_kj * scaled_j| for very large vectors
CHAIN_INFORMATIVE = 1e-2  # chain score bound B above this tests nothing useful

SEED = 84
RANDOM_CLIPS = 320
BATCH = 40
FEATURES = tb.TIME_STEPS * tb.FRAME_FEATURES
BLOCKS = (("arm", 0, 12), ("left_hand", 12, 54), ("right_hand", 54, 96),
          ("left_flag", 96, 97), ("right_flag", 97, 98))
MIN_FRAMES, MAX_FRAMES = 8, 240  # captureSession.js, used only to build the J cases

ACCEPT, REJECT, NONFINITE = "accept", "reject", "nonfinite"
BOTH = (ACCEPT, ACCEPT)


class SetupError(Exception):
    """Missing tool, wrong checksum, refused path: exit code 2."""


class RunnerError(Exception):
    """The JavaScript side crashed or answered incompletely: a failure, never a pass."""


# ----------------------------------------------------------------------------- helpers
def git_blob(path):
    """Git blob hash with CRLF normalised to LF (a core.autocrlf checkout gives the committed hash)."""
    data = Path(path).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def git(*args):
    try:
        r = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True,
                           encoding="utf-8", check=False)
    except FileNotFoundError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def encode(values):
    """float32/float64 array -> JSON list; non-finite values become string markers."""
    arr = np.asarray(values)
    out = arr.astype(np.float64).ravel().tolist()  # float32 -> float64 is exact
    if not np.isfinite(arr).all():
        out = [v if math.isfinite(v) else ("NaN" if math.isnan(v) else ("Infinity" if v > 0 else "-Infinity"))
               for v in out]
    return out


def js_frames(kp, mask, extra=False, face=False):
    """Same float32 numbers as the .npz, in the runner's transport format."""
    T = kp.shape[0]
    pose = kp[:, tb.POSE_SLICE].reshape(T, 33, 4)
    left = kp[:, tb.LEFT_HAND_SLICE].reshape(T, 21, 3)
    right = kp[:, tb.RIGHT_HAND_SLICE].reshape(T, 21, 3)
    if not extra:
        pose, left, right = pose[:, :, :2], left[:, :, :2], right[:, :, :2]
    frames = []
    for t in range(T):
        f = {"pose": encode(pose[t]) if mask[t, 0] else None,
             "left": encode(left[t]) if mask[t, 2] else None,
             "right": encode(right[t]) if mask[t, 3] else None}
        if face and mask[t, 1]:
            f["face"] = encode(kp[t, 132:1536])
        frames.append(f)
    return frames


def locate(index):
    step, j = divmod(int(index), tb.FRAME_FEATURES)
    for name, lo, hi in BLOCKS:
        if lo <= j < hi:
            return step, name, j - lo
    raise AssertionError(index)


def fill_gaps_present(col):
    """True if this raw mask column has an interior gap of 1-5 frames (interpolated by both sides)."""
    idx = np.flatnonzero(col)
    gaps = np.diff(idx) - 1
    return bool(((gaps > 0) & (gaps <= tb.MAX_INTERP_GAP)).any())


# ----------------------------------------------------------------------------- model
def fabricated_model(seed=SEED):
    """A fabricated, untrained model in the runtime schema (so validateModel accepts it)."""
    rng = np.random.default_rng(seed)
    return {
        "schema": ho.RUNTIME_SCHEMA, "model_version": "sb64-all365-v1",
        "note": "FABRICATED for the SB-84 parity check; not a trained model",
        "classes": list(ho.CLASSES), "labels": [ho.LABELS[c] for c in ho.CLASSES],
        "feature_count": FEATURES,
        "scaler_mean": rng.normal(0.0, 0.3, FEATURES).tolist(),
        "scaler_scale": rng.uniform(0.3, 2.0, FEATURES).tolist(),
        "coef": rng.normal(0.0, 0.02, (3, FEATURES)).tolist(),
        "intercept": rng.normal(0.0, 0.5, 3).tolist(),
    }


def load_handover(folder):
    folder = Path(folder)
    model_path, vectors_path = folder / MODEL_FILE, folder / VECTORS_FILE
    for path, expected in ((model_path, MODEL_SHA256), (vectors_path, VECTORS_SHA256)):
        if not path.is_file():
            raise SetupError(f"{path.name} not found in the --handover folder")
        if sha256_file(path) != expected:
            raise SetupError(f"{path.name}: SHA-256 does not match the SB-83 handover")
    model = json.loads(model_path.read_text(encoding="utf-8"))
    vectors = json.loads(vectors_path.read_text(encoding="utf-8"))
    if vectors.get("runtime_model_sha256") != MODEL_SHA256 or vectors.get("classes") != model.get("classes"):
        raise SetupError("parity vectors do not belong to this runtime model")
    return model, vectors


class Model:
    def __init__(self, doc, label):
        ho.validate_params(doc)
        self.doc, self.label = doc, label
        coef = np.array(doc["coef"])
        self.coef = coef
        self.weight = np.max(np.abs(coef / np.array(doc["scaler_scale"])), axis=0)  # (1568,)

    def scores(self, features):
        with np.errstate(all="ignore"):
            scaled, logits, scores = ho.model_scores(self.doc, np.asarray(features)[None, :])
        return scaled[0], logits[0], scores[0]

    def chain_bound(self, features):
        """B: largest logit change a feature difference within the feature tolerance can cause."""
        f = np.abs(np.asarray(features, dtype=np.float64))
        return float(np.sum(self.weight * (FEAT_ATOL + FEAT_RTOL * f)))

    def class_of(self, scores):
        return self.doc["classes"][int(np.argmax(scores))]


# ----------------------------------------------------------------------------- javascript side
def run_js(model_doc, cases, features_module=None, runner=RUNNER, batch=BATCH):
    """Run ``cases`` through the runner in batches. Returns (module info, results)."""
    node = shutil.which("node")
    if node is None:
        raise SetupError("node is not installed")
    env = {k: v for k, v in os.environ.items() if k != MODULE_ENV}
    if features_module is not None:
        env[MODULE_ENV] = str(features_module)
    module, results = None, []
    for start in range(0, len(cases), batch):
        chunk = [dict(c, id=start + i) for i, c in enumerate(cases[start:start + batch])]
        payload = json.dumps({"model": model_doc, "cases": chunk}, allow_nan=False)
        proc = subprocess.run([node, str(runner)], input=payload, capture_output=True, text=True,
                              encoding="utf-8", env=env, cwd=str(REPO), check=False)
        if proc.returncode != 0:
            tail = (proc.stderr.strip().splitlines() or ["no message"])[-1]
            raise RunnerError(f"JavaScript runner exited with code {proc.returncode}: {tail}")
        try:
            doc = json.loads(proc.stdout)
            got = doc["results"]
            ids = [r["id"] for r in got]
        except (ValueError, KeyError, TypeError) as exc:
            raise RunnerError(f"JavaScript runner returned unreadable output ({exc.__class__.__name__})") from None
        if ids != [c["id"] for c in chunk]:
            raise RunnerError(f"JavaScript runner returned {len(got)} results for {len(chunk)} cases")
        if module is None:
            module = doc.get("module")
        elif module != doc.get("module"):
            raise RunnerError("JavaScript runner loaded a different features module between batches")
        results.extend(got)
    return module, results


def verify_module(module):
    """The runner must have loaded the real features.js of this checkout."""
    real = FEATURES_JS.resolve()
    if not module or Path(module.get("path", "")) != real or module.get("blob") != git_blob(real):
        raise SetupError("the runner did not load the real frontend/src/recognition/features.js")
    return module


def check_markers():
    """JSON cannot carry NaN/Infinity: the markers must arrive as real numbers."""
    try:
        module, (r,) = run_js(None, [{"op": "decode", "values": ["NaN", "Infinity", "-Infinity", 1.5]}])
    except (RunnerError, ValueError) as exc:
        raise SetupError(f"the JavaScript runner does not start: {exc}") from None
    verify_module(module)
    if r.get("kinds") != ["nan", "+inf", "-inf", "finite"]:
        raise SetupError(f"non-finite markers are not decoded by the runner: {r.get('kinds')}")


# ----------------------------------------------------------------------------- cases
@dataclass
class Case:
    group: str
    name: str
    keypoints: np.ndarray
    mask: np.ndarray
    expect: tuple = BOTH            # (python outcome, javascript outcome)
    informational: bool = False     # recorded, never affects the exit code
    extra: bool = False             # also send z / visibility to JavaScript
    face: bool = False              # also send face landmarks to JavaScript
    frames: list = None             # JavaScript-only override (wrong point count)

    @property
    def category(self):
        if self.informational:
            return "informational"
        if self.expect == BOTH:
            return "equivalent"
        if self.expect == (REJECT, REJECT):
            return "both reject"
        return "known difference"

    def js_case(self):
        frames = self.frames if self.frames is not None else js_frames(
            self.keypoints, self.mask, self.extra, self.face)
        return {"op": "features", "frames": frames, "extra": self.extra}


def runs(rng, T, rate, longest=8):
    """Presence pattern of random runs; ``rate`` is the share of missing runs."""
    out, t = np.ones(T, dtype=bool), 0
    while t < T:
        n = int(rng.integers(1, longest + 1))
        if rng.random() < rate:
            out[t:t + n] = False
        t += n
    return out


def clip(rng, T, pose=None, left=None, right=None, face=True):
    """Synthetic clip: every landmark value is different, shoulder widths vary per frame."""
    kp = rng.uniform(0.05, 0.95, size=(T, tb.VECTOR_SIZE)).astype(np.float32)
    p = kp[:, tb.POSE_SLICE].reshape(T, 33, 4)
    p[:, 11, 0] = 0.62 + rng.normal(0, 0.01, T)
    p[:, 12, 0] = 0.38 + rng.normal(0, 0.01, T)
    p[:, 11, 1] = 0.45 + rng.normal(0, 0.01, T)
    p[:, 12, 1] = 0.46 + rng.normal(0, 0.01, T)
    kp[:, tb.POSE_SLICE] = p.reshape(T, 132)
    mask = np.ones((T, 4), dtype=np.uint8)
    for col, present in ((0, pose), (2, left), (3, right)):
        if present is not None:
            mask[:, col] = np.asarray(present, dtype=bool)
    mask[:, 1] = 1 if face else 0
    # Absent groups are stored as zeros, as the SB-50 extraction does.
    kp[mask[:, 0] == 0, tb.POSE_SLICE] = 0
    kp[mask[:, 1] == 0, 132:1536] = 0
    kp[mask[:, 2] == 0, tb.LEFT_HAND_SLICE] = 0
    kp[mask[:, 3] == 0, tb.RIGHT_HAND_SLICE] = 0
    return kp, mask


def present(T, *missing):
    out = np.ones(T, dtype=bool)
    for lo, hi in missing:
        out[lo:hi] = False
    return out


def shoulder_clip(rng, width, T=12):
    """Every frame has the same shoulder width ``width`` (pose 11/12 placed near x=1e-3)."""
    kp, mask = clip(rng, T)
    p = kp[:, tb.POSE_SLICE].reshape(T, 33, 4)
    p[:, 11, 0] = np.float32(1e-3)
    p[:, 12, 0] = np.float32(np.float32(1e-3) + np.float32(width))
    p[:, 11, 1] = p[:, 12, 1] = np.float32(0.45)
    kp[:, tb.POSE_SLICE] = p.reshape(T, 132)
    measured = float(np.median(np.linalg.norm(p[:, 11, :2] - p[:, 12, :2], axis=1)))
    return kp, mask, measured


def cases_a(rng):
    return [Case("A", f"length {T}", *clip(rng, T))
            for T in (1, 2, 7, 8, 9, 15, 16, 17, 30, 60, 239, 240, 241)]


def cases_b(rng):
    out, T = [], 30
    for hand, col in (("left", "left"), ("right", "right")):
        def make(name, pattern):
            kw = {col: pattern}
            out.append(Case("B", f"{hand}: {name}", *clip(rng, T, **kw)))
        for g in (1, 4, 5, 6, 8):
            make(f"interior gap {g} ({'filled' if g <= 5 else 'not filled'})", present(T, (10, 10 + g)))
        make("gap at start (4)", present(T, (0, 4)))
        make("gap at end (3)", present(T, (T - 3, T)))
        make("two gaps (2 filled, 7 not filled)", present(T, (5, 7), (15, 22)))
        make("never detected", np.zeros(T, dtype=bool))
    out.append(Case("B", "both hands: left gap 3, right gap 5, overlapping",
                    *clip(rng, T, left=present(T, (8, 11)), right=present(T, (8, 13)))))
    out.append(Case("B", "both hands: left gap 6, right gap 2 elsewhere",
                    *clip(rng, T, left=present(T, (4, 10)), right=present(T, (20, 22)))))
    return out


def cases_c(rng):
    T = 20
    out = [
        Case("C", "pose missing in frames 3, 7, 11", *clip(rng, T, pose=~np.isin(np.arange(T), [3, 7, 11]))),
        Case("C", "pose missing in frames 5-6, both hands present", *clip(rng, T, pose=present(T, (5, 7)))),
        Case("C", "pose missing in frames 5-6, only left hand", *clip(
            rng, T, pose=present(T, (5, 7)), right=np.zeros(T, dtype=bool))),
        Case("C", "pose missing in all frames (centre 0.5, scale 1)", *clip(rng, T, pose=np.zeros(T, dtype=bool))),
        Case("C", "pose in 10 frames (even median)", *clip(rng, T, pose=np.arange(T) % 2 == 0)),
        Case("C", "pose in 11 frames (odd median)", *clip(rng, T, pose=(np.arange(T) % 2 == 0) | (np.arange(T) == 19))),
        Case("C", "pose in 1 frame", *clip(rng, T, pose=np.arange(T) == 4)),
        Case("C", "pose in 2 frames", *clip(rng, T, pose=np.isin(np.arange(T), [4, 15]))),
    ]
    return out


def cases_d(rng):
    out = []
    for width, label in ((0.0, "0"), (9.5e-7, "just below 1e-6"), (1.05e-6, "just above 1e-6"),
                         (2e-6, "2e-6"), (1e-4, "1e-4"), (1e-2, "1e-2")):
        kp, mask, measured = shoulder_clip(rng, width)
        if width and (measured < 1e-6) != (width < 1e-6):
            raise AssertionError(f"shoulder case {label}: float32 width {measured} is on the wrong side of 1e-6")
        out.append(Case("D", f"shoulder width {label}", kp, mask))
    # Tiny widths make the features large; an interpolated hand gap shows the relative error.
    for width in (2e-6, 1e-4, 1e-2):
        kp, mask, _ = shoulder_clip(rng, width)
        mask[4:7, 2] = 0
        kp[4:7, tb.LEFT_HAND_SLICE] = 0
        out.append(Case("D", f"shoulder width {width:g}, left-hand gap 3", kp, mask))
    return out


def cases_e(rng):
    out = []
    for T in (1, 20):
        none = np.zeros(T, dtype=bool)
        out.append(Case("E", f"nothing detected, {T} frame(s)", *clip(rng, T, none, none, none, face=False)))
    return out


def cases_f(rng):
    T, t = 12, 4
    out = []
    kp, mask = clip(rng, 0)
    out.append(Case("F", "empty clip", kp, mask, (REJECT, REJECT)))

    def put(name, index, value, expect, **kw):
        k, m = clip(rng, T, **kw.pop("groups", {}))
        k[t, index] = value
        out.append(Case("F", name, k, m, expect, **kw))

    def P(i, f):  # pose point i, field f
        return i * 4 + f

    for value, vname in ((np.nan, "NaN"), (np.inf, "+Infinity"), (-np.inf, "-Infinity")):
        put(f"{vname} in x of used pose point 11", P(11, 0), value, (REJECT, REJECT))
        put(f"{vname} in y of unused pose point 0", P(0, 1), value, (REJECT, REJECT))
        put(f"{vname} in x of left hand point 5", 1536 + 5 * 3, value, (REJECT, REJECT))
        put(f"{vname} in y of right hand point 20", 1599 + 20 * 3 + 1, value, (REJECT, REJECT))
    put("NaN in z of pose point 11 (unused field)", P(11, 2), np.nan, (REJECT, REJECT), extra=True)
    put("+Infinity in visibility of pose point 11 (unused field)", P(11, 3), np.inf, (REJECT, REJECT), extra=True)
    put("-Infinity in z of left hand point 0 (unused field)", 1536 + 2, -np.inf, (REJECT, REJECT), extra=True)
    put("NaN in face x (unused group)", 132 + 5 * 3, np.nan, (REJECT, REJECT), face=True)
    # Undetected groups carry no coordinates in the browser representation.
    known = (REJECT, ACCEPT)
    put("NaN stored for pose in a frame without pose", P(11, 0), np.nan, known,
        groups={"pose": ~(np.arange(T) == t)})
    put("+Infinity stored for left hand in a frame without left hand", 1536, np.inf, known,
        groups={"left": ~(np.arange(T) == t)})

    # Wrong point count: JavaScript gets 32 pose / 20 hand points; Python gets 1661 values.
    for name, group, keep in (("pose with 32 points", "pose", 64), ("left hand with 20 points", "left", 40)):
        k, m = clip(rng, T)
        frames = js_frames(k, m)
        frames[t][group] = frames[t][group][:keep]
        out.append(Case("F", f"wrong point count: {name}", k[:, :-1], m, (REJECT, REJECT), frames=frames))

    # Informational: finite but extreme shoulder coordinates (float32 overflow in the centre).
    for name, a, b in (("shoulder x = 3e38 on both shoulders", 3e38, 3e38),
                       ("shoulder x = +3e38 and -3e38", 3e38, -3e38)):
        k, m = clip(rng, T)
        p = k[:, tb.POSE_SLICE].reshape(T, 33, 4)
        p[:, 11, 0], p[:, 12, 0] = np.float32(a), np.float32(b)
        k[:, tb.POSE_SLICE] = p.reshape(T, 132)
        out.append(Case("F", name, k, m, informational=True))
    return out


def cases_g(rng, count=RANDOM_CLIPS):
    out = []
    for i in range(count):
        T = int(rng.integers(1, MAX_FRAMES + 1))
        pose_rate = float(rng.choice([0.0, 0.1, 0.3, 1.0], p=[0.4, 0.3, 0.2, 0.1]))
        out.append(Case("G", f"random clip {i}", *clip(
            rng, T, pose=runs(rng, T, pose_rate, 4),
            left=runs(rng, T, float(rng.choice([0.0, 0.2, 0.5, 1.0]))),
            right=runs(rng, T, float(rng.choice([0.0, 0.2, 0.5, 1.0]))),
            face=bool(rng.random() < 0.8))))
    return out


def build_cases(rng, random_clips=RANDOM_CLIPS):
    return (cases_a(rng) + cases_b(rng) + cases_c(rng) + cases_d(rng) + cases_e(rng)
            + cases_f(rng) + cases_g(rng, random_clips))


# ----------------------------------------------------------------------------- python side
def python_features(case, tmp):
    """Write the case as an .npz and run load_clip + clip_features, like training does."""
    path = Path(tmp) / "clip.npz"
    with open(path, "wb") as fh:  # closed before load_clip opens it and before the folder is deleted
        np.savez(fh, keypoints=case.keypoints, mask=case.mask, meta=np.array(json.dumps({"split": "synthetic"})))
    try:
        kp, mask, _ = tb.load_clip(path)
    except ValueError as exc:
        return REJECT, None, f"ValueError: {str(exc).split(': ', 1)[-1]}"
    with np.errstate(all="ignore"):
        features = tb.clip_features(kp, mask)
    if not np.isfinite(features).all():
        return NONFINITE, features, "non-finite features without an error"
    return ACCEPT, features, None


# ----------------------------------------------------------------------------- comparison
@dataclass
class Result:
    group: str
    name: str
    category: str
    passed: object = True          # True, False, or None (informational)
    outcome: str = ""
    feat_max: float = None         # max |js - py| over the vector
    feat_ratio: float = None       # max |js - py| / (atol + rtol |py|)
    feat_max_abs_py: float = None
    logit_diff: float = None
    score_diff: float = None
    bound: float = None            # chain bound B
    informative: bool = None
    class_equal: bool = None
    near_tie: bool = False
    top2_logit: float = None
    top2_score: float = None
    message: str = ""
    extra: dict = field(default_factory=dict)

    def fail(self, message):
        self.passed = False
        self.message = self.message or message


def compare_features(res, py, js, private=False):
    js = np.asarray(js, dtype=np.float64)
    py = np.asarray(py, dtype=np.float32).astype(np.float64)
    if js.shape != (FEATURES,):
        res.fail(f"JavaScript returned {js.size} values, expected {FEATURES}")
        return
    diff = np.abs(js - py)
    limit = FEAT_ATOL + FEAT_RTOL * np.abs(py)
    res.feat_max = float(diff.max())
    res.feat_ratio = float((diff / limit).max())
    res.feat_max_abs_py = float(np.abs(py).max())
    bad = np.flatnonzero(~(diff <= limit))
    if bad.size:
        step, block, k = locate(bad[0])
        values = "" if private else f": python {py[bad[0]]!r}, javascript {js[bad[0]]!r}"
        res.fail(f"feature mismatch at step {step}, block {block}, value {k} (index {bad[0]}){values}; "
                 f"{bad.size} values outside tolerance")


def compare_chain(res, model, py_features, js_prediction):
    """Landmarks -> features -> scores on each side; tolerance from the feature tolerance and the model."""
    if not js_prediction or js_prediction.get("ok") is False:
        res.fail(f"JavaScript prediction failed: {(js_prediction or {}).get('error')}")
        return
    _, logits, scores = model.scores(py_features)
    js_logits = np.array(js_prediction["logits"], dtype=np.float64)
    js_scores = np.array(js_prediction["scores"], dtype=np.float64)
    if js_logits.shape != (3,) or js_scores.shape != (3,):
        res.fail("JavaScript prediction has the wrong number of classes")
        return
    B = model.chain_bound(py_features)
    res.bound = B
    res.logit_diff = float(np.abs(js_logits - logits).max())
    res.score_diff = float(np.abs(js_scores - scores).max())
    res.informative = B <= CHAIN_INFORMATIVE
    srt_l, srt_s = np.sort(logits), np.sort(scores)
    res.top2_logit, res.top2_score = float(srt_l[-1] - srt_l[-2]), float(srt_s[-1] - srt_s[-2])
    res.extra["top_score"] = float(srt_s[-1])
    res.near_tie = res.top2_logit < 2 * B
    res.class_equal = model.class_of(scores) == js_prediction["classId"]
    if not res.class_equal:
        res.fail("different class (chain)")
    if not res.logit_diff <= B + LR_ATOL:
        res.fail(f"chain logit difference {res.logit_diff:.3g} above bound {B + LR_ATOL:.3g}")
    if res.informative and not res.score_diff <= B + LR_ATOL:
        res.fail(f"chain score difference {res.score_diff:.3g} above bound {B + LR_ATOL:.3g}")


def compare_lr(res, model, x, js):
    """LR on one identical feature vector."""
    scaled, logits, scores = model.scores(x)
    sums = np.abs(model.coef * scaled[None, :]).sum(axis=1)  # (3,)
    js_scaled = np.asarray(js["scaled"], dtype=np.float64)
    js_logits = np.asarray(js["logits"], dtype=np.float64)
    js_scores = np.asarray(js["scores"], dtype=np.float64)
    d_scaled = np.abs(js_scaled - scaled)
    d_logits = np.abs(js_logits - logits)
    d_scores = np.abs(js_scores - scores)
    lim_logit = LR_ATOL + LR_SUM_RTOL * sums
    lim_score = LR_ATOL + LR_SUM_RTOL * sums.max()
    res.extra["scaled_diff"] = float(d_scaled.max())
    res.logit_diff, res.score_diff = float(d_logits.max()), float(d_scores.max())
    res.extra["relative_rule_used"] = bool(LR_SUM_RTOL * sums.max() > LR_ATOL)
    res.class_equal = model.class_of(scores) == js["classId"]
    srt = np.sort(scores)
    res.top2_score = float(srt[-1] - srt[-2])
    if not (d_scaled <= LR_ATOL + LR_SUM_RTOL * np.abs(scaled)).all():
        k = int(np.argmax(d_scaled))
        res.fail(f"scaled value {k} (step {locate(k)[0]}, block {locate(k)[1]}) differs by {d_scaled[k]:.3g}")
    if not (d_logits <= lim_logit).all():
        res.fail(f"logit difference {res.logit_diff:.3g} above limit")
    if not (d_scores <= lim_score).all():
        res.fail(f"score difference {res.score_diff:.3g} above limit")
    if not res.class_equal:
        res.fail("different class (identical vector)")


# ----------------------------------------------------------------------------- groups
def check_feature_cases(cases, model, features_module=None, expect_real_module=True, runner=RUNNER,
                        js_model_doc=None):
    """Groups A-G (and the whole chain I). Returns (results, python features of equivalent cases).

    ``features_module``, ``runner`` and ``js_model_doc`` exist for the pytest mutation tests only.
    """
    py = []
    with tempfile.TemporaryDirectory(prefix="sb84-") as tmp:
        for c in cases:
            py.append(python_features(c, tmp))
    module, js = run_js(js_model_doc or model.doc, [c.js_case() for c in cases], features_module, runner)
    if expect_real_module:
        verify_module(module)
    results, vectors = [], []
    for c, (py_out, f, py_msg), r in zip(cases, py, js):
        js_out = ACCEPT if r.get("ok") else REJECT
        res = Result(c.group, c.name, c.category)
        res.outcome = f"python {py_out}, javascript {js_out}"
        if c.informational:
            res.passed = None
            res.message = "; ".join(m for m in (py_msg and f"python: {py_msg}", r.get("error") and
                                                f"javascript: {r['error']}") if m)
            if py_out != REJECT and js_out == ACCEPT:
                compare_features(res, f, r["features"])
                res.passed = None
        elif (py_out, js_out) != c.expect:
            res.fail(f"expected python {c.expect[0]} / javascript {c.expect[1]}, got {py_out} / {js_out}"
                     f" ({py_msg or ''}{'; ' if py_msg and r.get('error') else ''}{r.get('error') or ''})")
        elif c.expect == BOTH:
            if r.get("length") != FEATURES:
                res.fail(f"JavaScript returned {r.get('length')} values, expected {FEATURES}")
            else:
                compare_features(res, f, r["features"])
                compare_chain(res, model, f, r.get("prediction"))
                vectors.append((c.group, c.name, f))
        results.append(res)
    return results, vectors


def check_lr_vectors(model, vectors, label):
    """Group H: identical vectors into predict() and model_scores."""
    jobs = [{"op": "predict", "features": encode(x)} for _, _, x in vectors]
    _, js = run_js(model.doc, jobs)
    results = []
    for (group, name, x), r in zip(vectors, js):
        res = Result("H", f"{label}: {group} {name}", "equivalent")
        if not r.get("ok"):
            res.fail(f"JavaScript rejected a valid vector: {r.get('error')}")
        else:
            compare_lr(res, model, np.asarray(x, dtype=np.float32), r)
        results.append(res)
    return results


def invalid_vectors(rng):
    base = rng.standard_normal(FEATURES).astype(np.float32)
    out = []
    for name, index, value in (("NaN at index 0", 0, np.nan), ("+Infinity at index 100", 100, np.inf),
                               ("-Infinity at index 1567", 1567, -np.inf)):
        x = base.copy()
        x[index] = value
        out.append((name, x, (NONFINITE, REJECT)))
    for n in (0, FEATURES - 1, FEATURES + 1):
        out.append((f"length {n}", base[:n] if n <= FEATURES else np.append(base, np.float32(1)), (REJECT, REJECT)))
    return out


def check_invalid_vectors(model, rng):
    vectors = invalid_vectors(rng)
    _, js = run_js(model.doc, [{"op": "predict", "features": encode(x)} for _, x, _ in vectors])
    results = []
    for (name, x, expect), r in zip(vectors, js):
        try:
            _, _, scores = model.scores(x)
            py_out = ACCEPT if np.isfinite(scores).all() else NONFINITE
        except ValueError:
            py_out = REJECT
        js_out = ACCEPT if r.get("ok") else REJECT
        category = "both reject" if expect == (REJECT, REJECT) else "known difference"
        res = Result("H", f"invalid vector: {name}", category, outcome=f"python {py_out}, javascript {js_out}")
        if (py_out, js_out) != expect:
            res.fail(f"expected python {expect[0]} / javascript {expect[1]}, got {py_out} / {js_out}")
        results.append(res)
    return results


def fabricated_vectors(rng):
    return [("H", "all zeros", np.zeros(FEATURES, np.float32)),
            ("H", "all ones", np.ones(FEATURES, np.float32)),
            ("H", "standard normal", rng.standard_normal(FEATURES).astype(np.float32)),
            ("H", "standard normal x 1e5", (rng.standard_normal(FEATURES) * 1e5).astype(np.float32)),
            ("H", "uniform up to 3e7", rng.uniform(-3e7, 3e7, FEATURES).astype(np.float32))]


def check_handover_vectors(model, vectors):
    X = np.array([c["features"] for c in vectors["cases"]], dtype=np.float64)
    if not np.array_equal(X.astype(np.float32).astype(np.float64), X):
        raise SetupError("parity vector features are not exact float32 values")
    items = [("H", f"SB-83 vector {i + 1}", X[i].astype(np.float32)) for i in range(len(X))]
    results = check_lr_vectors(model, items, "SB-83")
    # The stored values were computed with NumPy 2.4.6. Another NumPy may sum in another
    # order, so Python is held to the LR tolerance against them, not to bit equality.
    for r, (_, _, x), case in zip(results, items, vectors["cases"]):
        r.group = "H-SB83"
        scaled, logits, scores = model.scores(x)
        d = {k: float(np.abs(np.asarray(case[k]) - v).max())
             for k, v in (("scaled", scaled), ("logits", logits), ("scores", scores))}
        r.extra["python_vs_stored"] = d
        if not max(d.values()) <= LR_ATOL:
            r.fail(f"Python differs from the stored SB-83 values by {max(d.values()):.3g}")
        if model.class_of(scores) != case["predicted_class"]:
            r.fail("Python class differs from the stored SB-83 class")
    return results


def capture_cases(rng):
    """Group J: (name, keypoints, mask, expected (phase, reason, frameCount))."""
    out = []
    for T in (7, 8, 239, 240, 241):
        kp, mask = clip(rng, T)
        phase = ("retry", "too_short", T) if T < MIN_FRAMES else ("done", None, min(T, MAX_FRAMES))
        out.append((f"{T} frames, all usable", kp, mask, phase))
    T = 16
    for usable, phase in ((7, ("retry", "invalid", 16)), (8, ("done", None, 16)), (9, ("done", None, 16))):
        hands = np.arange(T) < usable  # usable = pose and a hand; the rest have pose only
        kp, mask = clip(rng, T, left=hands, right=np.zeros(T, dtype=bool))
        out.append((f"{usable}/16 frames with pose and a hand", kp, mask, phase))
    return out


def check_capture(rng):
    items = capture_cases(rng)
    module, js = run_js(None, [{"op": "capture", "frames": js_frames(k, m)} for _, k, m, _ in items])
    verify_module(module)
    results = []
    with tempfile.TemporaryDirectory(prefix="sb84-") as tmp:
        for (name, k, m, expected), r in zip(items, js):
            py_out = python_features(Case("J", name, k, m), tmp)[0]
            got = (r.get("phase"), r.get("reason"), r.get("frameCount"))
            res = Result("J", name, "browser policy",
                         outcome=f"browser {got[0]}{'/' + got[1] if got[1] else ''} at {got[2]} frames; "
                                 f"python {py_out} (all {k.shape[0]} frames)")
            if not r.get("ok") or got != expected:
                res.fail(f"capture expected {expected}, got {got}")
            elif got[0] == "done" and not (r.get("directEqual") and r.get("length") == FEATURES):
                res.fail("session features differ from a direct extractFeatures call")
            res.extra["session_equals_direct"] = r.get("directEqual")
            results.append(res)
    return results


def check_npz_dir(model, folder):
    """Group K: real landmark files, read-only, aggregates only."""
    files = sorted(Path(folder).glob("*.npz"))
    if not files:
        raise SetupError("no .npz files in --npz-dir")
    loaded, rejected = [], 0
    for path in files:
        try:
            kp, mask, _ = tb.load_clip(path)
        except ValueError:
            rejected += 1
            continue
        loaded.append((kp, mask))
    cases = [{"op": "features", "frames": js_frames(kp, mask)} for kp, mask in loaded]
    module, js = run_js(model.doc, cases)
    verify_module(module)
    results = []
    for i, ((kp, mask), r) in enumerate(zip(loaded, js), 1):
        res = Result("K", f"real clip {i}", "equivalent")
        res.extra["filled_gap"] = fill_gaps_present(mask[:, 2]) or fill_gaps_present(mask[:, 3])
        res.extra["frames"] = int(kp.shape[0])
        with np.errstate(all="ignore"):
            f = tb.clip_features(kp, mask)
        if not r.get("ok"):
            res.fail("JavaScript rejected a clip that load_clip accepts")
        elif not np.isfinite(f).all():
            res.fail("Python returned non-finite features")
        else:
            compare_features(res, f, r["features"], private=True)
            compare_chain(res, model, f, r.get("prediction"))
        results.append(res)
    return results, {"files": len(files), "rejected_by_load_clip": rejected}


# ----------------------------------------------------------------------------- report
def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    return "0" if v == 0 else f"{v:.2g}"


def summarise(results):
    rows = {}
    for r in results:
        rows.setdefault((r.group, r.category), []).append(r)
    table = []
    for (group, category), rs in rows.items():
        def mx(attr, pick=lambda r: True):
            vals = [getattr(r, attr) for r in rs if getattr(r, attr) is not None and pick(r)]
            return max(vals) if vals else None
        cls = [r.class_equal for r in rs if r.class_equal is not None]
        info_rows = category == "informational"
        failed = sum(r.passed is False for r in rs)
        table.append({
            "group": group, "category": category, "cases": len(rs),
            "passed": None if info_rows else len(rs) - failed,
            "max_feature_diff": mx("feat_max"), "max_feature_ratio": mx("feat_ratio"),
            "max_score_diff_informative": mx("score_diff", lambda r: r.informative is not False),
            "max_score_diff_all": mx("score_diff"),
            "max_logit_diff": mx("logit_diff"),
            "max_bound": mx("bound"),
            "not_informative": sum(r.informative is False for r in rs),
            "classes_equal": f"{sum(cls)}/{len(cls)}" if cls else "-",
            "near_ties": sum(r.near_tie for r in rs),
            "result": "INFO" if info_rows else ("PASS" if not failed else "FAIL"),
        })
    return table


def print_table(table):
    head = ("group", "category", "cases", "passed", "max|dF|", "max dF/tol", "max|dS| inf.", "max|dS| all",
            "max B", "B>1e-2", "classes", "near tie", "result")
    rows = [(t["group"], t["category"], str(t["cases"]), str(t["passed"]) if t["passed"] is not None else "-",
             fmt(t["max_feature_diff"]), fmt(t["max_feature_ratio"]), fmt(t["max_score_diff_informative"]),
             fmt(t["max_score_diff_all"]), fmt(t["max_bound"]), str(t["not_informative"]), t["classes_equal"],
             str(t["near_ties"]), t["result"]) for t in table]
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(head)]
    print("  ".join(h.ljust(w) for h, w in zip(head, widths)))
    for r in rows:
        print("  ".join(v.ljust(w) for v, w in zip(r, widths)))


def environment(model_label):
    head = git("rev-parse", "HEAD")
    dirty = git("status", "--porcelain")
    blobs = {}
    for path in (FEATURES_JS, INFERENCE_JS, TRAIN_PY):
        rel = path.relative_to(REPO).as_posix()
        blobs[rel] = {"working_tree": git_blob(path), "head": git("rev-parse", f"HEAD:{rel}")}
    node = shutil.which("node")
    node_version = subprocess.run([node, "--version"], capture_output=True, text=True,
                                  encoding="utf-8").stdout.strip() if node else None
    return {"revision": head, "changed_paths": len(dirty.splitlines()) if dirty else 0, "blobs": blobs,
            "python": platform.python_version(), "numpy": np.__version__, "node": node_version,
            "os": f"{platform.system()} {platform.release()} {platform.machine()}", "model": model_label}


def run_check(a):
    if a.out and ho.refuse_repo_path(a.out):
        raise SetupError("--out refused")
    if shutil.which("node") is None:
        raise SetupError("node is not installed")
    vectors = None
    if a.handover:
        doc, vectors = load_handover(a.handover)
        model = Model(doc, "SB-83 runtime model sb64-all365-v1 (SHA-256 verified)")
    else:
        model = Model(fabricated_model(), f"fabricated model (seed {SEED}), not trained")
    check_markers()

    rng = np.random.default_rng(SEED)
    env = environment(model.label)
    results, notes = [], {}
    try:
        cases = build_cases(rng, a.random_clips)
        feats, vecs = check_feature_cases(cases, model)
        results += feats
        if a.groups == "all":
            results += check_lr_vectors(model, vecs + fabricated_vectors(rng), "synthetic")
            results += check_invalid_vectors(model, rng)
            if vectors is not None:
                results += check_handover_vectors(model, vectors)
            results += check_capture(rng)
            if a.npz_dir:
                k, notes["K"] = check_npz_dir(model, a.npz_dir)
                results += k
    except RunnerError as exc:
        results.append(Result("runner", "JavaScript side", "equivalent", passed=False, message=str(exc)))
    return env, results, notes


def export_browser_cases(path, random_clips):
    """Synthetic A-G cases with the Python results, for a one-off run in Chrome (fabricated model only)."""
    model = Model(fabricated_model(), f"fabricated model (seed {SEED})")
    rng = np.random.default_rng(SEED)
    items = []
    with tempfile.TemporaryDirectory(prefix="sb84-") as tmp:
        for c in build_cases(rng, random_clips):
            if c.informational:
                continue
            py_out, f, _ = python_features(c, tmp)
            item = {"group": c.group, "name": c.name, "expect": list(c.expect), "python": py_out,
                    "extra": c.extra, **c.js_case()}
            if c.expect == BOTH:
                _, logits, scores = model.scores(f)
                item.update(features=encode(f), scores=scores.tolist(), classId=model.class_of(scores),
                            bound=model.chain_bound(f))
            items.append(item)
    doc = {"issue": "SB-84", "model": model.doc, "feature_atol": FEAT_ATOL, "feature_rtol": FEAT_RTOL,
           "lr_atol": LR_ATOL, "numpy": np.__version__, "cases": items}
    Path(path).write_text(json.dumps(doc, allow_nan=False), encoding="utf-8")
    return len(items)


def chain_extremes(results):
    chain = [r for r in results if r.top2_score is not None and r.bound is not None]
    if not chain:
        return None
    closest = min(chain, key=lambda r: r.top2_score)
    return {"cases": len(chain), "closest_top2_score_margin": closest.top2_score,
            "score_diff_there": closest.score_diff, "bound_there": closest.bound,
            "near_ties": sum(r.near_tie for r in chain)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--handover", help="private SB-83 handover folder (runtime model + parity vectors)")
    p.add_argument("--npz-dir", help="private folder of SB-50 .npz landmark files (read-only; aggregates only)")
    p.add_argument("--out", help="optional JSON summary (aggregates only), outside the repository")
    p.add_argument("--random-clips", type=int, default=RANDOM_CLIPS)
    p.add_argument("--groups", choices=("features", "all"), default="all",
                   help="'features' runs only A-G with the chain (I); default all groups")
    p.add_argument("--export-browser-cases", metavar="JSON",
                   help="write synthetic cases with the Python results for a Chrome run, then exit "
                        "(fabricated model; outside the repository)")
    a = p.parse_args(argv)
    if MODULE_ENV in os.environ:
        print(f"setup problem: {MODULE_ENV} is set; a normal run must test the real features.js", file=sys.stderr)
        return 2
    if a.export_browser_cases:
        if ho.refuse_repo_path(a.export_browser_cases):
            return 2
        n = export_browser_cases(a.export_browser_cases, a.random_clips)
        print(f"wrote {n} synthetic cases for the browser run")
        return 0
    try:
        env, results, notes = run_check(a)
    except SetupError as exc:
        print(f"setup problem: {exc}", file=sys.stderr)
        return 2

    print("SB-84 Python-browser parity check")
    print(f"revision {env['revision']}  (changed paths in working tree: {env['changed_paths']})")
    for rel, b in env["blobs"].items():
        same = "same as HEAD" if b["working_tree"] == b["head"] else "CHANGED from HEAD"
        print(f"  {rel}: blob {b['working_tree']} ({same})")
    print(f"python {env['python']}  numpy {env['numpy']}  node {env['node']}  {env['os']}")
    print(f"model: {env['model']}")
    print(f"tolerances: features {FEAT_ATOL:g} + {FEAT_RTOL:g}*|py|; LR {LR_ATOL:g} + {LR_SUM_RTOL:g}*sum|coef*scaled|;"
          f" chain B per case, score check informative only if B <= {CHAIN_INFORMATIVE:g}")
    print()
    table = summarise(results)
    print_table(table)
    extremes = chain_extremes([r for r in results if r.group != "K"])
    if extremes:
        print(f"\nchain (I), synthetic: {extremes['cases']} cases; closest top-2 score margin "
              f"{extremes['closest_top2_score_margin']:.3g} (score difference there {fmt(extremes['score_diff_there'])},"
              f" B {fmt(extremes['bound_there'])}); near ties {extremes['near_ties']}")
    chained = [r for r in results if "top_score" in r.extra]
    if chained:
        print("saturated softmax (top score > 1 - 1e-9) per group: " + ", ".join(
            f"{g} {sum(r.extra['top_score'] > 1 - 1e-9 for r in chained if r.group == g)}"
            f"/{sum(r.group == g for r in chained)}" for g in dict.fromkeys(r.group for r in chained)))
        d_gap = [r for r in chained if r.group == "D" and "gap" in r.name]
        if d_gap:
            print("D with a hand gap: " + "; ".join(
                f"{r.name}: max |dF| {fmt(r.feat_max)}, top score {r.extra['top_score']:.12g}, B {fmt(r.bound)}"
                for r in d_gap))
    hv = [r for r in results if "relative_rule_used" in r.extra and r.group == "H"]
    if hv:
        print(f"H synthetic vectors: {len(hv)}; relative LR rule larger than 1e-9 in "
              f"{sum(r.extra['relative_rule_used'] for r in hv)}; max |d| scaled "
              f"{fmt(max(r.extra['scaled_diff'] for r in hv))}, logits {fmt(max(r.logit_diff for r in hv))}")
    h83 = [r for r in results if r.group == "H-SB83"]
    if h83:
        d = {key: max(r.extra["python_vs_stored"][key] for r in h83) for key in ("scaled", "logits", "scores")}
        js = {"scaled": max(r.extra["scaled_diff"] for r in h83), "logits": max(r.logit_diff for r in h83),
              "scores": max(r.score_diff for r in h83)}
        print(f"H-SB83: javascript vs python max |d| scaled {fmt(js['scaled'])}, logits {fmt(js['logits'])}, "
              f"scores {fmt(js['scores'])}; python vs stored max |d| scaled {fmt(d['scaled'])}, "
              f"logits {fmt(d['logits'])}, scores {fmt(d['scores'])}")
    k = [r for r in results if r.group == "K"]
    if k:
        ke = chain_extremes(k) or {}
        info = notes.get("K", {})
        print(f"K (real landmarks): files {info.get('files')}, rejected by load_clip {info.get('rejected_by_load_clip')}, "
              f"compared {len(k)}, with an interpolated hand gap {sum(r.extra['filled_gap'] for r in k)}, "
              f"below {MIN_FRAMES} frames {sum(r.extra['frames'] < MIN_FRAMES for r in k)}, "
              f"above {MAX_FRAMES} frames {sum(r.extra['frames'] > MAX_FRAMES for r in k)}, "
              f"max |dF| among gap clips {fmt(max((r.feat_max or 0) for r in k if r.extra['filled_gap']) if any(r.extra['filled_gap'] for r in k) else None)}, "
              f"max |dF| among other clips {fmt(max((r.feat_max or 0) for r in k if not r.extra['filled_gap']) if any(not r.extra['filled_gap'] for r in k) else None)}, "
              f"chain bound applied to {sum(r.bound is not None for r in k)}, max B {fmt(max((r.bound or 0) for r in k))}, "
              f"near ties {sum(r.near_tie for r in k)}, "
              f"closest top-2 score margin {fmt(ke.get('closest_top2_score_margin'))}")
    shown = [r for r in results if r.passed is False]
    info = [r for r in results if r.passed is None]
    known = [r for r in results if r.category in ("known difference", "browser policy") and r.passed]
    if known:
        print("\nknown differences and browser policy (passed = exactly the expected outcome):")
        for r in known:
            print(f"  [{r.group}] {r.name}: {r.outcome}")
    if info:
        print("\ninformational (not counted in the exit code):")
        for r in info:
            extra = f"; max |dF| {fmt(r.feat_max)}" if r.feat_max is not None else ""
            print(f"  [{r.group}] {r.name}: {r.outcome}{extra}" + (f" ({r.message})" if r.message else ""))
    if shown:
        print(f"\nFAILED: {len(shown)} cases")
        for r in shown[:40]:
            print(f"  [{r.group}] {r.name}: {r.message}")
    required = [r for r in results if r.passed is not None]
    ok = bool(required) and all(r.passed for r in required)
    print(f"\nresult: {'PASS' if ok else 'FAIL'} ({sum(bool(r.passed) for r in required)}/{len(required)} required cases"
          f" passed; {len(info)} informational)")

    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"environment": env, "table": table, "chain": extremes,
                                   "k": notes.get("K"), "result": "PASS" if ok else "FAIL"}, indent=1),
                       encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

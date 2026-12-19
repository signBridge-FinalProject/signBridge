"""SB-84 parity check tests: synthetic data and a fabricated model only.

No real landmarks, model or video are used and nothing is written inside the checkout.
Broken variants of features.js are temporary copies in tmp_path; the real files are
never changed. Run from the repository root:  python -m pytest ml/eval/tests -v
"""
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_browser_parity as cbp  # noqa: E402

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed (needed for the JavaScript side)")


@pytest.fixture(scope="module")
def model():
    return cbp.Model(cbp.fabricated_model(), "fabricated")


def small_cases(seed=7, random_clips=12):
    rng = np.random.default_rng(seed)
    return (cbp.cases_a(rng)[:9] + cbp.cases_b(rng) + cbp.cases_c(rng) + cbp.cases_d(rng)
            + cbp.cases_e(rng) + cbp.cases_g(rng, random_clips))


def failures(results):
    return [r for r in results if r.passed is False]


# ----------------------------------------------------------------------------- pure python
def test_module_does_not_import_mediapipe_or_cv2():
    code = ("import sys; sys.path.insert(0, 'ml/eval'); import check_browser_parity; "
            "assert 'cv2' not in sys.modules and 'mediapipe' not in sys.modules")
    subprocess.run([sys.executable, "-c", code], cwd=cbp.REPO, check=True)


def test_encode_widens_float32_exactly_and_marks_non_finite():
    values = np.array([0.1, np.nan, np.inf, -np.inf, 3e38], dtype=np.float32)
    out = cbp.encode(values)
    assert out[1:4] == ["NaN", "Infinity", "-Infinity"]
    assert out[0] == float(np.float32(0.1)) and np.float32(out[0]) == values[0]
    assert out[4] == float(np.float32(3e38))
    json.dumps(out, allow_nan=False)  # no raw NaN can reach the runner as null


def test_locate_names_step_and_block():
    assert cbp.locate(0) == (0, "arm", 0)
    assert cbp.locate(98 + 12) == (1, "left_hand", 0)
    assert cbp.locate(15 * 98 + 97) == (15, "right_flag", 0)


def test_shoulder_cases_fall_on_the_intended_side_of_1e6():
    rng = np.random.default_rng(1)
    for width, below in ((9.5e-7, True), (1.05e-6, False)):
        _, _, measured = cbp.shoulder_clip(rng, width)
        assert (measured < 1e-6) == below


def test_python_side_rejects_through_load_clip(tmp_path):
    rng = np.random.default_rng(2)
    kp, mask = cbp.clip(rng, 5)
    kp[2, 3] = np.nan  # pose point 0 visibility: clip_features alone would not notice
    assert cbp.python_features(cbp.Case("F", "x", kp, mask), tmp_path)[0] == cbp.REJECT


def test_normal_run_refuses_a_replaced_features_module(monkeypatch):
    monkeypatch.setenv(cbp.MODULE_ENV, "/tmp/features.js")
    assert cbp.main(["--groups", "features", "--random-clips", "0"]) == 2


def test_out_inside_the_repository_is_refused():
    assert cbp.main(["--out", str(cbp.REPO / "sb84-summary.json"), "--groups", "features"]) == 2
    assert not (cbp.REPO / "sb84-summary.json").exists()


def test_wrong_handover_checksum_is_a_setup_problem(tmp_path):
    (tmp_path / cbp.MODEL_FILE).write_text("{}")
    (tmp_path / cbp.VECTORS_FILE).write_text("{}")
    with pytest.raises(cbp.SetupError, match="SHA-256"):
        cbp.load_handover(tmp_path)
    assert cbp.main(["--handover", str(tmp_path)]) == 2


# ----------------------------------------------------------------------------- with node
@needs_node
def test_markers_arrive_as_real_numbers():
    _, (r,) = cbp.run_js(None, [{"op": "decode", "values": ["NaN", "Infinity", "-Infinity", 2.5]}])
    assert r["kinds"] == ["nan", "+inf", "-inf", "finite"]


@needs_node
def test_nan_reaches_extract_features_as_nan_not_null():
    rng = np.random.default_rng(3)
    kp, mask = cbp.clip(rng, 4)
    frames = cbp.js_frames(kp, mask)
    frames[1]["left"][0] = "NaN"
    _, (r,) = cbp.run_js(None, [{"op": "features", "frames": frames}])
    assert not r["ok"] and "leftHandLandmarks coordinates" in r["error"]


@needs_node
def test_runner_reports_the_real_features_module():
    module, _ = cbp.run_js(None, [{"op": "decode", "values": []}])
    assert cbp.verify_module(module)["blob"] == cbp.git_blob(cbp.FEATURES_JS)


@needs_node
def test_blob_hash_ignores_crlf_line_endings(tmp_path):
    """A Windows checkout with core.autocrlf has CRLF on disk but the LF blob in git."""
    lf = cbp.FEATURES_JS.read_bytes().replace(b"\r\n", b"\n")
    crlf = tmp_path / "features.js"
    crlf.write_bytes(lf.replace(b"\n", b"\r\n"))
    expected = cbp.git_blob(cbp.FEATURES_JS)
    assert cbp.git_blob(crlf) == expected
    head = cbp.git("rev-parse", "HEAD:frontend/src/recognition/features.js")
    if head and cbp.git("status", "--porcelain", "frontend/src/recognition/features.js") == "":
        assert expected == head
    module, _ = cbp.run_js(None, [{"op": "decode", "values": []}], features_module=crlf)
    assert module["blob"] == expected


@needs_node
def test_small_run_passes_with_the_real_modules(model):
    rng = np.random.default_rng(5)
    results, vectors = cbp.check_feature_cases(small_cases() + cbp.cases_f(rng), model)
    assert not failures(results), [r.message for r in failures(results)]
    assert {r.category for r in results} >= {"equivalent", "both reject", "known difference", "informational"}
    assert all(r.feat_max == 0 or r.feat_ratio <= 1 for r in results if r.feat_max is not None)
    assert not failures(cbp.check_lr_vectors(model, vectors[:20] + cbp.fabricated_vectors(rng), "synthetic"))
    assert not failures(cbp.check_invalid_vectors(model, rng))


@needs_node
def test_capture_limits_follow_the_browser_policy():
    results = cbp.check_capture(np.random.default_rng(6))
    assert len(results) == 8 and not failures(results)


@needs_node
def test_known_difference_passes_only_with_exactly_the_expected_outcome(model):
    rng = np.random.default_rng(8)
    kp, mask = cbp.clip(rng, 6)
    wrong = cbp.Case("F", "valid clip declared as a known difference", kp, mask, (cbp.REJECT, cbp.ACCEPT))
    results, _ = cbp.check_feature_cases([wrong], model)
    assert results[0].passed is False


# ----------------------------------------------------------------------------- the check can fail
def fake_runner(tmp_path, body):
    path = tmp_path / "fake-runner.mjs"
    path.write_text("import { readFileSync } from 'node:fs'\n"
                    "const batch = JSON.parse(readFileSync(0, 'utf8'))\n" + body, encoding="utf-8")
    return path


@needs_node
@pytest.mark.parametrize("body, error", [
    ("process.exit(1)\n", "exited with code 1"),
    ("process.stdout.write(JSON.stringify({module: {}, results: batch.cases.slice(1).map(c => ({id: c.id, ok: true}))}))\n",
     "results for"),
    ("process.stdout.write('not json')\n", "unreadable"),
])
def test_a_broken_runner_is_a_failure(tmp_path, model, body, error):
    cases = small_cases(random_clips=0)[:3]
    runner = fake_runner(tmp_path, body)
    with pytest.raises(cbp.RunnerError, match=error):
        cbp.check_feature_cases(cases, model, runner=runner, expect_real_module=False)


@needs_node
def test_wrong_length_from_javascript_fails(tmp_path, model):
    body = ("process.stdout.write(JSON.stringify({module: {}, results: batch.cases.map(c => "
            "({id: c.id, ok: true, length: 1567, features: Array(1567).fill(0)}))}))\n")
    results, _ = cbp.check_feature_cases(small_cases(random_clips=0)[:3], model,
                                         runner=fake_runner(tmp_path, body), expect_real_module=False)
    assert all(r.passed is False for r in results)


MUTANTS = {
    "swapped hands": ("  const left = frame.leftHandLandmarks[0]\n  const right = frame.rightHandLandmarks[0]",
                      "  const left = frame.rightHandLandmarks[0]\n  const right = frame.leftHandLandmarks[0]"),
    "swapped x and y": ("for (const { x, y } of points)", "for (const { x: y, y: x } of points)"),
    "maximum gap 4": ("gap <= 5", "gap <= 4"),
    "mean instead of median": ("function median(values) {",
                               "function median(values) {\n  return Math.fround(values.reduce((a, b) => a + b, 0) / values.length)"),
    "floor-only resampling": ("const w = position - lo", "const w = 0"),
}


@needs_node
@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_broken_features_copy_is_detected(tmp_path, model, name):
    old, new = MUTANTS[name]
    source = cbp.FEATURES_JS.read_text(encoding="utf-8")
    assert source.count(old) == 1, f"mutation '{name}' no longer applies to features.js"
    broken = tmp_path / "features.js"
    broken.write_text(source.replace(old, new), encoding="utf-8")
    results, _ = cbp.check_feature_cases(small_cases(), model, features_module=broken, expect_real_module=False)
    assert failures(results), f"mutation '{name}' was not detected"
    one = small_cases()[:1]
    with pytest.raises(cbp.SetupError):  # a normal run would refuse this module
        cbp.check_feature_cases(one, model, features_module=broken)


@needs_node
def test_swapped_class_order_is_detected(model):
    swapped = dict(model.doc, coef=model.doc["coef"][::-1], intercept=model.doc["intercept"][::-1])
    results, _ = cbp.check_feature_cases(small_cases(), model, js_model_doc=swapped)
    assert any(r.class_equal is False for r in results)


@needs_node
def test_broken_python_resampling_is_detected(monkeypatch, model):
    def floor_only(frames, time_steps):
        T = frames.shape[0]
        return frames[np.floor(np.linspace(0, T - 1, time_steps)).astype(int)]
    monkeypatch.setattr(cbp.tb, "resample", floor_only)
    results, _ = cbp.check_feature_cases(small_cases(), model)
    assert failures(results)


def test_chain_bound_grows_with_feature_size(model):
    small = model.chain_bound(np.ones(cbp.FEATURES, np.float32))
    large = model.chain_bound(np.full(cbp.FEATURES, 1e5, np.float32))
    assert small < cbp.CHAIN_INFORMATIVE < large
    assert math.isclose(large / small, (1e-6 + 1e-6 * 1e5) / 2e-6, rel_tol=1e-9)

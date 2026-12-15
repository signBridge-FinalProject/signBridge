"""SB-73 synthetic ordering check. Run from the repository root with Python and Node."""

import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ml" / "train"))
from train_baseline import clip_features


def check_clip(length, rng):
    points = rng.random((length, 1662), dtype=np.float32)
    mask = np.ones((length, 4), dtype=np.uint8)
    mask[::4, 0] = 0
    mask[1:6, 2] = 0
    mask[2:8, 3] = 0
    points[mask[:, 0] == 0, :132] = 0
    points[mask[:, 2] == 0, 1536:1599] = 0
    points[mask[:, 3] == 0, 1599:] = 0

    def group(values, stride, present):
        if not present:
            return []
        return [[{"x": float(x), "y": float(y)} for x, y in values.reshape(-1, stride)[:, :2]]]

    frames = [
        {
            "poseLandmarks": group(row[:132], 4, flags[0]),
            "leftHandLandmarks": group(row[1536:1599], 3, flags[2]),
            "rightHandLandmarks": group(row[1599:], 3, flags[3]),
        }
        for row, flags in zip(points, mask)
    ]
    output = subprocess.check_output(
        ["node", "--input-type=module", "-e", """
        import { readFileSync } from 'node:fs'
        import { extractFeatures } from './frontend/src/recognition/features.js'
        const frames = JSON.parse(readFileSync(0, 'utf8'))
        console.log(JSON.stringify([...extractFeatures(frames)]))
        """],
        cwd=ROOT, input=json.dumps(frames), text=True,
    )
    actual = np.array(json.loads(output))
    expected = clip_features(points, mask)
    assert actual.shape == expected.shape == (1568,)
    np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-6)
    print(f"T={length}: max absolute error {np.max(np.abs(actual - expected)):.9g}")


if __name__ == "__main__":
    rng = np.random.default_rng(73)
    for length in (1, 2, 9, 16, 37):
        check_clip(length, rng)

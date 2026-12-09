"""Tests for filter_demo.py (SB-65). Uses the committed SB-49 aggregates only."""

import contextlib
import csv
import io
import shutil
import tempfile
import unittest
from pathlib import Path

import filter_demo

EVIDENCE = filter_demo.DEFAULT_EVIDENCE


def run(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = filter_demo.main(list(args))
    return rc, buf.getvalue()


class FilterDemoTest(unittest.TestCase):
    def test_committed_evidence_matches_sb65_figures(self):
        rc, out = run("--evidence", str(EVIDENCE))
        self.assertEqual(rc, 0, out)
        self.assertIn("3,126 colour clips measured -> 1,506 selected (train 800, validation 386, test 320)", out)
        self.assertIn("quality-based exclusion removed 12", out)
        self.assertIn("removed 1,608 clips that passed every threshold", out)
        self.assertIn("test: kept in full for the selected classes (320 of 320)", out)

    def test_figures(self):
        summary, classes, run_json = filter_demo.load(EVIDENCE)
        f = filter_demo.split_figures(summary, classes)
        self.assertEqual([f[s]["selected"] for s in filter_demo.SPLITS], [800, 386, 320])
        self.assertEqual(sum(f[s]["measured"] for s in filter_demo.SPLITS), 3126)
        self.assertEqual(f["train"]["excluded_quality"], 12)
        self.assertEqual(f["train"]["limit_removed"], 1608)
        self.assertEqual(filter_demo.check(f, run_json), [])

    def test_class_table_has_no_names(self):
        rc, out = run("--evidence", str(EVIDENCE), "--class-table")
        self.assertEqual(rc, 0)
        class_rows = [ln for ln in out.splitlines() if ln.startswith("train ") and "->" in ln]
        self.assertEqual(len(class_rows), 20)

    def test_tampered_evidence_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "SB-49"
            shutil.copytree(EVIDENCE, dst)
            path = dst / "class-summary.csv"
            with open(path, newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            rows[0]["selected"] = str(int(rows[0]["selected"]) - 1)
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
                w.writeheader()
                w.writerows(rows)
            rc, out = run("--evidence", str(dst))
            self.assertEqual(rc, 1)
            self.assertIn("class-summary.csv totals differ", out)


if __name__ == "__main__":
    unittest.main()

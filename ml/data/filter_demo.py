"""Before-and-after walkthrough of the SB-49 filtering run (Jira SB-65).

Reads only the committed SB-49 aggregate files (no videos, labels or sample
IDs), checks that they agree with each other and prints the before/after
counts in the order used in the demo:

    python ml/data/filter_demo.py [--evidence docs/datasets/SB-49] [--class-table]

Exit status 0 when all consistency checks pass, 1 otherwise. Standard library
only, so it runs without the SB-49 requirements.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

DEFAULT_EVIDENCE = Path(__file__).resolve().parents[2] / "docs" / "datasets" / "SB-49"
SPLITS = ("train", "validation", "test")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load(evidence):
    evidence = Path(evidence)
    summary = {r["split"]: r for r in read_csv(evidence / "summary.csv")}
    classes = read_csv(evidence / "class-summary.csv")
    run = json.loads((evidence / "run.json").read_text(encoding="utf-8"))
    return summary, classes, run


def as_int(value):
    return int(value) if str(value).strip() else 0


def split_figures(summary, classes):
    """Per split: measured, excluded by quality, removed by the per-class limit, selected."""
    out = {}
    for split in SPLITS:
        s = summary[split]
        rows = [r for r in classes if r["split"] == split]
        measured = as_int(s["measured"])
        excluded = as_int(s["excluded_by_threshold"]) + as_int(s["missing_colour"]) + as_int(s["unreadable"])
        out[split] = {
            "measured": measured,
            "excluded_quality": excluded,
            "passing": measured - excluded,
            "limit_removed": as_int(s["passing_not_selected"]),
            "selected": as_int(s["selected"]),
            "quality_selection": s["quality_selection"],
            "exclusions_by_measure": s["exclusions_by_measure"] or "-",
            "classes": len(rows),
            "class_before": sum(as_int(r["before"]) for r in rows),
            "class_excluded": sum(as_int(r["excluded"]) for r in rows),
            "class_selected": sum(as_int(r["selected"]) for r in rows),
            "max_class_before": max((as_int(r["before"]) for r in rows), default=0),
        }
    return out


def check(figures, run, classes=None):
    """Consistency checks between the three files. Returns a list of problems.

    With ``classes`` (the class-summary.csv rows) the per-class rows are also checked
    against run.json: every chosen class exactly once per split, and the per-class limit.
    """
    problems = []
    limit = run["parameters"]["samples_per_class"]
    n_classes = len(run["chosen_class_ids"])
    if classes is not None:
        problems += check_classes(classes, run)
    for split, f in figures.items():
        if f["passing"] - f["limit_removed"] != f["selected"]:
            problems.append(f"{split}: measured - excluded - not needed != selected")
        if (f["class_before"], f["class_excluded"], f["class_selected"]) != (f["measured"], f["excluded_quality"], f["selected"]):
            problems.append(f"{split}: class-summary.csv totals differ from summary.csv")
        if f["classes"] != n_classes:
            problems.append(f"{split}: {f['classes']} classes in class-summary.csv, run.json lists {n_classes}")
        if split in run["parameters"]["no_quality_selection"]:
            if f["quality_selection"] != "no" or f["selected"] != f["measured"] or f["limit_removed"]:
                problems.append(f"{split}: listed as kept whole but not all measured clips were selected")
        elif f["selected"] > limit * n_classes:
            problems.append(f"{split}: more than {limit} per class selected")
    return problems


def check_classes(classes, run):
    """Per-class checks: class IDs match run.json and selection follows the per-class limit."""
    problems = []
    p = run["parameters"]
    limit = p["samples_per_class"]
    chosen = sorted(int(c) for c in run["chosen_class_ids"])
    for split in SPLITS:
        rows = [r for r in classes if r["split"] == split]
        ids = [as_int(r["class_id"]) for r in rows]
        missing = sorted(set(chosen) - set(ids))
        extra = sorted(set(ids) - set(chosen))
        duplicated = sorted({i for i in ids if ids.count(i) > 1})
        if missing or extra or duplicated:
            problems.append(f"{split}: class IDs differ from run.json chosen_class_ids "
                            f"(missing {missing}, extra {extra}, duplicated {duplicated})")
        for r in rows:
            cid, selected = r["class_id"], as_int(r["selected"])
            available = as_int(r["before"]) - as_int(r["excluded"])
            if split in p["no_quality_selection"]:
                if selected != available:
                    problems.append(f"{split} class {cid}: selected {selected}, expected {available}")
            elif selected > limit:
                problems.append(f"{split} class {cid}: selected {selected} exceeds the per-class limit {limit}")
            elif selected != min(limit, available):
                problems.append(f"{split} class {cid}: selected {selected}, expected {min(limit, available)}")
    return problems


def print_walkthrough(figures, run, classes, class_table):
    p = run["parameters"]
    limit = p["samples_per_class"]
    print(f"SB-49 run: {run['run_at']}  script: {run['script']}")
    print(f"classes: {len(run['chosen_class_ids'])} (IDs {', '.join(map(str, run['chosen_class_ids']))})")
    print(f"per-class limit: {limit}   kept whole (no quality selection): {', '.join(p['no_quality_selection'])}")
    print(f"thresholds: frames>={p['min_frames']}, brightness {p['min_brightness']}-{p['max_brightness']}, "
          f"contrast>={p['min_contrast']}, motion>={p['min_motion']}, frozen ratio<={p['max_frozen_ratio']}")
    print()
    header = f"{'split':<11}{'measured':>9}{'quality-excl':>14}{'passing':>9}{'limit-removed':>15}{'selected':>10}  exclusions"
    print(header)
    print("-" * len(header))
    tot = dict.fromkeys(("measured", "excluded_quality", "passing", "limit_removed", "selected"), 0)
    for split, f in figures.items():
        excl = "not applied" if split in p["no_quality_selection"] else f"{f['excluded_quality']:,}"
        print(f"{split:<11}{f['measured']:>9,}{excl:>14}{f['passing']:>9,}"
              f"{f['limit_removed']:>15,}{f['selected']:>10,}  {f['exclusions_by_measure']}")
        for k in tot:
            tot[k] += f[k]
    print(f"{'total':<11}{tot['measured']:>9,}{tot['excluded_quality']:>14,}{tot['passing']:>9,}"
          f"{tot['limit_removed']:>15,}{tot['selected']:>10,}")
    print()
    parts = ", ".join("{} {:,}".format(s, figures[s]["selected"]) for s in SPLITS)
    print(f"before -> after: {tot['measured']:,} colour clips measured -> {tot['selected']:,} selected ({parts})")
    print(f"quality-based exclusion removed {tot['excluded_quality']}; "
          f"the per-class limit of {limit} removed {tot['limit_removed']:,} clips that passed every threshold")
    for split in SPLITS:
        f = figures[split]
        if split in p["no_quality_selection"]:
            print(f"{split}: kept in full for the selected classes ({f['selected']} of {f['measured']})")
        elif f["limit_removed"] == 0:
            print(f"{split}: no class had more than {limit} passing clips (largest class {f['max_class_before']}), so nothing was cut")
    if class_table:
        print()
        print(f"{'split':<11}{'class':>6}{'before':>8}{'excluded':>10}{'selected':>10}{'signers':>12}")
        for r in classes:
            print(f"{r['split']:<11}{r['class_id']:>6}{r['before']:>8}{r['excluded']:>10}{r['selected']:>10}"
                  f"{r['signers_before'] + '->' + r['signers_selected']:>12}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--evidence", default=str(DEFAULT_EVIDENCE), help="folder with the SB-49 aggregate files")
    ap.add_argument("--class-table", action="store_true", help="also print the per-class rows")
    a = ap.parse_args(argv)
    summary, classes, run = load(a.evidence)
    figures = split_figures(summary, classes)
    print_walkthrough(figures, run, classes, a.class_table)
    problems = check(figures, run, classes)
    print()
    if problems:
        for msg in problems:
            print("CHECK FAILED:", msg)
        return 1
    print("checks: summary.csv, class-summary.csv and run.json agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())

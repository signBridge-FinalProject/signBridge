"""Per-hand presence states, transition events and expected-vs-observed files (Jira SB-66).

Definitions (per hand, per frame; derived only from that frame's SB-50 mask
value and the hand's mask history):

- missing: mask = 0.
- visible: mask = 1.
- lost (event): the first missing frame after a visible frame.
- restored (event): the first visible frame after one or more missing frames
  that followed an earlier visible frame.
- first_detection (event): the first visible frame of a hand that was never
  visible before (not a restore).

These states are only used for labels, logs and checks. Drawing stays
stateless: what is drawn on frame i depends only on keypoints[i] and mask[i].

The module needs numpy and the standard library only. Run as a script it
writes an expected-states file for a real clip from the .npz mask alone:

    python ml/eval/hand_states.py --landmarks CLIP.npz --write-expected OUT.json

The output path goes through the same repository guard as
``visualize_landmarks.py`` and an existing file is never overwritten.
"""

import argparse
import json
import sys
from pathlib import Path

HAND_GROUPS = ("left_hand", "right_hand")
VISIBLE, MISSING = "visible", "missing"
LOST, RESTORED, FIRST_DETECTION = "lost", "restored", "first_detection"
EVENTS = (LOST, RESTORED, FIRST_DETECTION)
EXPECTED_FORMAT = "sb66-hand-states-expected/1"
ROW_KEYS = ("frame", "hand", "mask", "state", "event", "drawn")


class StatesError(Exception):
    """Problem with a mask or an expected-states file (clear message, exit 1)."""


def hand_states(mask_values):
    """[(state, event)] per frame for one hand's mask column.

    ``event`` is "" on frames without an event.
    """
    out = []
    seen = False      # has the hand been visible at any earlier frame?
    prev = None       # was it visible on the previous frame?
    for value in mask_values:
        v = int(value)
        if v not in (0, 1):
            raise StatesError(f"mask values must be 0 or 1, got {v}")
        visible = v == 1
        if visible:
            if not seen:
                event = FIRST_DETECTION
            elif prev is False:
                event = RESTORED
            else:
                event = ""
        else:
            event = LOST if prev is True else ""
        out.append((VISIBLE if visible else MISSING, event))
        seen = seen or visible
        prev = visible
    return out


def mask_order_column(meta, hand):
    order = meta.get("mask_order") or meta.get("concat_order")
    if not order or hand not in order:
        raise StatesError(f"group {hand!r} not in meta mask_order {order}")
    return order.index(hand)


def states_by_hand(mask, meta, n_frames):
    """{hand: [(state, event)] for frames 0..n_frames-1}."""
    return {hand: hand_states(mask[:n_frames, mask_order_column(meta, hand)])
            for hand in HAND_GROUPS}


def transition_events(states):
    """[{hand, event, frame}] for every event, ordered by frame then hand."""
    events = [{"hand": hand, "event": ev, "frame": i}
              for hand in HAND_GROUPS for i, (_, ev) in enumerate(states[hand]) if ev]
    return sorted(events, key=lambda e: (e["frame"], HAND_GROUPS.index(e["hand"])))


def label_text(state, event):
    """What the frame label shows for one hand: the event if any, else the state."""
    return event or state


# --------------------------------------------------------------------------
# Expected-states files
# --------------------------------------------------------------------------

def expected_rows(masks, events=None):
    """Expected rows from per-hand mask lists.

    ``masks`` is {hand: [0/1 per frame]}. ``events`` optionally gives the
    expected (state, event) pairs per hand written by hand (the fixture
    specification); otherwise they are derived from the masks.
    """
    n = len(masks[HAND_GROUPS[0]])
    rows = []
    for i in range(n):
        for hand in HAND_GROUPS:
            m = int(masks[hand][i])
            state, event = (events[hand][i] if events else hand_states(masks[hand])[i])
            rows.append({"frame": i, "hand": hand, "mask": m, "state": state,
                         "event": event, "drawn": state == VISIBLE})
    return rows


def expected_document(video, rows, source):
    n = len({r["frame"] for r in rows})
    return {"format": EXPECTED_FORMAT, "video": video, "n_frames": n,
            "source": source, "rows": rows}


def _check_row(k, row, n_frames):
    if not isinstance(row, dict) or set(row) != set(ROW_KEYS):
        raise StatesError(f"expected row {k} must have exactly the keys {list(ROW_KEYS)}")
    frame, hand = row["frame"], row["hand"]
    if not (isinstance(frame, int) and not isinstance(frame, bool) and 0 <= frame < n_frames):
        raise StatesError(f"expected row {k}: frame must be an integer in 0..{n_frames - 1}")
    if hand not in HAND_GROUPS:
        raise StatesError(f"expected row {k}: hand must be one of {list(HAND_GROUPS)}")
    if row["mask"] not in (0, 1) or isinstance(row["mask"], bool):
        raise StatesError(f"expected row {k}: mask must be 0 or 1")
    if row["state"] not in (VISIBLE, MISSING):
        raise StatesError(f"expected row {k}: state must be 'visible' or 'missing'")
    if row["event"] not in ("",) + EVENTS:
        raise StatesError(f"expected row {k}: event must be '' or one of {list(EVENTS)}")
    if not isinstance(row["drawn"], bool):
        raise StatesError(f"expected row {k}: drawn must be a JSON boolean")


def load_expected(path):
    """Read and strictly validate an expected-states file."""
    path = Path(path)
    try:
        with path.open(encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        raise StatesError(f"expected file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise StatesError(f"expected file {path} is not valid JSON: {exc}") from None
    want = {"format", "video", "n_frames", "source", "rows"}
    if not isinstance(doc, dict) or set(doc) != want:
        raise StatesError(f"expected file {path} must be an object with keys {sorted(want)}")
    if doc["format"] != EXPECTED_FORMAT:
        raise StatesError(f"expected file {path}: format must be {EXPECTED_FORMAT!r}")
    n = doc["n_frames"]
    if not (isinstance(n, int) and not isinstance(n, bool) and n > 0):
        raise StatesError(f"expected file {path}: n_frames must be a positive integer")
    rows = doc["rows"]
    if not isinstance(rows, list) or len(rows) != n * len(HAND_GROUPS):
        raise StatesError(f"expected file {path}: rows must list every frame and hand "
                          f"({n * len(HAND_GROUPS)} rows)")
    for k, row in enumerate(rows):
        _check_row(k, row, n)
    keys = {(r["frame"], r["hand"]) for r in rows}
    if len(keys) != len(rows):
        raise StatesError(f"expected file {path}: duplicate frame/hand rows")
    return doc


def compare_expected(expected_doc, observed_rows):
    """Row-by-row comparison of expected and observed state, event and drawn.

    Returns (rows, summary). Each row has the expected and observed values and
    "PASS" or "FAIL".
    """
    observed = {(r["frame"], r["hand"]): r for r in observed_rows}
    out = []
    for e in sorted(expected_doc["rows"],
                    key=lambda r: (r["frame"], HAND_GROUPS.index(r["hand"]))):
        o = observed.get((e["frame"], e["hand"]))
        exp = {k: e[k] for k in ("mask", "state", "event", "drawn")}
        obs = {k: o[k] for k in ("mask", "state", "event", "drawn")} if o else None
        out.append({"frame": e["frame"], "hand": e["hand"], "expected": exp,
                    "observed": obs, "result": "PASS" if obs == exp else "FAIL"})
    n_fail = sum(r["result"] == "FAIL" for r in out)
    summary = {"rows": len(out), "pass": len(out) - n_fail, "fail": n_fail}
    return out, summary


def summary_line(name, summary):
    return (f"{name}: {summary['rows']} rows, {summary['pass']} PASS, "
            f"{summary['fail']} FAIL")


def _cell(values):
    if values is None:
        return "(no observed row)"
    drawn = "drawn" if values["drawn"] else "not drawn"
    return f"mask {values['mask']}, {values['event'] or values['state']}, {drawn}"


def expected_vs_observed_markdown(video, run_id, source, rows, summary):
    lines = [f"# Expected vs observed: {video}", "",
             f"- Run: `{run_id}`",
             f"- Expected values from: {source}",
             "- Observed values from: the renderer's own record of what it drew",
             f"- **{summary_line('Summary', summary)}**", "",
             "| Frame | Hand | Expected | Observed | Result |",
             "|---:|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['frame']} | {r['hand']} | {_cell(r['expected'])} | "
                     f"{_cell(r['observed'])} | {r['result']} |")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# Command line: expected file for a real clip from its .npz mask
# --------------------------------------------------------------------------

def write_expected_from_npz(npz_path, out_path):
    """Write the expected file for ``npz_path``. Returns 0, or 2 if refused."""
    import visualize_landmarks as vl  # output guard; imported here to avoid a cycle
    from extract_landmarks import read_npz

    npz_path, out_path = Path(npz_path), Path(out_path)
    if not npz_path.is_file():
        raise StatesError(f"landmark file not found: {npz_path}")
    _, mask, meta = read_npz(npz_path)
    if meta.get("layout_name") != vl.EXPECTED_LAYOUT:
        raise StatesError(f"layout_name is {meta.get('layout_name')!r}, expected "
                          f"{vl.EXPECTED_LAYOUT!r} (SB-50 legacy Holistic files only)")
    if out_path.exists() or out_path.is_symlink():
        raise StatesError(f"{out_path} already exists; choose a new file name")
    dests = [(p, True) for p in reversed(out_path.parents) if not p.exists()]
    dests.append((out_path, False))
    unsafe = vl.unsafe_destinations(dests)
    if unsafe:
        print("ERROR: refusing to write a dataset-derived file inside a git working tree "
              "(not gitignored there). Nothing was created.", file=sys.stderr)
        for resolved, root in unsafe:
            print(f"  {resolved}  (checkout: {root})", file=sys.stderr)
        return 2
    n = int(mask.shape[0])
    masks = {h: [int(v) for v in mask[:, mask_order_column(meta, h)]] for h in HAND_GROUPS}
    doc = expected_document(meta.get("video") or npz_path.with_suffix(".mp4").name,
                            expected_rows(masks),
                            f"SB-50 mask of {npz_path.name} ({n} frames)")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("x", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    events = transition_events({h: [(r["state"], r["event"]) for r in doc["rows"]
                                    if r["hand"] == h] for h in HAND_GROUPS})
    print(f"Expected states for {doc['video']}: {n} frames, {len(events)} events")
    for e in events:
        print(f"  {e['hand']:<10} {e['event']:<15} frame {e['frame']}")
    print(f"Written: {out_path}")
    return 0


def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="Write the expected per-hand states of a clip from its SB-50 .npz mask (SB-66)")
    ap.add_argument("--landmarks", required=True, help="SB-50 .npz file")
    ap.add_argument("--write-expected", dest="write_expected", required=True,
                    help="new JSON file to write (outside the repository or gitignored)")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        return write_expected_from_npz(args.landmarks, args.write_expected)
    except (StatesError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

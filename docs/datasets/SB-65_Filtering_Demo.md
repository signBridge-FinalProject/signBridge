# SB-65 — Before-and-After AUTSL Filtering Demo

- **Jira:** [SB-65](https://el-dili.atlassian.net/browse/SB-65) (1 SP)
- **Owner:** KUTAY (Jira assignee)
- **Source:** [SB-49](SB-49_Quality_Filter_and_Subset.md) full run of 27 November 2026 (run by Ceren Bilgenoğlu on the SB-46 verified copy) and its committed aggregates in [`SB-49/`](SB-49/)
- **Requested in:** [Sprint 4 Review – Advisor Feedback](https://el-dili.atlassian.net/wiki/spaces/SIGNBRIDGE/pages/35553282): show how the script selects clips and the before/after counts
- **Prepared:** 9 December 2026. No script was re-run on videos for this demo; every number comes from the committed SB-49 evidence.

## 1. What the demo shows

A short walkthrough (about five minutes) of how the SB-49 script turns the labelled AUTSL clips of 20 example classes into the selected subset, using only shareable aggregate files. Anyone with the repository can repeat it; no video, label file or class list is needed.

| Item | Where |
|---|---|
| Selection script | [`ml/data/select_subset.py`](../../ml/data/select_subset.py) (SB-49) |
| Run parameters and input hashes | [`SB-49/run.json`](SB-49/run.json) |
| Counts per split | [`SB-49/summary.csv`](SB-49/summary.csv) |
| Counts per class and split | [`SB-49/class-summary.csv`](SB-49/class-summary.csv) |
| Distribution of each quality measure | [`SB-49/quality-distribution.csv`](SB-49/quality-distribution.csv) |
| Demo helper | [`ml/data/filter_demo.py`](../../ml/data/filter_demo.py) (this issue): reads the files above, prints the before/after table and checks that the three files agree |

The 20 classes are the SB-48 found and candidate classes. They are an example set, not an approved vocabulary.

## 2. Steps to repeat the walkthrough (AC-4)

Requirements: a clone of the repository and Python 3.11 or later. No packages to install.

```powershell
git checkout main
git pull
python ml/data/filter_demo.py
python ml/data/filter_demo.py --class-table   # optional: one row per class and split
```

The command ends with `checks: summary.csv, class-summary.csv and run.json agree` and exit code 0. If the files were changed so that they disagree, it prints `CHECK FAILED` and exits with 1. The checks also require every class in `run.json` to appear exactly once per split, and each class to stay within the per-class limit where the limit applies.

Tests (standard library only): `cd ml/data` then `python -m unittest test_filter_demo -v` (6 tests).

### Walkthrough order

1. **The script and its parameters (AC-1).** Open `run.json`: script `ml/data/select_subset.py`, 20 class IDs, `samples_per_class` 40, test split listed under `no_quality_selection`, thresholds (frames ≥ 16, brightness 30–225, contrast ≥ 15, motion ≥ 0.5, frozen-frame ratio ≤ 0.5). The SHA-256 values identify the label files and the private manifest the run used. The command itself is in SB-49 section 2.
2. **Before.** 3,126 colour clips of the 20 classes were measured: 2,420 train, 386 validation, 320 test. (All 226 classes together have 36,302 labelled samples; the 20-class choice comes before filtering.)
3. **Quality-based exclusion.** 12 train clips failed a threshold, all by low motion. Nothing failed in validation; quality exclusion was not applied to test.
4. **Per-class limit.** In train, every class still had more than 40 passing clips, so the limit kept 40 per class and left 1,608 passing clips unselected. In validation no class had more than 20 clips, so the limit removed nothing.
5. **After.** 1,506 selected: 800 train, 386 validation, 320 test.
6. **Limitations.** Low motion does not prove a clip is broken (SB-49 section 7.3).

## 3. Before and after (AC-2)

Output of `python ml/data/filter_demo.py` on 9 December 2026:

| Split | Measured (before) | Excluded by quality | Passing | Not selected (per-class limit) | **Selected (after)** |
|---|---:|---:|---:|---:|---:|
| Train | 2,420 | 12 (motion) | 2,408 | 1,608 | **800** |
| Validation | 386 | 0 | 386 | 0 | **386** |
| Test | 320 | not applied | 320 | 0 | **320** |
| **Total** | **3,126** | **12** | **3,114** | **1,608** | **1,506** |

Train: 20 classes × 40 = 800. The 12 motion exclusions are in classes 24 (4), 172 (3), 164 (2), 185 (2) and 147 (1); every class still reached 40. All 31 training signers remain in the subset; classes 24 and 172 each lose one signer.

## 4. Quality exclusion versus the per-class limit (AC-3)

These are two different steps and should not be presented as one "filter":

| | Quality-based exclusion | Per-class selection limit |
|---|---|---|
| Question | Is the clip technically usable (decodable, long enough, not too dark, flat, frozen or still)? | How many clips per sign do we keep? |
| Rule | Fixed thresholds on measured values; a clip that fails any is excluded with the reason recorded | At most `--samples-per-class` (40) per class and split, chosen by quality score with signers taken in turn |
| Effect in this run | 12 train clips removed (all low motion) | 1,608 train clips removed, **all of which passed every threshold** |
| Applied to test | No | No |

So almost all of the reduction (1,608 of 1,620 removed clips) comes from the limit, not from quality. The limit follows the advisor's request to cap copies per sign; it balances classes and keeps the subset small. Unselected clips are not judged bad.

**Test split.** For the selected classes the test split was retained in full: 320 of 320 clips, with no quality-based exclusion and no per-class limit. Filtering test clips by quality would make later evaluation easier than real use. Its quality values were still measured (lowest motion 0.493, so at least one test clip would have failed the motion threshold had it been applied).

## 5. Data handling

The walkthrough uses only the four committed aggregate files. They contain class IDs and counts, no sample IDs and no class names. The private `manifest.csv` and `quality.csv` stay on the computer that holds the verified copy (SB-16, SB-46). Nothing new derived from the dataset was added in this issue.

## 6. Limits

- The numbers describe one run on 20 example classes with default thresholds. Another class set or threshold changes them; the team has not decided on `--min-motion` yet (SB-49 section 7.3).
- The demo shows counts. It does not show that the selected clips contain correct signs or that MediaPipe can track them (SB-62 covers landmark extraction for three pilot classes).
- `filter_demo.py` checks that the aggregate files agree with each other and with the run parameters. It cannot check them against the private manifest; the SHA-256 in `run.json` is the link to that file.

## 7. Acceptance criteria

| Criterion | Status | Evidence |
|---|---|---|
| AC-1 script, parameters, aggregate results identified | Done, for review | Sections 1 and 2 (step 1) |
| AC-2 before/after counts for the 20 classes | Done, for review | Section 3: 3,126 → 1,506 (800 / 386 / 320) |
| AC-3 quality exclusion vs per-class limit; test kept in full | Done, for review | Section 4 |
| AC-4 repeatable by a teammate without restricted videos | Done, for review | Section 2; `filter_demo.py` and tests use committed aggregates only |
| AC-5 branch `SB-65`, commits, PR | Pending | GitHub |
| AC-6 approval, checks, merge | Pending | GitHub |
| AC-7 Confluence and Jira links | Pending | Confluence / Jira |

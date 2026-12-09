# SB-62: Real AUTSL landmarks for the three-sign pilot

On 7 December 2026, Ceren's local run produced landmark files for all 365 training and 58 validation clips. No test clip was read. One training clip needs a data-quality flag; all 58 validation clips matched their source-reported frame counts.

## Selection and extraction

Following [SB-60](https://el-dili.atlassian.net/browse/SB-60) and the scope agreed with Kutay for [SB-64](https://el-dili.atlassian.net/browse/SB-64), select every labelled colour video for HASTANE (83), DOKTOR (52) and YARDIM (211) from the original training and validation splits of the [SB-46 verified copy](https://el-dili.atlassian.net/browse/SB-46). Preserve split assignments and verify that signer sets do not overlap. No per-class cap was used for extraction. The 120-clip training subset is a downstream selection.

A reproducible way to filter the pilot classes before extraction is to select rows from the normalised headerless `sample_id,class_id` label file, then keep only matching colour videos for each split:

```python
# labels maps sample IDs to class IDs for this split.
# color_videos contains *_color.mp4 paths from the same split.
allowed = {52, 83, 211}
selected_labels = {sid: cid for sid, cid in labels.items() if cid in allowed}
selected_videos = [
    path for path in color_videos
    if sample_id_from_filename(path.name) in selected_labels
]
```

Stage only `selected_videos` in a private folder for that split, and write the corresponding filtered labels CSV. Then run the extractor on each staging folder, for example in PowerShell (replace `<private>` with the authorised local data root):

```powershell
python ml/eval/extract_landmarks.py --videos "<private>\selected\train" --glob "*_color.mp4" --labels "<private>\selected\train-labels.csv" --split train --out "<private>\landmarks\train"
python ml/eval/extract_landmarks.py --videos "<private>\selected\val" --glob "*_color.mp4" --labels "<private>\selected\val-labels.csv" --split val --out "<private>\landmarks\val"
```

The extractor processes every matching file in `--videos`; `--labels` adds class metadata and does not filter the input videos. Keep the staging folders and label files outside Git.

The run used the [SB-50 extractor](../../ml/eval/extract_landmarks.py) with Python 3.11.9 and MediaPipe Holistic 0.10.9 on Windows. Each compressed NumPy file contains 1,662 feature values per decoded frame (pose, face and two hands) and four presence flags. Missing groups are zero-filled and identified by the mask.

## Results and checks

| Class | Train: OK / attempted | Validation: OK / attempted | Failed |
|---|---:|---:|---:|
| DOKTOR (52) | 112 / 112 | 18 / 18 | 0 |
| HASTANE (83) | 126 / 126 | 20 / 20 | 0 |
| YARDIM (211) | 127 / 127 | 20 / 20 | 0 |

[Machine-readable counts](SB-62/clip-counts.csv). The local runner reopened each output and checked its sample ID, split and class against the selected label row, positive frame count, feature shape (T, 1662), mask shape (T, 4), finite coordinates and binary mask values. The extractor tests also passed locally: 24 tests. These checks do not measure recognition accuracy.

**Frame counts:** 364/365 train and 58/58 validation clips matched the decoder's reported frame count. One DOKTOR training clip reports 61 frames; 46 were decoded and written. MPEG decoding warnings appeared during the batch but were not traced to a specific frame. Source playback showed the hands lowering at the end. Which frames are represented in the shorter sequence remains unresolved. The output was retained and flagged; no clip was discarded as unusable.

**Hand detection:** Across all 423 clips, at least one hand was detected in **25,409 of 27,125 decoded frames (93.67%)**. The denominator counts frames actually extracted, including the 46 available frames from the flagged clip. Percentages use summed frame counts from the local aggregate CSV.

| Class | Train: frames with a hand / decoded | Validation: frames with a hand / decoded |
|---|---:|---:|
| DOKTOR (52) | 6,797 / 7,038 (96.58%) | 1,109 / 1,115 (99.46%) |
| HASTANE (83) | 8,408 / 9,273 (90.67%) | 1,333 / 1,453 (91.74%) |
| YARDIM (211) | 6,716 / 7,138 (94.09%) | 1,046 / 1,108 (94.40%) |
| All three classes | 21,921 / 23,449 (93.48%) | 3,488 / 3,676 (94.89%) |

The separate six-clip smoke check recorded 349/367 frames (95.1%) with at least one hand and a longest gap of four frames with neither hand detected. Hand presence measures detector coverage; it does not establish landmark accuracy or correct sign recognition.

## SB-64 handoff (authorised environment only)

1. Keep the private index next to the train and val output directories so relative paths resolve. Read successful rows and load their NumPy files with allow_pickle=False. Match by split and sample ID; confirm the stored class and split agree with the index.
2. For the smaller experiment, intersect the training rows with the selected training IDs in the private [SB-49 manifest](https://el-dili.atlassian.net/browse/SB-49). Expect 120 unique matches (40 per class); do not substitute the first 120 rows. For the larger experiment start from all 365 training rows. Use the same 58 validation IDs both times.
3. Identify the flagged training row privately by comparing source-reported and extracted frame counts. Record whether it is in the 120 subset. Apply the same inclusion policy in both experiments and record the actual numbers used. Keep the test split untouched.

Private transfer to Kutay and receipt are pending. Only aggregate evidence belongs in Git or Jira; do not attach recordings, source labels, example IDs, the private index or landmark arrays.

[Jira SB-62](https://el-dili.atlassian.net/browse/SB-62) · [Sprint 5 plan](https://el-dili.atlassian.net/wiki/spaces/SIGNBRIDGE/pages/35848205)

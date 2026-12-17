# SB-75: Measure Early Recognition on a New Person

- **Jira:** [SB-75](https://el-dili.atlassian.net/browse/SB-75)
- **Target date:** 16 December 2026 (Europe/Istanbul)
- **Planned reviewer:** Barış
- **Depends on:** [SB-83](SB-83_Model_Environment_Handover.md)
- **Status:** Python pilot tooling and public record prepared; training-separation evidence, team decisions, browser measurement and independent review remain open.

## Objective

Measure early whether the existing three-class SB-64 logistic-regression model transfers to two people absent from training. This is a small, descriptive pilot, not a generalisation claim or a live-performance benchmark.

Classes: DOKTOR (52), HASTANE (83), YARDIM (211). The model is closed-set and always selects one of these labels. Scores are not calibrated confidence.

## Revised Pilot Scope

The exploratory revised scope is:

- Two eligible participants.
- Three attempts for DOKTOR, HASTANE and YARDIM per participant.
- Nine attempts per participant and 18 attempts total.
- Correct/incorrect/failed counts reported by pseudonymous participant and sign.
- Processing failures remain in the attempt denominator.

Use at least two team members absent from training. Collect at least three attempts for DOKTOR, HASTANE and YARDIM from each person, while keeping participant information and source recordings private. This is at least 18 attempts total for the two-person pilot. A 7/10 target was communicated to the team and remains a separate decision; it is not evaluable from one attempt per person/sign.

## Privacy and Ethics Gate

No participant testing begins without the applicable ethics approval and written informed consent. Keep identity mappings, source recordings, `.npz` files and private aggregates outside Git and public Jira/Confluence records.

The participant identity-to-pseudonym mapping must not be published. Public evidence contains only aggregate values and no participant names, filenames or source paths.

## Training-Separation Evidence

The runtime model handed over by SB-83 does not contain `train_sample_ids`, so it cannot prove that a participant is absent from training.

Verify exclusion privately with either:

- The original SB-64 `model.json` containing `train_sample_ids`, or
- A private training sample/signing ID list from the same source.

Record only `verified`, `not_verified` or `failed` in the public evidence. Do not invent signer IDs or infer exclusion from names.

## Python Measurement

Use the SB-83 legacy fallback environment and runtime model. The source model and recordings remain private.

```powershell
.\.venv-legacy-fallback\Scripts\python.exe ml\train\predict_video.py `
  --videos "<private>\P01\doktor_1.mp4" "<private>\P01\doktor_2.mp4" "<private>\P01\doktor_3.mp4" `
  "<private>\P01\hastane_1.mp4" "<private>\P01\hastane_2.mp4" "<private>\P01\hastane_3.mp4" `
  "<private>\P01\yardim_1.mp4" "<private>\P01\yardim_2.mp4" "<private>\P01\yardim_3.mp4" `
  "<private>\P02\doktor_1.mp4" "<private>\P02\doktor_2.mp4" "<private>\P02\doktor_3.mp4" `
  "<private>\P02\hastane_1.mp4" "<private>\P02\hastane_2.mp4" "<private>\P02\hastane_3.mp4" `
  "<private>\P02\yardim_1.mp4" "<private>\P02\yardim_2.mp4" "<private>\P02\yardim_3.mp4" `
  --model "<private>\runtime-model-sb64-all365-v1.json" `
  --out "<private>\sb75-pilot" --results-json --anonymise
```

Create a private attempt manifest with `attempt_index`, `participant_code`, `true_class` and `condition_code`. Summarise it with:

```powershell
.\.venv\Scripts\python.exe ml\train\summarize_new_person_eval.py `
  --manifest "<private>\attempts.csv" `
  --conditions "<private>\conditions.json" `
  --results "<private>\sb75-pilot\results.json" `
  --out "<private>\sb75-aggregate"
```

The summarizer rejects non-anonymised results, mismatched indexes, participant names in participant-code fields and repository output paths. It records failed extraction attempts in the denominator.

## Browser Follow-up

When SB-73, SB-74 and SB-85 are ready, repeat the same 18 source-attributed attempts through the local-video browser path at `/dahili/kayit`.

Before browser measurement:

1. Place `holistic_landmarker.task` in `frontend/public/models/` outside Git.
2. Run `npm --prefix frontend run prepare-assets` or `npm --prefix frontend run dev`.
3. Select the SB-83 runtime model JSON in the capture panel.
4. Upload each source-attributed video one at a time.
5. Record the browser environment, frame count, pose/hand coverage, predicted class and any processing failure.

Keep browser and Python results separate. Browser results do not replace Python evidence and Python evidence does not prove browser parity.

The browser model download is blocked in the current environment by repeated HTTPS reset failures. The pipeline is code/build-ready, but the browser task asset has not been obtained or measured.

## 7/10 Target and Team Decision

The 7/10 target is proposed, not guaranteed and not evaluable below 10 attempts per person/sign. The team must record its decision in Jira and Confluence:

- Treat 7/10 as only a future-target discussion, or
- Add more repeated attempts and revise AC-1, or
- Replace 7/10 with a separately approved threshold.

Do not report a three-attempt cell as a 7/10 result.

## Fallback

If UI browser measurement is unavailable, record an honestly labelled terminal/code-level execution:

> **SB-75 Python pipeline fallback; not browser/UI integration**

Do not show private paths, model contents, filenames, sample IDs or participant identities.

## Acceptance Criteria

| Criterion | Current status |
|---|---|
| AC-1 | At least two participants absent from training, and at least three attempts per sign per person, are required. Source-attributed eligibility and training exclusion remain not independently verified until source evidence is checked. |
| AC-2 | Private Python aggregation and synthetic tests are prepared; browser and public evidence remain separate. |
| AC-3 | 7/10 is not evaluable below 10 attempts per person/sign; team decision is pending. |
| AC-4 | Browser code is integrated and build-ready; model asset and real-device measurement are pending. |
| AC-5 | Terminal fallback instructions and privacy safeguards are prepared; an actual labelled fallback recording is pending. |

## Validation

Synthetic SB-75 tests cover fixed/zero attempts, index matching, anonymised output checks, private paths, unknown conditions and private aggregate shape.

Participant recordings, browser measurements and training-separation evidence are not synthetic and must not be invented or merged into test results.

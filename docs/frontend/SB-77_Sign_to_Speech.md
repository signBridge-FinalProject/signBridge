# SB-77 — Sign-to-speech integration

See the [pilot steps](../../frontend/README.md#sb-77-sign-to-speech-pilot).

## AC-1 — Partially verified

The live-camera demonstration was skipped for this revision. The local
video trials verified login, recognition, Turkish text editing and review,
explicit confirmation and Piper playback. Camera permission, live capture
and the full camera-to-speech flow remain unverified.

## Validation on 18 December 2026

Windows 11 AMD64, Node v24.14.0, Python 3.12.14, NumPy 2.3.5.
Base revision `adf9306` with local SB-77 changes. Tested features.js Git blob
`e46546810f5cd13c3084f63ff63864f40c6af11d`.

- `python ml/eval/check_browser_parity.py --groups features` passed 393/393
  required cases with a synthetic model. Two extreme-coordinate cases were
  informational. This run used Node and did not exercise the camera or Piper.
- In [SB-84 group F](SB-84_Python_Browser_Parity.md#6-differences-and-their-status),
  both implementations now reject non-finite pose z, pose visibility, hand z
  and face x. Face points are validated but never enter the model vector.
  The two remaining cases contain invalid stored values behind a missing-group
  mask. Browser frames carry empty arrays for those groups, so the browser
  cannot inspect those stored values. Python still rejects the source arrays.
- Both SB-83 files matched the published SHA-256 digests. With
  `SB74_HANDOVER_DIR` set, frontend `npm test` passed 65/65 tests. All nine
  private vectors matched the reference classes. Maximum absolute score
  difference was 3.33e-16. `npm run build` passed with a chunk size warning.
- `python ml/eval/check_browser_parity.py --handover <private-folder>`
  passed 793/793 required checks with the verified runtime model, plus two
  informational cases. No private landmark directory was supplied.
- The real Piper smoke test passed with the pinned Turkish voice. The three
  pilot words produced 22,050 Hz mono 16-bit WAVs. First request took 0.399 s.
  The separate SIGINT test was skipped on Windows. The preview route returned
  HTTP 200 and Piper reported ready for the preview origin. These checks did
  not exercise user confirmation or audible playback in the browser.

A regression test reproduced the misleading hand and pose warning for
invalid face coordinates. After the fix, extraction errors request a new
capture and the next valid clip succeeds. The capture notice explains
that face points are checked locally and excluded from classifier input.
The automated tests and build were rerun after these changes. The video
trials below predate the wording and retry changes.

## Demo decision and verification — 18 December 2026

[SB-76](../datasets/SB-76_Legacy_vs_Tasks_Extraction.md) found matching
predictions on 5/6 paired clips, including 3/3 native 1280×720 clips.
This measures agreement, not accuracy. SB-76 recommends legacy. For this
pilot we chose to keep the existing on-device MediaPipe Tasks path and
revalidate it on the demo computer. This preserves browser-only capture
and inference. The observed disagreement remains a risk. Numeric parity
on identical landmarks cannot establish extractor equivalence.

The local Holistic Landmarker bundle matched the SB-76 SHA-256
(`e2dab61191e2dcd0a15f943d8e3ed1dce13c82dfa597b9dd39f562975a50c3f8`).

## Local video trials on 18 December 2026

Playwright drove headless Chrome 159.0.8154.60 on the Windows machine
above, using the production preview, real login, local SB-83 model,
MediaPipe Tasks with WebGL2 and the ready Piper service. Six private MP4s
were opened through the local video picker in the same order in both runs.
Three were portrait and three were 1280×720. No webcam was used.

For each completed transfer the editor initially matched the prediction.
The test reviewed it, returned to editing, appended a period and reviewed
again. The original remained unchanged. No speech POST preceded confirmation.
Exactly one POST carried the edited text after confirmation. The UI reported
playback complete and new capture removed the result and editor. This checks
browser playback completion, not human listening quality.

Cells show the original prediction and processed frame count for completed
transfers, or the reason no result was transferred. Positions are local run
order only. No filename or dataset identifier is recorded.

The clip provider supplied the intended signs after the predictions were
recorded. Position 3 ("hasta yeri") maps to the pilot class HASTANE.

| Position | Intended sign | First full run | Second full run | Other attempts in order |
| --- | --- | --- | --- | --- |
| 1 | YARDIM | Too few frames | Too few frames | Yardım (32), too few frames, Yardım (27) |
| 2 | DOKTOR | Insufficient pose and hand overlap | Insufficient pose and hand overlap | Insufficient overlap three more times, then Hastane (46) with manual finish |
| 3 | HASTANE | Hastane (51) | Hastane (43) | — |
| 4 | YARDIM | Yardım (32) | Yardım (34) | — |
| 5 | DOKTOR | Hastane (16) | Yardım (28) | — |
| 6 | HASTANE | Doktor (34) | Doktor (38) | — |

Each full run completed 4/6 transfers. Across 19 captures including repeats,
11 reached playback. The last attempt at position 2 used **Bitti** before
the 7.32 s clip ended (4.37 s captured). All five full-length attempts failed
the existing overlap check. Thresholds were unchanged. Position 5 changed
class between runs.

Each full run had two correct predictions, two incorrect predictions and
two rejected captures. Among predictions, 2/4 (50%) matched the intended
sign. Correct recognition followed by playback occurred on 2/6 clips (33.3%)
per full run. Counting retries, 6 of 11 predictions matched and 8 of 19
captures produced no prediction. Only positions 1, 3 and 4 ever matched.
Neither DOKTOR clip yielded a correct prediction. Both DOKTOR playbacks
actually came from the HASTANE clip at position 6. These repeated trials
on six clips do not estimate general accuracy or live-camera performance.

Two additional attempts to open the first clip failed before capture during
MediaPipe startup. Chrome reported ERR_CACHE_WRITE_FAILURE on one occasion.
Waiting for worker activation allowed the next open. Before the second full
run, the install request policy changed to `no-store` to avoid a concurrent
HTTP cache write while still populating Cache Storage (worker source blob
`32a7b7fed9e5dc33ef034b17e7bf15157974df39`). Both subsequent fresh browser
sessions opened the model. The worker controlled the page and the HTML and
landmarker were present in Cache Storage. This limited retest cannot rule
out recurrence.

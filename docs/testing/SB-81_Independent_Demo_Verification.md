# SB-81 — Independent demo verification

## Environment

- SignBridge-TR local preview, Windows / Chrome, `http://127.0.0.1:4173/`.
- Tested revision reported from local checkout: `699953527103f736083b48db4509bbcb7de1c117` (SB-77 on main).
- The participant was confirmed by the tester to be outside training and did not implement the integrated flow. Exact OS/browser versions were not recorded. The designated demo computer is still to be agreed; Kutay's computer is the provisional candidate.

## Live recognition

Intended labels were supplied by the tester. Duplicate and overlapping recordings were excluded. Rejected captures count as attempts.

| Intended sign | Correct / attempts | Wrong | Rejected |
| --- | ---: | ---: | ---: |
| DOKTOR | 1/6 | 2 | 3 |
| HASTANE | 1/1 | 0 | 0 |
| YARDIM | 1/2 | 0 | 1 |
| Total | 3/9 (33.3%) | 2 | 4 |

Both incorrect predictions were HASTANE for intended DOKTOR. Different DOKTOR movements were tried; the precise variant per attempt was not recorded. These small repeated trials do not establish general accuracy.

## Audio timing

The tester confirmed audible output for the following trials. Screen-recording estimates use the visible button-disabled transition and recorded audio onset. DOM values measure click to the media `playing` event, which is a playback event and does not independently prove audible onset. These methods should not be pooled as identical measurements.

| Word | Attempt | Method | Time |
| --- | ---: | --- | ---: |
| YARDIM | 1 | Recording estimate | ~860 ms |
| YARDIM | 2 | Recording estimate | ~790 ms |
| YARDIM | 3 | Recording estimate | ~630 ms |
| HASTANE | 1 | DOM play() to playing only | 306.6 ms |
| HASTANE | 2 | DOM click to playing | 474.4 ms |
| HASTANE | 3 | Recording estimate | ~1080 ms |
| DOKTOR | 1 | Recording estimate | ~650 ms |
| DOKTOR | 2 | DOM click to playing | 812.3 ms |
| DOKTOR | 3 | DOM click to playing | 732.4 ms |

HASTANE 1 has no reliable full click-to-audio measurement and is excluded from full latency comparisons. Recording estimates are subject to frame timing, audio/video synchronization and threshold uncertainty. No acceptance threshold is asserted. Piper startup time (4.66 s) is separate.

## Keyboard and confirmation

| Check | Result |
| --- | --- |
| Tab through home navigation and mode links | Passed |
| Shift+Tab reverse navigation | Passed |
| Enter on focused navigation link and confirm button | Passed |
| No media/speech events before confirmation in live instrumented trials | Passed |
| Text-edit navigation and Stop button | Not tested |

An additional recording showed a confirmation followed by no audio and a return to the enabled button. The cause was not verified; it is excluded from latency trials.

## Findings and follow-up

- Reproduce DOKTOR classified as HASTANE and record expected/observed behavior, revision and environment.
- Retain rejected attempts and verify retry behavior.
- Kutay and the team will confirm the designated demo computer. His computer is the provisional candidate. Run the end-to-end listening test on the selected computer and record hardware and software versions.
- Obtain independent review from the planned reviewer Kutay or an authorized independent teammate.

Private recordings and model assets are excluded.

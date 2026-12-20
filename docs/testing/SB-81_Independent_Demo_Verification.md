# SB-81 — Independent demo verification

## Test context

Live-camera trials on Windows and Chrome used the integrated application at
`699953527103f736083b48db4509bbcb7de1c117` (SB-77 on main), with local
Piper speech. The participant was not an implementer of the integrated flow.
Training participation and use of the designated demo computer remain to be
confirmed. Exact OS and browser versions were not recorded.

## Results

Intended labels were supplied by the tester. Duplicate and overlapping
recordings were excluded. Rejected captures count as attempts.

| Intended sign | Correct / attempts | Wrong | Rejected |
| --- | ---: | ---: | ---: |
| DOKTOR | 1/6 | 2 | 3 |
| HASTANE | 1/1 | 0 | 0 |
| YARDIM | 1/2 | 0 | 1 |
| Total | 3/9 (33.3%) | 2 | 4 |

Five attempts produced a prediction. Three of those five matched the intended
sign. Both incorrect predictions were HASTANE for intended DOKTOR. Different
DOKTOR movements were tried; the precise variant per attempt was not recorded.
These small, repeated trials do not establish general accuracy.

## Audio and interaction

The tester reported audible speech immediately after confirmation. A timed
confirmation-to-audio measurement is still needed on the demo computer.
Piper startup time of 4.66 s is not speech latency.

## Findings and follow-up

- Reproduce DOKTOR classified as HASTANE and record expected and observed
  results with revision and environment.
- Four captures were rejected for insufficient hand/pose tracking. Retain
  rejected attempts in the results and verify retry behavior.
- Verify keyboard navigation, visible focus and Enter behavior.
- Confirm participant training independence, demo hardware and software
  versions. Measure confirmation-to-audio onset.
- Obtain independent review from the planned reviewer or another authorized
  independent teammate.

Private recordings and model assets are excluded.

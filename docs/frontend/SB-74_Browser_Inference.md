# SB-74 Browser Inference

## Implementation

The sign-to-voice flow loads the SB-83 runtime model from a user-selected local
JSON file. The browser verifies its SHA-256, schema, version, class order,
feature count and parameter dimensions before enabling capture. Model data,
captured landmarks and feature vectors remain in page memory; they are not
uploaded or committed to the repository.

Completed captures pass the SB-73 1,568-value feature vector to the browser
inference module. Scaling, logits and stable softmax use JavaScript float64
arithmetic. The result is one of DOKTOR, HASTANE or YARDIM in the handed-over
class order. The selected word can be edited; local Piper speech occurs only
after the user reviews and explicitly confirms the text.

The classifier is closed-set and always selects one of its three labels.
Softmax scores are not calibrated confidence, and this implementation does not
claim reliable rejection of unsupported signs.

## Input Checks

A capture must contain at least eight frames. At least half of its frames must
contain both pose and at least one hand detection; otherwise the capture is
rejected for retry. Synthetic unit tests cover the boundary: two of four usable
frames pass and one of four fails. This is an input-usability rule, not a
measured unknown-sign threshold.

After a prediction is transferred to editable speech text, starting a new
capture, resetting the capture, closing the source or changing the model clears
that result and unmounts the speech session. A dedicated regression test covers
transfer, a pending Piper request and subsequent capture invalidation; late
speech callbacks are ignored and stale text or audio is unavailable.

The supplied parity set includes fabricated numeric vectors, not representative
unsupported movements. No unsupported-sign threshold was added because no
representative negative movement examples were available. General unknown-sign
detection remains unsupported.

## Verification Evidence

Tested on Windows 11 Pro, Node.js 22.18.0 and npm 10.9.3, on base revision
`c9160a3` with the SB-74 changes uncommitted. The runtime model and parity files
were read from a private folder outside the repository; checksum validation
passed. No restricted clips, sample identifiers, or per-case values are
included here.

The nine SB-83 parity cases produced identical predicted classes in 9/9 cases.
Maximum absolute differences were 0 for scaled features, `3.55e-15` for logits,
and `3.33e-16` for scores, within the `1e-9` tolerance. The frontend suite
passed 62/62 tests, including the private parity and stale-transfer lifecycle
regression. The production build passed; Vite reported a bundle-size advisory
for a chunk above 500 kB.

Commands run from the workspace root:

```powershell
$env:SB74_HANDOVER_DIR = '<private handover directory>'
node --test signBridge/frontend/src/recognition/inference.test.js
npm --prefix signBridge/frontend test
npm --prefix signBridge/frontend run build
```

Camera/device and unsupported-movement accuracy were not empirically measured
in this verification. Independent review by Ege is pending.
# SB-69 — Piper Turkish voice evaluation

[Jira SB-69](https://el-dili.atlassian.net/browse/SB-69)

## Status

The evaluation tool, Linux smoke run and Windows demo-computer run are complete. Two independent listeners assessed all six samples as intelligible. Their observations are summarised below. AC-3 is supported; final independent PR approval remains pending.

## Selected candidate and licensing

- Engine used for the smoke run was `piper-tts==1.9.1` from PyPI, with GPL-3.0-or-later engine code, as recorded on the [piper-tts 1.9.1 release page](https://pypi.org/project/piper-tts/1.9.1/). The engine's GPL permits use and modification; when distributing it, retain copyright and license notices, provide the license and satisfy the applicable corresponding-source obligations. See the [GPL terms](https://www.gnu.org/licenses/gpl-3.0.html) and [Piper licensing guide](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md).
- The candidate is `tr_TR-dfki-medium` from [piper-voices at revision 58a8b940](https://huggingface.co/rhasspy/piper-voices/tree/58a8b9408e89ae616f72cdef2df05ebce43aa58d/tr/tr_TR/dfki/medium). The [model card at that revision](https://huggingface.co/rhasspy/piper-voices/blob/58a8b9408e89ae616f72cdef2df05ebce43aa58d/tr/tr_TR/dfki/medium/MODEL_CARD) identifies the DFKI dataset as CC BY-NC-SA 4.0 and the rdh base as CC0.
- [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) requires attribution, limits licensed use to noncommercial purposes and applies ShareAlike to adaptations when shared. The model card describes dataset licensing, and the engine does not grant rights to the voice weights. Retain the card and attribution, verify intended use and any distribution rights with the advisor. Keep voice files out of the repository.
- This evaluation is for the academic, noncommercial demo. Commercial use or redistribution needs a separate review. The pinned card describes the tested copy; an older file with the same voice name may have a different training lineage.

## Reproduce on Windows

Use a new private directory and Python 3.11. The commands create a separate environment and download the pinned voice. Run from the repository root after checking out this branch. Do not update the existing SB-62 or SB-64 environments.

```powershell
$ErrorActionPreference = "Stop"
$root = Join-Path $env:USERPROFILE "SignBridge-private\sb69-eval"
if (Test-Path -LiteralPath $root) { throw "Choose a new private directory; this one already exists." }
New-Item -ItemType Directory -Path "$root\voice" -Force | Out-Null
py -3.11 -m venv "$root\venv"
if ($LASTEXITCODE -ne 0) { throw "venv creation failed" }
$python = "$root\venv\Scripts\python.exe"
& $python -m pip install "piper-tts==1.9.1"
if ($LASTEXITCODE -ne 0) { throw "Piper installation failed" }
$base = "https://huggingface.co/rhasspy/piper-voices/resolve/58a8b9408e89ae616f72cdef2df05ebce43aa58d/tr/tr_TR/dfki/medium"
foreach ($name in @("tr_TR-dfki-medium.onnx", "tr_TR-dfki-medium.onnx.json", "MODEL_CARD")) {
    Invoke-WebRequest -UseBasicParsing -Uri "$base/$name" -OutFile "$root\voice\$name"
}
$hash = (Get-FileHash "$root\voice\tr_TR-dfki-medium.onnx" -Algorithm SHA256).Hash
if ($hash -ne "2A1EECA0C95BBD0B941544C78F2E70403C12498F6F19A6B61C3F95AA2FED8E25") { throw "Voice checksum mismatch" }
& $python ml/tts/evaluate_piper.py --model "$root\voice\tr_TR-dfki-medium.onnx" --out "$root\run-01"
if ($LASTEXITCODE -ne 0) { throw "Evaluation failed" }
```

The script loads the model once on CPU and writes six WAVs, metrics.json and a blank listener-review.csv to the private output directory. Generation time includes synthesis and WAV writing. Model loading is measured separately. Each phrase is measured once, so results are a smoke test rather than a latency distribution. Use a new output directory for each repeat.

## Linux smoke run

On 15 December 2026, Python 3.12.16, piper-tts 1.9.1 and ONNX Runtime 1.32.0 were used on Linux x86_64 CPU. Model load was 0.543468 s. The six generated WAVs were structurally readable. The smoke run is not a demo-computer measurement.

| Phrase | Generation seconds |
|---|---:|
| HASTANE | 0.056460 |
| DOKTOR | 0.042435 |
| YARDIM | 0.050182 |
| Hastane burada. | 0.060623 |
| Doktor burada. | 0.071974 |
| Yardıma ihtiyacım var. | 0.090087 |

Model SHA-256 `2a1eeca0c95bbd0b941544c78f2e70403c12498f6f19a6b61c3f95aa2fed8e25`. No listening assessment was performed in this environment.

## Windows demo-computer measurement

On 15 December 2026, the CPU evaluation ran on Windows 10 (build 26300, AMD64, GenuineIntel), Python 3.11.9, piper-tts 1.9.1 and ONNX Runtime 1.32.0. The model SHA-256 matched the pinned candidate. The config SHA-256 was `78a1d043af1f005527a76cccdde27bd628264db66069f179631288cfc7c92094`. Model loading took 0.530194 s.

| Phrase | Generation (s) | Audio (s) | Real-time factor |
|---|---:|---:|---:|
| HASTANE | 2.395273 | 0.975238 | 2.456091 |
| DOKTOR | 0.026193 | 0.998458 | 0.026234 |
| YARDIM | 0.030098 | 0.905578 | 0.033236 |
| Hastane burada. | 0.039961 | 1.486077 | 0.026890 |
| Doktor burada. | 0.036469 | 1.381587 | 0.026396 |
| Yardıma ihtiyacım var. | 0.047799 | 1.962086 | 0.024361 |

The first synthesis was slower. Initialization may contribute, but one run cannot establish the cause or a latency distribution. The timings include WAV writing. The local Git revision was not captured in the supplied output and cannot be verified from this record. Capture `git rev-parse HEAD` alongside the environment and metrics on the next demo-computer run; note any uncommitted changes.

## Manual listening

Two independent listeners assessed all six samples. The private forms retain the individual observations. The public summary uses anonymous labels.

| Samples | Listener A | Listener B |
|---|---|---|
| HASTANE, DOKTOR, YARDIM | 3/3 intelligible; voice sounds synthetic | 3/3 intelligible; slight clipping at word endings reported |
| Hastane burada., Doktor burada., Yardıma ihtiyacım var. | 3/3 intelligible; voice sounds synthetic | 3/3 intelligible; no clipping reported |

Both listeners reported 6/6 intelligible samples. The synthetic quality and slight word-ending clipping are quality limitations to monitor during the demo. Listener B did not separately transcribe the heard text. This is a qualitative assessment of these six samples.

## Remaining follow-up

1. Record the tested Git revision alongside the Windows measurements if it can be verified from the local checkout.
2. Keep WAVs and detailed listener forms private. Preserve the actual observations, including the reported clipping, in the private record.
3. Request independent PR approval before merging. If the voice is unsuitable, record the cause and discuss alternatives with the team. Browser TTS is not an approved fallback under SB-69.

## Automated checks

Run `python -m unittest discover -s ml/tts/tests -v` from the repository root. The tests use a fake voice and cover phrase selection, checksums, output generation and overwrite protection.

# SB-70 — Local Piper text-to-speech service

[Jira SB-70](https://el-dili.atlassian.net/browse/SB-70) · Contract: [SB-68](SB-68_Piper_TTS_Service_Contract.md) · Voice and engine: [SB-69](SB-69_Piper_Turkish_Evaluation.md)

Owner: Emir. Planned reviewer: Ceren.

## Status

| Evidence | Where | Result |
| --- | --- | --- |
| Automated tests with a fake engine in a real worker process | macOS | 35 passed; 2 real-voice tests skipped without a model |
| Real Piper voice (opt-in smoke and log tests, manual `curl` run) | Emir's Mac (macOS, arm64) | Passed; numbers in [Measurements](#measurements) |
| Real Piper voice with the application (Windows) | Yasmin's computer, recorded as the **tested presentation candidate** | Run on 16 December 2026 with revision `15e1b30`; results in the [checklist](#demo-computer-checklist-ac-5-ac-6). Session reload and Ctrl+C were checked on 17 December 2026 |
| Joint cancellation test with the browser client (SB-71) | Same computer; client tests with mocks | Done for AC-3, with the limits listed under [Joint test](#joint-test-with-sb-71-ac-3) |

The Windows results were produced and reported by Yasmin and are recorded in the [SB-71 evidence at `a3b63ab`](https://github.com/signBridge-FinalProject/signBridge/blob/a3b63ab/docs/frontend/SB-71_Piper_Client.md); Emir reviewed that record and did not repeat the run. That computer is the tested presentation candidate. The final presentation computer is not fixed: any other computer must pass the checklist separately before the presentation. A result from the Mac is not a Windows result.

## What the service does

`backend/tts/piper_service.py` implements `GET /v1/health`, `POST /v1/speech` and the `OPTIONS /v1/speech` preflight as defined in the SB-68 contract. It speaks only after the browser sends one confirmed text, and it returns one complete WAV.

- **Two processes.** The HTTP process (aiohttp, one asyncio event loop) never imports Piper. One worker process, `backend/tts/piper_worker.py`, is started with the `spawn` method on every platform. It checks the voice files against the SB-69 SHA-256 values, loads the voice once, runs one warm-up synthesis with fixed text (its audio is discarded) and then reports ready with the sample rate read from that warm-up WAV. All later requests use the same loaded voice.
- **Sequential synthesis.** One request is synthesised at a time; later requests wait in a queue.
- **One deadline per request.** It starts when the request reaches the server, before the body is read, and covers body reading, queue waiting and synthesis. It is not restarted when synthesis begins. A request whose deadline expires while it waits is removed from the queue and never reaches the worker. If a running request times out, it gets `504 synthesis_timeout` but still occupies the worker until the engine really finishes; its late result is discarded. Each job carries an internal job number, separate from `requestId`, so a late result can never be returned for another request.
- **Listening address.** `127.0.0.1` only; it is not configurable.

### Request checks, in order

For `POST /v1/speech`:

1. `Origin` must equal the configured origin exactly: otherwise `403 origin_not_allowed`.
2. `Content-Type` must be `application/json`, with or without parameters such as `charset`: otherwise `415 unsupported_media_type`.
3. The raw body may be at most 64 KiB: otherwise `413 text_too_long` with `requestId: null`.
4. The body must be UTF-8 JSON with an object, a valid `requestId` and a string `text` without lone surrogates: otherwise `400 invalid_request`. A valid `requestId` is 8–64 ASCII letters, digits or hyphens (full match).
5. `text` is trimmed with Python `str.strip()`. Empty: `400 empty_text`.
6. More than 500 code points (`len(text)`, no normalisation): `413 text_too_long`.
7. Readiness: `503 service_not_ready` while loading, `503 model_load_failed` after a failure.
8. Queue and synthesis: `200 audio/wav`, `500 synthesis_failed` or `504 synthesis_timeout`.

`error.requestId` and the `X-Request-Id` header are present only once a valid `requestId` was read; from then on they are present on errors too. Every response to the allowed origin, including every error, carries `Access-Control-Allow-Origin` with that origin and `Access-Control-Expose-Headers: X-Request-Id`. Rejected origins get no CORS headers. Unknown paths and methods return JSON `404 not_found` and `405 method_not_allowed`.

## Setup

Use Python 3.11 and a new private folder outside the repository for the environment and the voice. Run the commands from the repository root. Do not install into the repository's `.venv` or into the SB-62, SB-64 or SB-69 environments.

### Windows PowerShell (demo computer)

```powershell
$ErrorActionPreference = "Stop"
$root = "C:\path\to\private\sb70"   # replace: a new folder outside the repository
if (Test-Path -LiteralPath $root) { throw "Choose a new private directory; this one already exists." }
New-Item -ItemType Directory -Path "$root\voice" -Force | Out-Null
py -3.11 -m venv "$root\venv"
if ($LASTEXITCODE -ne 0) { throw "venv creation failed" }
$python = "$root\venv\Scripts\python.exe"
& $python -m pip install -r backend/tts/requirements.txt
if ($LASTEXITCODE -ne 0) { throw "installation failed" }
$base = "https://huggingface.co/rhasspy/piper-voices/resolve/58a8b9408e89ae616f72cdef2df05ebce43aa58d/tr/tr_TR/dfki/medium"
foreach ($name in @("tr_TR-dfki-medium.onnx", "tr_TR-dfki-medium.onnx.json", "MODEL_CARD")) {
    Invoke-WebRequest -UseBasicParsing -Uri "$base/$name" -OutFile "$root\voice\$name"
}
if ((Get-FileHash "$root\voice\tr_TR-dfki-medium.onnx" -Algorithm SHA256).Hash -ne "2A1EECA0C95BBD0B941544C78F2E70403C12498F6F19A6B61C3F95AA2FED8E25") { throw "Voice checksum mismatch" }
if ((Get-FileHash "$root\voice\tr_TR-dfki-medium.onnx.json" -Algorithm SHA256).Hash -ne "78A1D043AF1F005527A76CCCDDE27BD628264DB66069F179631288CFC7C92094") { throw "Config checksum mismatch" }
```

If the SB-69 voice folder already exists on the demo computer with the same checksums, you may point `SIGNBRIDGE_TTS_MODEL` at it instead of downloading again.

### macOS

```sh
ROOT="/path/to/private/sb70"   # replace: a new folder outside the repository
test ! -e "$ROOT" || { echo "Choose a new private directory"; exit 1; }
mkdir -p "$ROOT/voice"
python3.11 -m venv "$ROOT/venv"
"$ROOT/venv/bin/python" -m pip install -r backend/tts/requirements.txt
BASE="https://huggingface.co/rhasspy/piper-voices/resolve/58a8b9408e89ae616f72cdef2df05ebce43aa58d/tr/tr_TR/dfki/medium"
for name in tr_TR-dfki-medium.onnx tr_TR-dfki-medium.onnx.json MODEL_CARD; do
  curl -fL -o "$ROOT/voice/$name" "$BASE/$name"
done
shasum -a 256 "$ROOT/voice/tr_TR-dfki-medium.onnx" "$ROOT/voice/tr_TR-dfki-medium.onnx.json"
# expected: 2a1eeca0c95bbd0b941544c78f2e70403c12498f6f19a6b61c3f95aa2fed8e25 (model)
#           78a1d043af1f005527a76cccdde27bd628264db66069f179631288cfc7c92094 (config)
```

`backend/tts/requirements.txt` pins every package installed in the tested environment. All 17 pinned packages resolve to `win_amd64` wheels for Python 3.11 (checked with `pip install --dry-run`). The service was later run on Windows 11 with Python 3.11.9, piper-tts 1.9.1 and ONNX Runtime 1.32.0.

The service checks the same two SHA-256 values at every start; a mismatch makes `/v1/health` report `failed`. The voice and the engine load from local files only.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `SIGNBRIDGE_TTS_MODEL` | none, required | Path to `tr_TR-dfki-medium.onnx`. The config is the same path plus `.json`. |
| `SIGNBRIDGE_TTS_PORT` | `8001` | TCP port on `127.0.0.1`. |
| `SIGNBRIDGE_TTS_ORIGIN` | `http://127.0.0.1:4173` | The one allowed browser origin, exact, no trailing slash. |
| `SIGNBRIDGE_TTS_DEADLINE_SECONDS` | `10` | Total server deadline per request. Agreed starting value, see [Agreed starting limits](#agreed-starting-limits). |
| `SIGNBRIDGE_TTS_STARTUP_LIMIT_SECONDS` | `60` | Limit for loading plus warm-up. Agreed starting value, see [Agreed starting limits](#agreed-starting-limits). |

The bind address is always `127.0.0.1`. An invalid setting stops the service with exit code 2 and a message naming the variable.

## Start, check, stop

Start (keep the terminal open):

```powershell
$env:SIGNBRIDGE_TTS_MODEL = "$root\voice\tr_TR-dfki-medium.onnx"
& "$root\venv\Scripts\python.exe" backend/tts/piper_service.py
```

```sh
SIGNBRIDGE_TTS_MODEL="$ROOT/voice/tr_TR-dfki-medium.onnx" "$ROOT/venv/bin/python" backend/tts/piper_service.py
```

The service prints `listening on http://127.0.0.1:8001 ...` and, after the warm-up, `voice ready after ... s (sample rate ... Hz)`.

Check health (`curl.exe` in PowerShell):

```sh
curl http://127.0.0.1:8001/v1/health
# {"status": "ready", "voice": "tr_TR-dfki-medium", "sampleRate": 22050}
```

Request speech. The `Origin` header is required; write the WAV only into your private folder:

```sh
curl -sS -D - -o "$ROOT/check.wav" \
  -H "Origin: http://127.0.0.1:4173" \
  -H "Content-Type: application/json; charset=utf-8" \
  -d '{"requestId":"manual-check-0001","text":"Hastaneye gitmek istiyorum."}' \
  http://127.0.0.1:8001/v1/speech
```

In PowerShell, put the JSON in a file to avoid quoting problems:

```powershell
Set-Content -Encoding ascii -Path "$root\request.json" -Value '{"requestId":"manual-check-0001","text":"Hastaneye gitmek istiyorum."}'
curl.exe -sS -D - -o "$root\check.wav" -H "Origin: http://127.0.0.1:4173" -H "Content-Type: application/json; charset=utf-8" --data-binary "@$root\request.json" http://127.0.0.1:8001/v1/speech
```

Stop with **Ctrl+C** in the service terminal. The service stops the worker, also when it is stuck, and prints `stopped`. The worker also ends by itself if the HTTP process disappears. A process started in the background by a non-interactive script ignores Ctrl+C; stop it as below.

### If the service is stuck

A stuck synthesis is not restarted automatically (accepted in SB-68 section 6). Later requests get `504 synthesis_timeout` at their own deadline and `/v1/health` keeps answering. Restart by hand:

1. Press Ctrl+C in the service terminal and start it again.
2. If the terminal is gone, find the listening process and end it, then start again:
   - Windows: `Get-NetTCPConnection -LocalPort 8001 -State Listen | Select-Object OwningProcess`, then `Stop-Process -Id <id>`.
   - macOS: `lsof -nP -iTCP:8001 -sTCP:LISTEN`, then `kill <pid>`.

If the worker process dies, the active request gets `500 synthesis_failed`, `/v1/health` reports `failed` and later requests get `503 model_load_failed` until you restart. The same applies when loading or warm-up fails or exceeds the startup limit.

### If the port is busy

The service exits with code 1 and `error: port 8001 on 127.0.0.1 is already in use`. It does not pick another port. Find the other program with the commands above and stop it, or set `SIGNBRIDGE_TTS_PORT` and tell the SB-71 owner about the new port. Before binding, the service also tries to connect to `127.0.0.1:<port>`: on macOS a bind would otherwise succeed next to a program listening on `0.0.0.0` at the same port.

## Privacy and logging

- No text, audio or request body is written to disk. The WAV is built in memory (`io.BytesIO`).
- Log lines for speech requests contain only time, `requestId`, text length, status code and duration, for example `speech requestId=manual-check-0001 chars=27 status=200 duration_ms=41`. The aiohttp access log is off; framework and asyncio error logs are raised to CRITICAL so that no traceback is printed.
- Piper logs the full input text at DEBUG level (`piper_tts.voice`). The worker silences all `piper_tts` loggers before and after loading the engine, so this line is never emitted, even with the root logger at DEBUG. The worker never prints a traceback.
- Error responses never repeat the text, file paths or exception details.
- Piper reads `[[ ... ]]` as raw phonemes. The contract interprets no markup, so the worker inserts a space between two opening brackets in the text given to the engine (`[[` → `[ [`). The submitted text and its length check are unchanged.
- ONNX Runtime telemetry events are disabled in the worker (`onnxruntime.disable_telemetry_events()`).
- The service makes no outgoing network calls. During the manual run on the Mac, `lsof` showed only the `127.0.0.1:8001` listener for the HTTP process and no network socket for the worker.

## Tests

From the repository root, with the private environment's Python:

```sh
"$ROOT/venv/bin/python" -m unittest discover -s backend/tts/tests -v
```

| Area | Tests (fake engine in a real spawned worker) |
| --- | --- |
| Contract scenarios 1–10 | valid request, Turkish characters, empty text, 500 and 501 code points with characters outside the BMP, invalid JSON, invalid `requestId`, Origin rules, loading, failed |
| Scenario 14 | CORS headers on the WAV and on JSON errors: 400, 413, 415, 404, 405, 500, 503 and 504 |
| Scenario 18 | A stuck forever; B gets `504` at its own deadline measured from receipt; B never starts; health still answers |
| Scenarios 19–21 | health with and without `Origin`, preflight, warm-up keeps `loading` and a failed warm-up reports `failed` |
| Queue and results | a slow A times out and finishes; its result is discarded; an expired waiting B never reaches the engine; C reusing A's `requestId` gets its own audio |
| Other | client disconnect, model loaded once, worker death, startup limit, unexpected 500 as JSON, engine error and empty audio keep the worker usable, `[[` neutralised, raw body limit, lone surrogates, request check order |
| Process tests | the real entry point with the root logger at DEBUG in both processes: no request text in the output, Ctrl+C stops the worker (also when stuck), busy port (127.0.0.1 and 0.0.0.0 listeners), missing model, the HTTP process never imports Piper or ONNX Runtime, the socket is bound to 127.0.0.1 only |

Scenarios 11, 12, 13, 15, 16 and 17 depend on the browser client and are tested only from the server side here. The client side is covered by SB-71; see the joint test below.

The Ctrl+C process tests send SIGINT and are skipped on Windows; check Ctrl+C there by hand.

**Opt-in real-voice tests.** `backend/tts/tests/test_real_piper_smoke.py` runs only when `SIGNBRIDGE_TTS_MODEL` names the pinned voice, and reports as skipped otherwise. It prints numbers only and saves no audio.

```sh
SIGNBRIDGE_TTS_MODEL="$ROOT/voice/tr_TR-dfki-medium.onnx" "$ROOT/venv/bin/python" -m unittest backend.tts.tests.test_real_piper_smoke -v
```

## Joint test with SB-71 (AC-3)

Yasmin ran the SB-71 client against the real service (`15e1b30`) on 16 December 2026. Six confirmations from the application appear in the service log, all with status 200 ([evidence](https://github.com/signBridge-FinalProject/signBridge/blob/a3b63ab/docs/frontend/SB-71_Piper_Client.md#retest-with-the-request-traced-to-piper)).

- No sound before confirmation; the sentence was heard after it.
- "Durdur", "Düzenle" and going to "Başlangıç" each cut the sound at once, with no restart in 10 s.
- Late responses, old timers and a newer request replacing an older one are covered by the SB-71 unit tests with mocked `fetch`, audio and timers. Discarding late results in the service is covered by the tests above.

Limits: the three manual stops used about 2 s of audio. Stopping during preparation and a newer request over an older one were not tried by hand with the real service. An earlier listening session on the same day reached no Piper request and is not counted.

## Measurements

**Emir's Mac only, 16 December 2026**: macOS (Darwin 24.6.0), arm64, Python 3.11.4, piper-tts 1.9.1, ONNX Runtime 1.32.0, three runs of the smoke test. Not a demo-computer result.

| Item | Result |
| --- | --- |
| WAV format | 22,050 Hz, mono, 16-bit PCM; `/v1/health` `sampleRate` 22050 from the warm-up WAV |
| Voice name in health | `tr_TR-dfki-medium` |
| Start to `ready` (spawn, checksums, load, warm-up) | 0.46–0.65 s |
| First request after warm-up (`HASTANE`) | 0.030–0.032 s |
| Later short phrases (5 SB-69 phrases) | 0.029–0.065 s |
| Valid 500-code-point Turkish text | 1.02–1.09 s for about 37 s of audio |

Times are measured by the client, from sending the request to receiving the whole WAV.

**Yasmin's Windows computer, 16 December 2026** (tested presentation candidate): Windows 11 (10.0.26300), Python 3.11.9, piper-tts 1.9.1, ONNX Runtime 1.32.0, revision `15e1b30`. Each figure is from one run ([evidence](https://github.com/signBridge-FinalProject/signBridge/blob/a3b63ab/docs/frontend/SB-71_Piper_Client.md)).

| Item | Result |
| --- | --- |
| WAV format | 22,050 Hz, mono, 16-bit |
| Start to `ready` | 8.31 s in the first smoke test; 3.33 s at the later service start |
| First request / five later short phrases | 0.12 s / 0.12–0.19 s |
| 500 code points, smoke test | 3.26 s for 37.1 s of audio |
| 500 code points, from the browser | 2.78 s for 32.3 s of audio |

**Word endings.** SB-69 listener B reported slight clipping at the ends of single words. The audio was not changed. On the Mac, Piper normalises each output so that its single highest sample reaches full scale (one sample at 32,767 per phrase; no run of clipped samples). The quiet tail after the last sound is 70–140 ms for the three single words and 211–244 ms for the three sentences. These numbers do not establish a cause.

**Listening check (Emir's Mac, 16 December 2026, one listener; not a demo-computer result).** WAVs were requested through `POST /v1/speech` from the real service and played locally. They were kept outside the repository. First run: `HASTANE`, `DOKTOR`, `YARDIM`, `Yardıma ihtiyacım var.`. Second run: `HASTANE`, `Hastane`, `Hastane.`, `Hastane burada.`.

- All samples were intelligible.
- The stress on `HASTANE` sounded unnatural in the first run and good in the second run.
- When the word is spoken alone (`HASTANE`, `Hastane`, `Hastane.`), the ending sounds partly swallowed, as if the final "n" is not pronounced. A full stop did not fix it.
- `Hastane burada.` sounded very good.

**Listening check (Yasmin's Windows computer, 16 December 2026, one listener).** `Hastane` and `Hastane burada.` were reported clear and complete, with no clipped ending.

The service and the audio were not changed. The swallowed ending heard on the Mac is recorded as a voice limitation under [Known limits](#known-limits).

## Agreed starting limits

Accepted as starting values by Yasmin (SB-71 owner, 16 December 2026) and Emir (service owner, 17 December 2026), based on the measurements above. Review them if another presentation computer is clearly slower.

| Limit | Value | Reason |
| --- | --- | --- |
| Server deadline | 10 s | The longest accepted text took up to 3.26 s on the Windows computer. Waiting behind one other text of that length would take about 6.5 s in total (estimate, not measured). |
| Client timeout (SB-71) | 15 s | Longer than the server deadline, so the server's `504` normally arrives first. The 5 s margin covers response transfer (about 1.6 MB of WAV for a 500-code-point text) and audio decoding. |
| Startup limit | 60 s | The slowest recorded start was 8.31 s on the Windows computer. The margin allows for a slower first start, for example with antivirus scanning of the model file. |

## Demo-computer checklist (AC-5, AC-6)

Filled in from the [SB-71 evidence](https://github.com/signBridge-FinalProject/signBridge/blob/a3b63ab/docs/frontend/SB-71_Piper_Client.md) for Yasmin's Windows computer, the tested presentation candidate. "Not recorded" means the evidence does not show the check; it does not mean that it failed. Repeat the whole list on any other computer used for the presentation, with `git rev-parse HEAD` and any uncommitted changes.

| Check | Result |
| --- | --- |
| Date, time and Git revision | 16 December 2026; six traced confirmations 22:20–22:27 (UTC+3). Service `15e1b30`; application `32cc710` plus the SB-71 changes |
| Windows version, Python version | Windows 11 (10.0.26300), Python 3.11.9 |
| `pip install -r backend/tts/requirements.txt` succeeded | The service ran in a private venv with piper-tts 1.9.1 and ONNX Runtime 1.32.0; the install command itself is not recorded |
| Voice and config checksums match | Yes, both |
| Service start command used | Not recorded |
| `/v1/health` reports `ready`, voice and `sampleRate` | `ready`, 22,050 Hz, voice `tr_TR-dfki-medium` |
| Start to `ready` time (from the service log) | 8.31 s first smoke test; 3.33 s later service start |
| Listening address (`Get-NetTCPConnection -LocalPort 8001 -State Listen`): only `127.0.0.1` | `127.0.0.1:8001` only |
| Preview running at the same time at `http://127.0.0.1:4173` (`npm run preview -- --host 127.0.0.1 --port 4173 --strictPort`) | Yes, production preview at this address |
| Sign-in and reload still work at `http://127.0.0.1:4173` with the service running | Yes for the session: with Piper running, Yasmin reloaded `/iki-yonlu` with Ctrl+R and stayed signed in (reported 17 December 2026). A new sign-in with Piper running was not reported separately |
| Speech request from the browser at `http://127.0.0.1:4173` returns 200 and the audio is **audible** | Yes: six confirmations from the application, all 200, heard by Yasmin |
| A request without or with another `Origin` returns 403 | Yes: speech POST without `Origin` and health with another `Origin` both 403 |
| Request times: first after start, later short phrases, one long text | 0.12 s; 0.12–0.19 s; 3.26 s for 500 code points (2.78 s from the browser) |
| Word endings: clipping heard? | No, for `Hastane` and `Hastane burada.` (one listener) |
| Ctrl+C stops the service; no `python.exe` worker left in Task Manager | Yes: at 00:48 (UTC+3) on 17 December 2026 Ctrl+C ended all three Piper processes and freed port 8001; the preview kept running. That run had handled no speech request, so stopping during synthesis is not covered. The five automated Ctrl+C tests are skipped on Windows |

Speech from the browser needs the SB-71 client ([PR #76](https://github.com/signBridge-FinalProject/signBridge/pull/76)). Close all old tabs of the application first, because the service worker can serve a cached older build.

## Known limits

- A stuck synthesis occupies the worker until a manual restart; later requests time out (SB-68 section 6).
- Aborting a request does not stop a running synthesis; the client must discard stale audio (SB-68 section 5).
- Malformed HTTP, such as broken request lines or headers, is answered by aiohttp before the service code runs, and those responses are not in the contract's JSON shape. Browsers do not send such requests.
- The worker is not restarted automatically after it dies.
- **Voice limitation.** Single words spoken alone can sound partly swallowed at the end, and their stress can vary between runs. Short sentences such as `Hastane burada.` sounded clearly better in the Mac listening check (one listener). On the Windows computer another listener heard `Hastane` complete. Suggestion for the demo, **to be agreed with the SB-71 owner**: speak short sentences rather than single words. This is not agreed yet and is not enforced by the service.
- Ctrl+C on Windows was checked only in a run without speech requests, not during synthesis.
- The checklist must be repeated on any other presentation computer.

## Licence

The Piper engine (`piper-tts`) is GPL-3.0-or-later. The `tr_TR-dfki-medium` voice data is CC BY-NC-SA 4.0 (DFKI dataset; the rdh base is CC0), per the model card at the pinned revision. Use is for the academic, noncommercial demo only. Keep the model card and attribution with the voice, keep voice files and generated audio out of the repository, and review any redistribution or commercial use separately (see SB-69).

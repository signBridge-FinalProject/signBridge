# SB-68 — Piper Text-to-Speech Service Contract (DRAFT)

Status: draft for review by the Piper service owner (SB-70) and the integration owners (SB-71, SB-77). Values marked **[TO CONFIRM]** or **[TO MEASURE]** depend on facts not yet checked or measured.

Scope: the interface between the SignBridge-TR browser application and the small local text-to-speech service used only after the user explicitly confirms the text. No recognition, no general inference backend, no database, no STT, no LLM and no avatar are part of this service.

## 1. Principles

1. The service only converts one confirmed Turkish text into one audio response. It never decides when to speak; the application sends a request only after explicit user confirmation (SB-71).
2. The service listens on the loopback interface only and is not reachable from other machines.
3. Text and generated audio are not stored, and request text is not written to logs.
4. If the service fails, the application shows a Turkish error message. It does not silently switch to browser speech.

## 2. Address and access (AC-4)

| Item | Value |
| --- | --- |
| Bind address | `127.0.0.1` only (never `0.0.0.0`). |
| Piper port | Default `8001`, configurable by environment variable. **Demo-computer check partly done:** no listener was found on TCP 8001 at the recorded check time (section 2.1). The real Piper later ran on this port together with the application preview on Yasmin's Windows computer (tested presentation candidate, 16 December 2026); see the [SB-70 record](SB-70_Local_Piper_Service.md#demo-computer-checklist-ac-5-ac-6). With Piper running, the signed-in session was kept after a page reload (reported by Yasmin, 17 December 2026). |
| Base path | `/v1`. |
| Demo application origin | Selected configuration: **`http://127.0.0.1:4173`** (production preview), with no trailing slash. Open the demo using exactly this address, not `localhost`. The application side was checked at this origin for sign-in and reload persistence (section 2.1). Speech requests from this origin to the real Piper service succeeded on Yasmin's Windows computer (tested presentation candidate, 16 December 2026). Do not silently substitute another port or host. |
| Credentials | No cookies or authorization headers are sent to Piper. Origin validation is a browser-access policy, not authentication of a person or a local program. |
| `POST /v1/speech` | Require an `Origin` header exactly matching the configured demo origin. Missing, literal `null` or different origins return `403 origin_not_allowed` before synthesis. Local `curl`/test clients must supply the matching header. |
| `GET /v1/health` | Accept requests without `Origin`; no CORS headers are needed for those requests. If `Origin` is present, require an exact match; literal `null` and different values return `403 origin_not_allowed`. |
| CORS preflight | For `OPTIONS` preflight to `/v1/speech`, require the same matching `Origin` as POST, `Access-Control-Request-Method: POST`, and allow `Content-Type`. Reject missing, `null` or different origins with `403 origin_not_allowed`; preflight does not start synthesis. |
| CORS response | For the allowed origin, return `Access-Control-Allow-Methods: GET, POST, OPTIONS` and `Access-Control-Allow-Headers: Content-Type` on successful preflight, together with `Access-Control-Allow-Origin` with that exact value. Every actual `GET /v1/health` and `POST /v1/speech` response to a request from the allowed origin, including every error response, also carries `Access-Control-Allow-Origin` with that exact value, so the browser can read both WAV and JSON error bodies. Actual allowed-origin responses, including errors, expose `X-Request-Id` through `Access-Control-Expose-Headers: X-Request-Id`. Do not grant CORS access to rejected origins; the browser may report a generic network/CORS error rather than expose their JSON error. No wildcard (`*`). |

The addresses above are selected configuration. The service-side address and `Origin` checks were run on Yasmin's Windows computer (tested presentation candidate, 16 December 2026), and the signed-in session was kept after a reload with Piper running ([SB-70 record](SB-70_Local_Piper_Service.md#demo-computer-checklist-ac-5-ac-6)).

### 2.1 Demo-computer check record (15 December 2026)

Revision `15637c2`, Turkey Standard Time, one demo computer. Details and the full note are in [the PR comment of 15 December 2026](https://github.com/signBridge-FinalProject/signBridge/pull/72#issuecomment-7747325162).

| Check | Observed result |
| --- | --- |
| TCP 8001 | No listener was found at the recorded check time (22:09). This is not evidence that Piper can run there. |
| Build | `npm run build` succeeded from checkout `15637c2` immediately before serving. No independent served-artifact verification was performed. |
| Preview at `http://127.0.0.1:4173` | Started with `npm run preview -- --host 127.0.0.1 --port 4173 --strictPort`; HTTP 200. |
| Sign-in and reload | **Manual check by the user** in their own Chrome at exactly this origin: sign-in succeeded, and after a reload (Ctrl+R) the home page and the "Çıkış yap" button were still shown. Reported by the user, not independently observed. Complete for sign-in and reload persistence only. |
| Log-out | **Manual observation by the user** (15 December 2026): pressing the log-out button returned the browser to the `/giris` page. Reported by the user, not independently observed. |

Not checked: a protected route other than the home page, the real Piper service (not started), numeric timeouts and WAV properties. These were outside this check; later results are in the [SB-70 record](SB-70_Local_Piper_Service.md#demo-computer-checklist-ac-5-ac-6).

## 3. Endpoints

### 3.1 `GET /v1/health`

Reports readiness so the application can show "service not ready" before the user confirms.

Response `200 application/json`:

```json
{ "status": "ready", "voice": "tr_TR-dfki-medium", "sampleRate": 22050 }
```

`status` has three values, so that loading and failure can be told apart:

| `status` | Meaning | Application behaviour |
| --- | --- | --- |
| `ready` | Voice model loaded; requests can be served | Speech allowed after user confirmation |
| `loading` | Model load in progress | Show "not ready"; the application may check again shortly |
| `failed` | Model load failed; the service will not become ready without a restart or fix | Show the Turkish error; do not keep retrying; report to the team |

`sampleRate` is a JSON integer in Hz, not a string, read by the service from its real warm-up WAV. **Measured in SB-70 from real Piper output** (piper-tts 1.9.1, the pinned SB-69 voice, on Emir's Mac, 16 December 2026): voice `tr_TR-dfki-medium`, 22,050 Hz, mono, 16-bit PCM, and health `sampleRate` 22050 matching the WAV. The same format was observed on Yasmin's Windows computer (tested presentation candidate, 16 December 2026) ([SB-70 record](SB-70_Local_Piper_Service.md#measurements)).

For `loading` and `failed`, omit `voice` and `sampleRate`; `failed` adds `"error": "model_load_failed"` (a code only, no file paths or exception text).

The service may perform one warm-up synthesis using fixed, non-user text after loading the model. Discard the audio without playback or persistence. Keep status `loading` until the warm-up completes; a startup/warm-up failure reports `failed`. Warm-up does not guarantee fast future requests. Startup must not wait indefinitely; its timeout value and recovery behavior require confirmation by the service owner.

### 3.2 `POST /v1/speech` (AC-1, AC-2)

Request headers: `Content-Type: application/json; charset=utf-8`

Request body:

```json
{ "requestId": "b6f1c0e2-7a34-4c1e-9d1b-2f0a5c8e1a11", "text": "Hastaneye gitmek istiyorum." }
```

| Field | Rule |
| --- | --- |
| `requestId` | Required. Client-generated string, 8–64 characters, letters/digits/hyphen. Unique per confirmation. |
| `text` | Required. UTF-8 Turkish text. The service trims leading/trailing whitespace and rejects the request if nothing is left. Maximum **500 Unicode code points after trimming**; the demo uses short phrases. Length is counted in code points of the trimmed string as received, with no normalisation, so that Python and JavaScript agree: Python `len(text)`; JavaScript `Array.from(text).length` (or `[...text].length`), never `text.length`, which counts UTF-16 units. No markup is interpreted. |

Success response `200`:

- `Content-Type: audio/wav` (WAV container; mono 16-bit PCM, measured from real Piper output in SB-70 on Emir's Mac and on Yasmin's Windows computer).
- Sample rate = the loaded voice model's rate (`sampleRate` in `/v1/health`); 22,050 Hz for `tr_TR-dfki-medium`, measured in SB-70 as above.
- Header `X-Request-Id`: echo of the request id.
- Header `Cache-Control: no-store`.
- Body: the complete WAV file (no streaming in Sprint 6).

### 3.3 Processing policy

For Sprint 6, synthesis requests are processed sequentially. **No DELETE/cancel endpoint is implemented or required.** Cancellation and stale-audio playback safety remain mandatory in SB-71; aborting an HTTP request does not guarantee interruption of Piper.

## 4. Errors (AC-3)

All errors use `Content-Type: application/json` and this shape:

```json
{ "error": { "code": "text_too_long", "message": "Text exceeds 500 Unicode code points.", "requestId": "b6f1c0e2-7a34-4c1e-9d1b-2f0a5c8e1a11" } }
```

`message` is English for logs; the application shows its own Turkish message per `code`. The response never repeats the submitted text.

`error.requestId` is the request id only when a valid one was read from the body. If the body is not valid JSON, or `requestId` is missing or invalid, a valid id may not exist, so `error.requestId` is `null` (and the `X-Request-Id` header is omitted). The same applies to errors raised before the body is read (`unsupported_media_type`, `origin_not_allowed`). The application must handle `null` and associate such an error with the request it just sent by its own `fetch` call, not by id.

| HTTP | `code` | When |
| --- | --- | --- |
| 400 | `invalid_request` | Body is not valid JSON, `requestId` missing/invalid, or `text` is not a string |
| 400 | `empty_text` | `text` is empty or whitespace only after trimming |
| 413 | `text_too_long` | Trimmed text exceeds 500 Unicode code points |
| 415 | `unsupported_media_type` | `Content-Type` is not `application/json` |
| 403 | `origin_not_allowed` | Missing/disallowed Origin on speech POST/preflight, or a present disallowed Origin on health GET (section 2) |
| 409 | `superseded` | Optional best-effort response when the service knows this request was superseded; client safety does not depend on it |
| 503 | `service_not_ready` | Model is still loading (`/v1/health` reports `loading`) |
| 503 | `model_load_failed` | Model load failed (`/v1/health` reports `failed`) |
| 500 | `synthesis_failed` | Engine error while generating audio |
| 504 | `synthesis_timeout` | The total server deadline, including queue waiting and synthesis, expired (section 6) |

Suggested Turkish messages (application side, SB-71): `service_not_ready` → "Ses servisi henüz hazır değil."; `model_load_failed` → "Ses modeli yüklenemedi."; `synthesis_failed` / `synthesis_timeout` → "Ses üretilemedi. Lütfen tekrar deneyin."; `text_too_long` → "Metin çok uzun."; `empty_text` → "Okunacak metin boş."; connection refused → "Ses servisine ulaşılamıyor." These are suggestions for the SB-71 owner.

## 5. Cancellation and stale-request rule (AC-5)

**Audio belonging to an older, cancelled or timed-out request must never start playing.** An older synthesis operation may finish internally; its audio must still be discarded.

Client (SB-71), mandatory:

1. Keep a unique per-confirmation `currentRequestId` and request-specific abort controller/timer. On a new confirmation, invalidate the old request, stop any playing old audio, release its object URL, clear its timer and abort its fetch before sending the new request.
2. Before playback, require the response's `X-Request-Id` to match the active, non-cancelled, non-timed-out request. Recheck after asynchronous audio/body preparation and immediately before starting playback; a response-header check alone is insufficient.
3. Editing, leaving the screen, starting a new capture or pressing cancel invalidates the current request before aborting it. Stop its playing audio and release its object URL.
4. On A's client timeout, first check whether A is still current. If so, mark A invalid and clear the current id **before** aborting A; stop/release A's audio and show the Turkish timeout message. If B has replaced A, A's old timeout must not clear B, abort B, stop B's audio or overwrite B's UI.
5. Bind every response, error, timer and cleanup operation to its own request. A late response/error/finally handler for A must not mutate B's state or audio. Clear each request's timer when that request settles. Abort and late-response paths must discard obsolete audio even when cancellation did not stop server-side computation.

Service (SB-70):

- Use one active synthesis operation at a time; later requests may wait.
- Do not cache or replay audio by request id.
- A request whose deadline expired while waiting must be removed/skipped and **must never start synthesis later**.
- The total deadline is defined in section 6. After expiry, return `504 synthesis_timeout` and discard any late result; a running Piper operation may continue internally.
- **Implementation requirement; Emir confirmed it can be implemented** ([comment](https://github.com/signBridge-FinalProject/signBridge/pull/72#issuecomment-7746135777)); the real implementation and tests belong to SB-70. The request-handling layer must remain able to return B's deadline error while an earlier A is still running or stuck. Merely checking a timer after a blocking synthesis returns does not satisfy this requirement.

## 6. Timing

| Item | Rule |
| --- | --- |
| Server deadline | One per-request total deadline measured from server receipt, including queue waiting and synthesis. On expiry return `504 synthesis_timeout`; do not restart the budget when synthesis starts. Agreed starting value: **10 s**. |
| Client timeout | Covers waiting, response transfer and audio preparation. Set longer than the agreed total server deadline by a documented margin. Its timeout handler must enforce section 5, not only abort fetch. Agreed starting value: **15 s**. |
| Warm-up | Permitted before `ready` using fixed non-user text; keep `loading`, discard the generated audio and use a bounded startup wait. Agreed starting limit: **60 s**. No first-request latency guarantee. |
| Latency target | **[TO CONFIRM]** from SB-69 measurements on the demo computer; no latency target is claimed as met here. |

Emir reports that SB-69 measured approximately 2.4 s for the first synthesis and 0.03–0.05 s for subsequent phrases. These are reported measurements, not independently reverified in this revision, and do not establish a safe deadline for every accepted 500-code-point text.

**SB-70 measurements (Emir's Mac only, 16 December 2026, three runs; not the demo computer):** start to `ready` including warm-up 0.46–0.65 s; first request after warm-up 0.030–0.032 s; later short phrases 0.029–0.065 s; a valid 500-code-point Turkish text 1.02–1.09 s for about 37 s of audio. Times are measured by the client and include the whole WAV response.

**Yasmin's Windows computer (tested presentation candidate, 16 December 2026):** start to `ready` 3.33–8.31 s; short phrases 0.12–0.19 s; 500 code points up to 3.26 s. Yasmin (16 December 2026) and Emir (17 December 2026) accepted 10 s, 15 s and 60 s as starting values on this basis ([reasons](SB-70_Local_Piper_Service.md#agreed-starting-limits)). Review them if another presentation computer is clearly slower.

**Known limitation:** an HTTP timeout does not prove Piper stopped internally. If A never finishes, sequential synthesis capacity may remain occupied and later requests may also time out. Manual service restart or another explicitly documented recovery action may be required. Bounded error responses do not imply automatic recovery. Emir accepted this limitation in his comment of 15 December 2026.

## 7. Privacy and logging

- No text, no audio and no request body are written to disk or logs.
- Logs may contain: time, `requestId`, text length, status code and duration.
- The service makes no outgoing network calls.

## 8. Test cases the contract must support

These are **21 expected-behavior scenarios, not executed test results**. Implementation and independent verification belong to SB-70/SB-71 and the relevant integration issues.

| # | Case | Expected |
| --- | --- | --- |
| 1 | Valid short Turkish text, service ready and allowed Origin | `200 audio/wav`; `X-Request-Id` equals the request id. |
| 2 | Turkish characters (ç ğ ı İ ö ş ü) | Validation preserves the text; successful synthesis does not corrupt it. |
| 3 | Empty/whitespace-only text with valid id and Origin | `400 empty_text`; `error.requestId` is the valid request id. |
| 4 | Exactly 500 Unicode code points, including characters outside the BMP | Passes length validation. Success still depends on readiness and synthesis; length acceptance is not a promise of audio success. |
| 5 | 501 Unicode code points | `413 text_too_long`. |
| 6 | Invalid JSON with allowed Origin | `400 invalid_request`; `error.requestId: null`. |
| 7 | Missing/invalid request id with allowed Origin | `400 invalid_request`; `error.requestId: null`. |
| 8 | Speech POST with missing, literal `null` or different Origin | `403 origin_not_allowed`, no synthesis; id is null when the body was not read. A browser may expose only a CORS/network failure. |
| 9 | Model still loading | Health reports `loading`; POST with allowed Origin returns `503 service_not_ready`. |
| 10 | Model loading/startup failed | Health reports `failed`; POST returns `503 model_load_failed`; no application retry loop. |
| 11 | Two confirmations in quick succession | Only B is eligible to play; success is still subject to its deadline. |
| 12 | New confirmation while old audio plays | Old audio stops immediately; only the new active request is eligible to play. |
| 13 | Cancel/edit during fetch or asynchronous audio preparation | No cancelled audio starts; any playing cancelled audio stops. |
| 14 | Browser (allowed origin) reads a cross-origin speech response, both a successful WAV and a JSON error response | Each response carries the exact `Access-Control-Allow-Origin`; the browser can read the WAV body or the JSON error body, and `X-Request-Id` is readable through the agreed exposed-header policy (when the header is present). |
| 15 | Service stopped | Turkish unreachable-service message; no browser-speech fallback. |
| 16 | A times out, B is confirmed, then A completes late | Invalidate A before aborting; A's late audio/error/cleanup cannot play or affect B. |
| 17 | B is current when A's old timeout callback fires | B's id, fetch, audio and UI remain intact; A's obsolete callback cannot clear B. |
| 18 | B waits behind A, including A that never finishes | B's total server deadline includes the wait and returns `504` on expiry while A is still running; expired B never starts synthesis later. Emir confirmed feasibility; the real implementation and tests remain for SB-70. |
| 19 | Health GET without Origin, with matching Origin, with literal `null` and with different Origin | First two accepted; missing-Origin case needs no CORS headers. Present disallowed origins return `403`. When ready, `sampleRate` is a JSON integer matching the actual WAV rate once verified. |
| 20 | Speech OPTIONS preflight | Matching-origin POST preflight with allowed headers succeeds without synthesis; missing/`null`/different Origin fails. |
| 21 | Startup warm-up, if used | Health remains `loading` until warm-up finishes; its audio is neither played nor persisted; startup failure reports `failed`. |

## 9. Out of scope

Streaming audio, multiple voices, voice or speed selection, authentication, remote access, persistence, a DELETE/cancel endpoint, and any browser-speech fallback.

## 10. Agreement (AC-6)

Agreement is recorded only after explicit confirmation against the revised PR. Feasibility remarks and a general review do not establish acceptance of unresolved configuration or implementation requirements.

| Role | Person | Status | Pending action |
| --- | --- | --- | --- |
| Piper service owner (SB-70) | Emir | Agreed to the SB-70 service behaviour (sequential processing, total deadline including queue waiting) in revision `15637c2` on 15 December 2026 ([comment](https://github.com/signBridge-FinalProject/signBridge/pull/72#issuecomment-7746135777)); that check used a stub engine, not Piper. **Approved revision `68afd37` on 15 December 2026** ([PR #72](https://github.com/signBridge-FinalProject/signBridge/pull/72)), with the numeric limits, the WAV format and the real Piper checks to be settled in SB-70. | None for this approval. Numeric starting limits agreed with Yasmin (section 6). |
| Application connection owner (SB-71) | Yasmin | Agreed on 15 December 2026 to implement the request, cancellation and stale-audio rules in revision `15637c2` ([comment](https://github.com/signBridge-FinalProject/signBridge/pull/72#issuecomment-7747325903)). This is agreement on the contract, not a statement that implementation is complete. | None for this agreement. |
| Integration owner (SB-77) and planned reviewer | Ege | **Approved revision `68afd37` for SB-77 integration** ([PR #72](https://github.com/signBridge-FinalProject/signBridge/pull/72)). | None for this approval. |

Ceren also requested changes on the earlier revision and is requested to re-review. No approval from Ceren is claimed by this document.

Selected Sprint 6 decisions: sequential synthesis, no DELETE endpoint, total server deadline including queue waiting, preview origin `http://127.0.0.1:4173`, default Piper port `8001`, and the endpoint-specific Origin policy in section 2.

Outstanding verification/agreement:
- Repeat the SB-70 checklist on any other computer used for the presentation.
- The independent deadline response while an earlier request is stuck is implemented in SB-70 and tested with a fake engine in a real worker process (scenario 18). The joint test with the SB-71 client and its limits are in the [SB-70 record](SB-70_Local_Piper_Service.md#joint-test-with-sb-71-ac-3).

This revision does not claim completed integration or results for a final presentation computer.

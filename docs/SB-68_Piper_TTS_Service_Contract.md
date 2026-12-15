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
| Bind address | `127.0.0.1` only (never `0.0.0.0`) |
| Port | Default `8001`, configurable by environment variable. **[TO CONFIRM]** that it does not clash with the app dev/preview server or the existing demo-session server on the demo computer. |
| Base path | `/v1` |
| Allowed origin | Exactly the origin the demo application is served from, set by configuration **[TO CONFIRM: real origin/port of the demo build]**. No wildcard (`*`). |
| Credentials | None. No cookies or authorization headers are sent to this service. |
| CORS | Reply with `Access-Control-Allow-Origin` equal to the configured origin only. Handle `OPTIONS` preflight (the JSON `Content-Type` triggers one): `Access-Control-Allow-Methods: GET, POST, OPTIONS` (add `DELETE` only if the optional cancel endpoint is implemented), `Access-Control-Allow-Headers: Content-Type`. Every response also carries `Access-Control-Expose-Headers: X-Request-Id` so the browser application can read that header. Requests from other origins receive `403 origin_not_allowed`. |

## 3. Endpoints

### 3.1 `GET /v1/health`

Reports readiness so the application can show "service not ready" before the user confirms.

Response `200 application/json`:

```json
{ "status": "ready", "voice": "<voice name from SB-69>", "sampleRate": "<sample rate from SB-69>" }
```

`status` has three values, so that loading and failure can be told apart:

| `status` | Meaning | Application behaviour |
| --- | --- | --- |
| `ready` | Voice model loaded; requests can be served | Speech allowed after user confirmation |
| `loading` | Model load in progress | Show "not ready"; the application may check again shortly |
| `failed` | Model load failed; the service will not become ready without a restart or fix | Show the Turkish error; do not keep retrying; report to the team |

For `loading` and `failed` the body omits `voice` and `sampleRate`; `failed` adds `"error": "model_load_failed"` (a code only, no file paths or exception text). `voice` and `sampleRate` are **not final**: take the real values (candidate `tr_TR-dfki-medium`, 22,050 Hz, mono, 16-bit) from the actual output measured in SB-69 and update this document; they are not confirmed here.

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

- `Content-Type: audio/wav` (WAV container; channel count and bit depth **[TO CONFIRM]** from SB-69 output, expected mono 16-bit PCM).
- Sample rate = the loaded voice model's rate (`sampleRate` in `/v1/health`); the expected 22,050 Hz, mono, 16-bit must be confirmed against real SB-69 output.
- Header `X-Request-Id`: echo of the request id.
- Header `Cache-Control: no-store`.
- Body: the complete WAV file (no streaming in Sprint 6).

### 3.3 `DELETE /v1/speech/{requestId}` — cancel (OPTIONAL, AC-5)

Optional, best-effort. Implement it only if it is cheap for SB-70; the contract is satisfied without it. If implemented: response `204` whether the request was running, finished or unknown (idempotent). Nothing may depend on this call: the guarantee that stale audio is never played comes from the application (section 5).

## 4. Errors (AC-3)

All errors use `Content-Type: application/json` and this shape:

```json
{ "error": { "code": "text_too_long", "message": "Text exceeds 500 Unicode code points.", "requestId": "b6f1c0e2-..." } }
```

`message` is English for logs; the application shows its own Turkish message per `code`. The response never repeats the submitted text.

`error.requestId` is the request id only when a valid one was read from the body. If the body is not valid JSON, or `requestId` is missing or invalid, a valid id may not exist, so `error.requestId` is `null` (and the `X-Request-Id` header is omitted). The same applies to errors raised before the body is read (`unsupported_media_type`, `origin_not_allowed`). The application must handle `null` and associate such an error with the request it just sent by its own `fetch` call, not by id.

| HTTP | `code` | When |
| --- | --- | --- |
| 400 | `invalid_request` | Body is not valid JSON, `requestId` missing/invalid, or `text` is not a string |
| 400 | `empty_text` | `text` is empty or whitespace only after trimming |
| 413 | `text_too_long` | Trimmed text exceeds 500 Unicode code points |
| 415 | `unsupported_media_type` | `Content-Type` is not `application/json` |
| 403 | `origin_not_allowed` | `Origin` does not match the configured origin |
| 409 | `superseded` | The service knows a newer request (or an optional cancel) replaced this `requestId` before it could answer |
| 503 | `service_not_ready` | Model is still loading (`/v1/health` reports `loading`) |
| 503 | `model_load_failed` | Model load failed (`/v1/health` reports `failed`) |
| 500 | `synthesis_failed` | Engine error while generating audio |
| 504 | `synthesis_timeout` | Generation exceeded the server limit (section 6) |

Suggested Turkish messages (application side, SB-71): `service_not_ready` → "Ses servisi henüz hazır değil."; `model_load_failed` → "Ses modeli yüklenemedi."; `synthesis_failed` / `synthesis_timeout` → "Ses üretilemedi. Lütfen tekrar deneyin."; `text_too_long` → "Metin çok uzun."; `empty_text` → "Okunacak metin boş."; connection refused → "Ses servisine ulaşılamıyor." These are suggestions for the SB-71 owner.

## 5. Cancellation and stale-request rule (AC-5)

Rule: **audio belonging to an older or cancelled request must never start playing.**

Wording for the issue: an older synthesis operation may finish internally, but its audio must never be played after cancellation or replacement by a newer request. Whether Piper can actually stop an operation already in progress is **not yet known** and is not required.

Client (SB-71) — the mandatory guarantee:

1. The application keeps one `currentRequestId`. Every new confirmation generates a new id and replaces it. **When a new confirmation arrives while audio from the previous request is already playing, the application stops that audio immediately** (pause, reset, release the audio object URL) and aborts the previous in-flight `fetch` before sending the new request. Blocking the old response alone is not enough.
2. Before playing any received audio, the application checks that the response's `X-Request-Id` equals `currentRequestId` and that the request was not cancelled. Otherwise the audio is discarded and never given to the player.
3. When the user edits the text, leaves the screen, starts a new capture, or presses cancel, the application clears `currentRequestId`, aborts the in-flight `fetch` (AbortController), immediately stops any audio that is already playing, and releases the audio object URL.
4. Audio that arrives after step 3 is discarded even if the abort did not take effect.

Service (SB-70) — best effort, not a guarantee:

1. The service may process requests one at a time or in parallel; it is not required to interrupt synthesis already running. A superseded request may finish internally.
2. The service must not replay or cache audio by request id. If it knows a request was superseded before answering, it may reply `409 superseded` or drop the result.
3. The optional `DELETE` endpoint may mark an id as cancelled; its effect is only to avoid sending audio.

## 6. Timing

| Item | Value |
| --- | --- |
| Server synthesis limit | Set from SB-69 measurements on the demo computer **[TO MEASURE]**; on expiry `504 synthesis_timeout` |
| Client timeout per request | Set from the same measurements and **longer than the server limit by a margin** (so the client can receive the server's error response instead of cutting the request first); on timeout the application aborts and shows the Turkish error |
| Latency target | **[TO CONFIRM]** measured on the demo computer in SB-69; the contract does not promise a latency |

## 7. Privacy and logging

- No text, no audio and no request body are written to disk or logs.
- Logs may contain: time, `requestId`, text length, status code and duration.
- The service makes no outgoing network calls.

## 8. Test cases the contract must support

| # | Case | Expected |
| --- | --- | --- |
| 1 | Valid short Turkish text, service ready | `200 audio/wav`; `X-Request-Id` equals the request id |
| 2 | Text with Turkish characters (ç ğ ı İ ö ş ü) | Passes validation; audio generated when the service is ready; text is not corrupted |
| 3 | Empty or whitespace-only text | `400 empty_text`; `error.requestId` is the request id |
| 4 | Text of exactly 500 Unicode code points (including a case with characters outside the BMP, counted as one code point each) | **Passes the length check** (no `text_too_long`). `200 audio/wav` follows only if the service is ready and synthesis finishes within the server time limit; otherwise `503` or `504` |
| 5 | Text of 501 Unicode code points | `413 text_too_long` |
| 6 | Invalid JSON body | `400 invalid_request`; `error.requestId` is `null` |
| 7 | Valid JSON but `requestId` missing or invalid | `400 invalid_request`; `error.requestId` is `null` |
| 8 | Wrong `Origin` | `403 origin_not_allowed`; `error.requestId` is `null` |
| 9 | Service started, model still loading | `/v1/health` reports `loading`; `POST` returns `503 service_not_ready` |
| 10 | Model load failed | `/v1/health` reports `failed`; `POST` returns `503 model_load_failed`; the application shows the Turkish error and does not retry in a loop |
| 11 | Two requests in quick succession | Only the second request's audio is played by the application |
| 12 | New confirmation while the previous audio is already playing | The previous audio stops immediately; only the new request's audio plays |
| 13 | Cancel/edit before the response arrives | No audio plays (application-side check) |
| 14 | Browser reads `X-Request-Id` from a cross-origin response | Header is readable (`Access-Control-Expose-Headers`) |
| 15 | Service stopped | The application shows the Turkish "cannot reach service" message and does not use browser speech |

## 9. Out of scope

Streaming audio, multiple voices, voice or speed selection, authentication, remote access, persistence, and any browser-speech fallback.

## 10. Agreement (AC-6)

| Role | Person | Agreement |
| --- | --- | --- |
| Piper service owner (SB-70) | Emir | pending |
| Application connection owner (SB-71) | Yasmin | pending |
| Integration owner (SB-77) and planned reviewer | Ege | pending |

Open items to settle before agreement: real allowed origin and port conflict check (default 8001), final sample rate and voice name (from SB-69), timeout values (from measurements), whether the optional `DELETE` endpoint is implemented. Emir confirms the service side is implementable; Ege reviews the contract.

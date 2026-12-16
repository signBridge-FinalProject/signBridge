# SB-71 — Confirmed text to the local Piper service

- **Jira:** [SB-71](https://el-dili.atlassian.net/browse/SB-71)
- **Contract:** [SB-68](../SB-68_Piper_TTS_Service_Contract.md) · **Service:** SB-70 ([PR #74](https://github.com/signBridge-FinalProject/signBridge/pull/74), not merged when this was written; no service code is copied here)
- **Owner:** Yasmin Malgir
- **Status:** Client implemented and tested with mocks. Run against the real Piper service on a development computer (below). Listened to by Yasmin Malgir with requests traced in the service log, on a development computer. That computer is a **tested presentation candidate**; it is not confirmed as the final presentation computer.

## Behaviour

- Typing, editing and reviewing send no text and start no audio. Entering the review step calls `GET /v1/health`, which carries no text, so that "not ready" can be shown before confirmation.
- "Onayla ve seslendir" sends the reviewed sentence, trimmed only, to `POST http://127.0.0.1:<port>/v1/speech`. The text is never shortened, split or rewritten.
- A newer confirmation, "Durdur", "Düzenle", leaving the screen and `pagehide` invalidate the request, abort it, stop its audio and release its object URL.
- Every response, timer and audio event is checked against the request it belongs to. A response must carry the matching `X-Request-Id` and `audio/wav`.
- Errors are shown in Turkish. The browser speech engine of SB-59 is removed; there is no fallback.

## Time limits (agreed starting settings)

| Limit | Value |
| --- | --- |
| Server deadline | 10 s |
| Client timeout (`VITE_TTS_TIMEOUT_MS`), covering waiting, transfer and audio preparation, not listening | 15 s |
| Service startup limit | 60 s |

These are the agreed starting settings. They can be revised after measurements on the final presentation computer.

## Automated checks

`npm test` in `frontend/`; the speech cases are in [`speech.test.js`](../../frontend/src/speech/speech.test.js). `fetch`, audio and timers are mocks. They check logic only and do not render the React component.

## Real-service checks on a development computer (16 December 2026)

This computer is a **tested presentation candidate**. It is not confirmed as the final presentation computer.

| Item | Value |
| --- | --- |
| System | Windows 11 (10.0.26300), Python 3.11.9 (per-user, private venv), piper-tts 1.9.1, ONNX Runtime 1.32.0 |
| Service | SB-70 revision `15e1b30`, separate worktree, voice `tr_TR-dfki-medium`, both SHA-256 values matched |
| Application | `32cc710` plus the SB-71 changes of this branch, production preview at `http://127.0.0.1:4173` |

| Check | Observed |
| --- | --- |
| SB-70 tests with the real voice | 37 run: 32 passed, 5 skipped (they send SIGINT) |
| Listening address | `127.0.0.1:8001` only |
| Health | `ready`, 22,050 Hz |
| Another `Origin` on health; speech POST without `Origin` | 403 |
| `fetch` from the page at the application origin (embedded browser, run from the console on `/giris`, not through the confirm button) | 200 `audio/wav`, matching `X-Request-Id`, mono 16-bit, 22,050 Hz |

| Measurement | Result |
| --- | --- |
| Service start to `ready` | 8.31 s in the first smoke test; 3.33 s at the later service start |
| Smoke test: first request / five later short phrases | 0.12 s / 0.12–0.19 s |
| Smoke test: 500 code points | 3.26 s for 37.1 s of audio |
| Browser: 27 and 22 code points | 0.35 s and 0.21 s |
| Browser: 500 code points | 2.78 s for 32.3 s of audio |

Each figure comes from one run on one computer.

## Manual listening by Yasmin Malgir (16 December 2026, same computer)

Reported by Yasmin; not an independent check, and the assistant heard nothing.

- No sound on "İncele"; the sentence was read after "Onayla ve seslendir".
- While speaking, "Durdur", "Düzenle" and going to "Başlangıç" each stopped the sound at once, with no restart in 10 s.
- "Hastane" and "Hastane burada." were clear and complete, with no clipped ending heard.

**These observations are not evidence for Piper.** The service log holds no speech request from this session: its only requests are the earlier automated checks. The likely cause, not confirmed, is that the browser still ran a cached older build (the SB-59 browser voice) through the service worker. The listening check has to be repeated with the request visible in the service log.

### Retest with the request traced to Piper

- **Service stopped:** in a private Chrome window, Yasmin saw "Ses servisine ulaşılamıyor." after confirmation.
- **Service running:** Yasmin heard nothing on "İncele" and heard the sentence after "Onayla ve seslendir". The service log holds exactly one speech request for this attempt:

| Time (local) | `requestId` | Code points | Status | Duration |
| --- | --- | --- | --- | --- |
| 2026-12-16 22:20:54 | `97029402-5fa1-4c23-8b7a-6c5569503f35` | 27 | 200 | 358 ms |

Further attempts in the same private window, matched against the service log (all status 200):

| Time (local, 16 December 2026) | `requestId` | Code points | Duration |
| --- | --- | --- | --- |
| 22:25:33 | `105f2d67-b578-4242-8308-fb90a0e89f5a` | 27 | 280 ms |
| 22:25:47 | `4a3510cf-c5d6-45b3-9dcb-5a4c5cc88e78` | 27 | 186 ms |
| 22:25:53 | `112bfa4d-3252-4972-8917-713cf14ddf35` | 27 | 250 ms |
| 22:26:53 | `2586faba-1204-4378-869e-53fa5a773cfd` | 14 | 281 ms |
| 22:27:03 | `dfb153f9-ef02-47f5-bfd4-39a3afa3ccaa` | 7 | 250 ms |

Yasmin reported:

- "Durdur", "Düzenle" and going to "Başlangıç" each cut the sound at once, with no restart in 10 s. These match the three 27-code-point requests by count and order; the log does not record which button was pressed.
- "Hastane" and "Hastane burada." were clear and complete (the 7 and 14 code point requests).

**Limit:** the three stop checks used a short sentence (27 code points, about 2 s of audio), not a long one, so the window for hearing a cut was small. The log shows request arrival and status only, not playback or cancellation.

## Final checks (17 December 2026, same computer)

- **Session reload:** with the service running, Yasmin reloaded with Ctrl+R and reported that the session stayed signed in.
- **Ctrl+C on Windows:** Yasmin pressed Ctrl+C in the service terminal. The log showed `stopping` and `stopped` (00:48:28), the launcher, service and worker processes had exited, port 8001 was free and the preview stayed up. The service had handled no speech request in that run, so this does not cover stopping during synthesis.
- **O-2, service off:** Yasmin reported hearing no sound. The requested steps were a double click on "Onayla ve seslendir", 15 s of listening and one repeat; this is not the SB-58 V9 setup. **No browser record of the `/v1/speech` requests was captured**, the stopped service logged nothing and the exact time was not noted, so the page's requests could not be compared with what was heard.

## Acceptance criteria

| Criterion | Evidence | Assessment |
| --- | --- | --- |
| AC-1: no speech without explicit confirmation | Unit tests; with the real service, no speech request reached the log on "İncele", and Yasmin heard nothing | Met |
| AC-2: final confirmed text sent per SB-68 | Unit test of the request body, ID and headers; real service answered 200 for each confirmation | Met |
| AC-3: cancellation or a newer request prevents older audio | Unit tests for late responses, timers, audio events and a newer request; manual stop checks above | Met by automated tests. A newer request during an older one was not tried by hand (the button is disabled while busy) |
| AC-4: clear Turkish failure message, no browser TTS | Unit tests; with the service stopped Yasmin saw "Ses servisine ulaşılamıyor." in a private window; browser engine removed | Met. `loading` and `failed` were tested with mocks only |
| AC-5: recheck SB-58/SB-59 observations and record status | Table below | Recorded; both remain open |

## SB-58 / SB-59 observations (AC-5)

| Observation | Status |
| --- | --- |
| O-1: confirmations without audible speech; only one of four "Düzenle" stops confirmed by ear | **Open.** The silent confirmation was not reported in the six traced Piper confirmations, and "Düzenle" and "Durdur" each stopped the sound once. That is too few runs, with short audio and another engine, to explain or close the original observation. |
| O-2: a sound that matched no page speech call | **Not observed again; open.** No unexpected sound in the service-off check of 17 December 2026 (below). No browser request record was captured, the original source was never identified and the engine has changed. |

## Handover

- **State:** SB-71 client in review. It needs the SB-70 service ([PR #74](https://github.com/signBridge-FinalProject/signBridge/pull/74)); **merge SB-70 first**, because this change removes the browser voice.
- **Run:** start the service as in the SB-70 document, then `npm run build` and `npm run preview -- --host 127.0.0.1 --port 4173 --strictPort` in `frontend/`.
- **Servers:** the service and preview were stopped on 16 December 2026 at 22:33. Both were started again on 17 December; the service was then stopped with Ctrl+C and the preview was left running at that time. The SB-70 worktree, the private environment and the voice files were kept.
- **Old cached build:** the service worker serves the previous shell until every tab of the origin is closed. An earlier listening session reached no Piper request for this likely reason (not confirmed) and is not counted. Check the on-screen notice mentions the local speech service before a test.
- **Left to do:**
  - Confirm the final presentation computer; repeat the checks there if it is a different one.
  - Stop checks with long audio and during preparation; a newer confirmation by hand where possible.
  - Real-service `loading` and `failed` states.
  - Recheck O-1 and O-2 following the SB-58 protocol.

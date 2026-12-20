# SB-86 — Demo run guide and computer setup

- **Jira:** [SB-86](https://el-dili.atlassian.net/browse/SB-86)
- **Owner:** Barış. **Planned reviewer:** Emir.
- **Depends on:** [SB-70](../SB-70_Local_Piper_Service.md) (Piper service), [SB-77](SB-77_Sign_to_Speech.md) (end-to-end flow)
- **Status:** Draft based on the SB-70/SB-77/SB-83/SB-84/SB-85 records; not yet run start-to-finish on the final presentation computer with the merged `main` revision. See [Section 6](#6-open-items-before-25-december).

## 1. Objective

Make application, session handling, Piper and camera startup reproducible on the presentation computer, so anyone on the team — not only whoever built it — can start the demo from a cold stop.

## 2. One-page startup guide (AC-1)

Start with Piper and the preview server stopped and all app tabs closed. Open two terminals at the repository root. Start the processes in the order below and leave both running throughout the demo.

### 2.1 Start the Piper service

Needs the private Python 3.11 environment and voice files set up once per computer, per [SB-70's setup section](../SB-70_Local_Piper_Service.md#setup) (`backend/tts/requirements.txt`, the pinned `tr_TR-dfki-medium` voice, SHA-256-checked). Then, every time:

```powershell
# Windows PowerShell — replace this path with the private folder from setup
$root = "C:\path\to\private\sb70"
$env:SIGNBRIDGE_TTS_MODEL = "$root\voice\tr_TR-dfki-medium.onnx"
& "$root\venv\Scripts\python.exe" backend/tts/piper_service.py
```

```sh
# macOS — replace this path with the private folder from setup
ROOT="/path/to/private/sb70"
SIGNBRIDGE_TTS_MODEL="$ROOT/voice/tr_TR-dfki-medium.onnx" "$ROOT/venv/bin/python" backend/tts/piper_service.py
```

Wait for `listening on http://127.0.0.1:8001 ...` and then `voice ready after ... s (sample rate ... Hz)`. Confirm with `curl http://127.0.0.1:8001/v1/health` → `{"status": "ready", ...}`.

### 2.2 Start the application

Prerequisites, once per computer: Node.js ≥ 22.12 (`package.json` `engines`), and on Windows, if PowerShell script execution is disabled, run `npm.cmd` instead of `npm` (frontend README). Create `frontend/.env.local` with `DEMO_USERNAME` and `DEMO_PASSWORD` (no `VITE_` prefix — these stay server-only) set to the demo account; this file is never committed.

```sh
cd frontend
npm ci              # first time on this computer, or after a dependency change
npm run fetch-model # first time on this computer: downloads the MediaPipe Holistic Landmarker model (needs internet)
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

`npm run build` only runs `prepare-assets` (copies the MediaPipe WASM runtime into `public/wasm`) — it does **not** download the Holistic Landmarker model itself. Skipping `npm run fetch-model` on a fresh computer means the camera fails later with "MediaPipe işaret-izleme modeli yüklenemedi…". See [Section 5](#5-asset-locations-and-versions-ac-4) for the model's checksum. Serving only `dist/` (a static file server) does **not** provide sign-in or session middleware; it must be `npm run preview` (or `npm run dev` for development), per the [frontend README](../../frontend/README.md#build-and-preview).

### 2.3 Run the demo

1. Open `http://127.0.0.1:4173/giris` in Chrome. Close any older tabs of the app first — the service worker can otherwise serve a cached older build.
2. Sign in with the demo account (`frontend/.env.local`, set once per computer, never committed).
3. Go to `/isaretten-sese`. On a fresh load the button reads **"SB-83 modelini seç"** (it only becomes "Modeli değiştir" once a model is already loaded); click it and select the private runtime model JSON (`runtime-model-sb64-all365-v1.json` — see [Section 5](#5-asset-locations-and-versions-ac-4)). The app verifies its checksum itself; a wrong file is rejected with "Model yüklenemedi veya doğrulanamadı…", not a silent failure.
4. Choose **Kamera**, then click **"Kamerayı aç"** and grant the camera permission when Chrome asks. Confirm the live preview appears.
5. Click **"Başla"**, then sign one of HASTANE, DOKTOR or YARDIM. Click **"Bitti"**, check the recognised sign and FPS reading, then **"Metne aktar"**.
6. On **"Metni kontrol edin"**, edit the Turkish text if needed, then click **"İncele"** — only after that does **"Onayla ve seslendir"** appear. Click it and confirm the sentence is spoken audibly before moving on: the status line (not the button) shows "Seslendirme tamamlandı…" when done.

## 3. Verification from a stopped state (AC-2)

The earlier evidence comes from [SB-70's own demo-computer checklist](../SB-70_Local_Piper_Service.md#demo-computer-checklist-ac-5-ac-6), run on **Yasmin's Windows 11 computer — the tested presentation candidate** — on 16 December 2026, at an earlier revision (`15e1b30`/`32cc710`). Six audible confirmations were recorded on 16 December. The successful session reload with Piper running was reported on 17 December.

Separately, the live-camera → recognition → edit → confirm → audible-Piper flow and a recoverable-failure/retry case were verified on 19–20 December 2026 at revision `74f4050` (squash-merged into `main` as `6999535`), on two team members' own laptops (not the presentation candidate) — see the evidence posted on [PR #82](https://github.com/signBridge-FinalProject/signBridge/pull/82).

### 21 December 2026 — live Windows walkthrough (UTC+3)

The team requested an interim run while the presentation computer is undecided. We used a Windows 11 Home laptop (build 26300, ASUS FHD webcam), Chrome 159.0.8154.110, Node 24.14.0 and Python 3.11.18. The app and Piper ran from a separate checkout of `main` at `143d8c8e666bc45a18b1f642cc005db75137a2e1` with no source edits. The build refreshed two tracked WASM JavaScript files with line-ending differences only. The private classifier, MediaPipe model and both Piper voice files matched their expected SHA-256 values.

- Both ports were idle before startup. Piper listened on loopback and reported ready in 4.27 s. `GET /v1/health` returned `{"status":"ready","voice":"tr_TR-dfki-medium","sampleRate":22050}`. The production preview then started on `127.0.0.1:4173`.
- Playwright opened a fresh Chrome profile, signed in with a local test account and reloaded the protected page. Session POST and subsequent GET returned 204. The page remained accessible. Chrome camera permission was granted through the test harness for this origin. The manual permission prompt was not tested.
- A deliberately short capture showed “Yakalama çok kısa sürdü”. **Tekrar dene** restored **Başla**. Several later attempts also required retries. Keep a hand and the upper body visible throughout the sign and finish promptly. For the later attempts the harness clicked **Bitti** about three seconds after the operator clicked **Başla**. The operator reviewed and confirmed speech manually.

| Live sign | FPS when the result appeared | Piper and browser outcome |
|---|---:|---|
| HASTANE | 14.6 | HTTP 200, server time 141 ms, playback completed |
| DOKTOR | 13.8 | HTTP 200, server time 327 ms, playback completed after retries |
| YARDIM | 12.5 | Recognised after retry. The operator confirmed successful audible playback. |

The operator confirmed successful runs for all three signs. The captured Piper log contains two speech requests, for HASTANE and DOKTOR. YARDIM playback was verified by the operator. Repeat the walkthrough on the selected presentation computer as described in Section 6. FPS values are snapshots, not sustained rates. No network-disabled run was performed.

## 4. Troubleshooting checklist (AC-3)

| Symptom | Check | Fix |
|---|---|---|
| Piper won't start: `error: port 8001 on 127.0.0.1 is already in use` | `Get-NetTCPConnection -LocalPort 8001 -State Listen \| Select-Object OwningProcess` (Windows) / `lsof -nP -iTCP:8001 -sTCP:LISTEN` (macOS) | Stop the other process, or set `SIGNBRIDGE_TTS_PORT`. If you change the port, also set `VITE_TTS_PORT` in `frontend/.env.local` and re-run `npm run build` — `VITE_` values are baked in at build time, so the browser won't pick up a runtime-only change |
| Piper stuck: one request never returns, later ones get `504` | `/v1/health` still answers | Ctrl+C in the Piper terminal, restart; if the terminal is gone, find and stop the listening process (same commands as above), then restart |
| Piper reports `model_load_failed` or `/v1/health` is `failed` | Voice/config SHA-256 (see [Section 5](#5-asset-locations-and-versions-ac-4)) | Set `SIGNBRIDGE_TTS_MODEL` to the full path of `tr_TR-dfki-medium.onnx` with `tr_TR-dfki-medium.onnx.json` beside it. Re-download any file that fails verification and restart Piper |
| No sound after "Onayla ve seslendir" | Browser console for a failed `POST` to `127.0.0.1:8001`; Piper terminal still running and `ready` | Restart Piper (above); confirm the app's origin is exactly `http://127.0.0.1:4173` (Piper rejects any other `Origin` with 403) |
| Audio plays but goes to the wrong device, or nothing is heard even though Piper and the app both report success | OS sound output device and volume/mute | Before the demo, check the OS audio output is set to whatever the audience will hear (laptop speakers vs. projector/HDMI) and isn't muted |
| App shows an old build / login or capture UI looks outdated after an update | Service worker cache | Close every tab of the app, hard-reload, or clear site data for `127.0.0.1:4173` in Chrome settings, then reopen |
| Camera preview is black or capture never starts | Chrome's site permissions for `127.0.0.1:4173` | `chrome://settings/content/siteDetails?site=http%3A%2F%2F127.0.0.1%3A4173` → Camera → Allow; reload |
| "Kamera başka bir uygulama tarafından kullanılıyor." | Another app (Teams, Zoom, OBS, a screen-share tool) is holding the camera | Close the other app, then retry |
| "Kamera izni reddedildi…" | Chrome's site permissions for `127.0.0.1:4173` | Same fix as the black-preview row above |
| "MediaPipe işaret-izleme modeli yüklenemedi…" | `frontend/public/models/holistic_landmarker.task` missing on this computer | Run `npm run fetch-model` (needs internet), then `npm run build` again |
| "Bu yakalama kullanılamadı (el ve poz birlikte yeterince izlenemedi)" | Hand/pose both need to be visible | Move closer to frame, improve lighting, click **"Tekrar dene"** |
| FPS reads well under 15 | Compare with [PR #82](https://github.com/signBridge-FinalProject/signBridge/pull/82) (11–20 FPS) and [SB-87](https://github.com/signBridge-FinalProject/signBridge/pull/85) (9.1–19.2 FPS during capture, about 9.6–9.8 FPS at recognition) | Note the reading in the demo log; it does not block the flow but is worth knowing ahead of time |
| Sign-in fails or `/giris` won't load | `npm run preview` (not just `dist/`) is running; correct port | Restart per [Section 2.2](#22-start-the-application) |
| Everyone is signed out after restarting `npm run preview` | Sessions are kept in memory only; restarting `npm run preview` ends all of them | Sign in again. Restarting Piper alone should preserve the session |

Network note: `npm ci`, `npm run fetch-model`, and the one-time Piper voice download (Section 2.1) all need internet. Do these before the presentation, ideally the day before. Nothing in the run itself (Section 2.3) is known to need the network, but that has not been tested with networking disabled — see the offline note below.

## 5. Asset locations and versions (AC-4)

The WASM runtime is tracked in the tested revision and refreshed by the build. Keep the classifier, Holistic model and Piper voice files outside version control.

| Asset | Where it comes from | Where it lives locally | Version / integrity check |
|---|---|---|---|
| MediaPipe Tasks WASM runtime | `npm ci` installs `@mediapipe/tasks-vision`; `npm run prepare-assets` (runs automatically on `build`/`dev`) copies it | `frontend/public/wasm/` | `@mediapipe/tasks-vision` pinned to `1.3.0` in `frontend/package.json` |
| MediaPipe Holistic Landmarker model | `npm run fetch-model` in `frontend/` — downloads from an unpinned Hugging Face `main` URL in `frontend/scripts/fetch-model.mjs`, not a pinned model-card link | `frontend/public/models/holistic_landmarker.task` | The script does **not** verify the hash itself — it only prints the SHA-256 after a fresh download, and prints nothing if the file already exists and is skipped. The expected hash is the only real version anchor; check it manually: `Get-FileHash <path> -Algorithm SHA256` (Windows) / `shasum -a 256 <path>` (macOS), expect `e2dab61191e2dcd0a15f943d8e3ed1dce13c82dfa597b9dd39f562975a50c3f8`, 13,683,609 bytes |
| Piper Turkish voice (`tr_TR-dfki-medium`) | Downloaded once per computer per [SB-70's setup steps](../SB-70_Local_Piper_Service.md#setup), pinned to `piper-voices` revision `58a8b9408e89ae616f72cdef2df05ebce43aa58d` | A private folder **outside** the repository, path given to `SIGNBRIDGE_TTS_MODEL` | Voice/config SHA-256 pinned in the SB-70 doc; the service checks both at every start. Engine version: `piper-tts==1.9.1` (`backend/tts/requirements.txt`) |
| Classifier runtime model (`runtime-model-sb64-all365-v1.json`) | SB-83 private handover package | Loaded through the app's own file picker ("SB-83 modelini seç" / "Modeli değiştir" — see [Section 2.3](#23-run-the-demo)), not a server path | `MODEL_VERSION = 'sb64-all365-v1'`, checksum hardcoded in `frontend/src/recognition/inference.js` as `MODEL_SHA256` = `75e769786b3b853e3259b6e2ba7800cb6803f2bbb484970005a5a7f39e2bff19`; the app itself rejects a mismatching file. Worth checking this value against the private file before the presentation, not only relying on the app's own check |

**Offline operation:** not claimed here. The production build's service worker caches the app shell after a first successful online load (per the [frontend README](../../frontend/README.md#build-and-preview)), but this guide has not yet been run with networking disabled end to end — see [Section 6](#6-open-items-before-25-december). Piper and the classifier model are local-only by design regardless of network state (no outbound calls once set up, per SB-70 section "Privacy and logging"), but that is not the same as a tested offline claim for the whole flow.

## 6. Open items before 25 December

- Run this guide start-to-finish, from a stopped state, on the actual presentation computer at the current `main` revision (`6999535` or later), and record the outcome in Section 3. Include the date, computer/OS, `git rev-parse HEAD` output, any uncommitted changes, Chrome version, the `/v1/health` output, whether the session survives a reload, at least one audible end-to-end run each for HASTANE, DOKTOR and YARDIM, and one recoverable-failure-and-retry case. Record the observed FPS. If using a different computer from the SB-70 candidate, repeat the [full SB-70 checklist](../SB-70_Local_Piper_Service.md#demo-computer-checklist-ac-5-ac-6).
- Do one real network-disabled run before claiming offline operation anywhere.
- Confirm which computer is actually used for 25 December — Yasmin's Windows machine is the only one with a recorded full checklist so far (SB-70), but that was at an earlier revision.

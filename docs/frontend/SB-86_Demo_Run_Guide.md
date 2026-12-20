# SB-86 — Demo run guide and computer setup

- **Jira:** [SB-86](https://el-dili.atlassian.net/browse/SB-86)
- **Owner:** Barış. **Planned reviewer:** Emir.
- **Depends on:** [SB-70](../SB-70_Local_Piper_Service.md) (Piper service), [SB-77](SB-77_Sign_to_Speech.md) (end-to-end flow)
- **Status:** Draft from a stopped-state walkthrough and the SB-70/SB-77/SB-83/SB-84/SB-85 records; not yet run start-to-finish on the final presentation computer with the merged `main` revision. See [Section 6](#6-open-items-before-25-december).

## 1. Objective

Make application, session handling, Piper and camera startup reproducible on the presentation computer, so anyone on the team — not only whoever built it — can start the demo from a cold stop.

## 2. One-page startup guide (AC-1)

Two processes, started in this order, both left running in their own terminal for the whole demo.

### 2.1 Start the Piper service

Needs the private Python 3.11 environment and voice files set up once per computer, per [SB-70's setup section](../SB-70_Local_Piper_Service.md#setup) (`backend/tts/requirements.txt`, the pinned `tr_TR-dfki-medium` voice, SHA-256-checked). Then, every time:

```powershell
# Windows PowerShell — adjust $root to the private folder used at setup time
$env:SIGNBRIDGE_TTS_MODEL = "$root\voice\tr_TR-dfki-medium.onnx"
& "$root\venv\Scripts\python.exe" backend/tts/piper_service.py
```

```sh
# macOS — adjust $ROOT
SIGNBRIDGE_TTS_MODEL="$ROOT/voice/tr_TR-dfki-medium.onnx" "$ROOT/venv/bin/python" backend/tts/piper_service.py
```

Wait for `listening on http://127.0.0.1:8001 ...` and then `voice ready after ... s (sample rate ... Hz)`. Confirm with `curl http://127.0.0.1:8001/v1/health` → `{"status": "ready", ...}`.

### 2.2 Start the application

```sh
cd frontend
npm ci              # first time on this computer, or after a dependency change
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

`npm run build` runs `prepare-assets` first (copies the MediaPipe WASM runtime into `public/wasm`) — see [Section 5](#5-asset-locations-and-versions-ac-4) for where the model files themselves come from. Serving only `dist/` (a static file server) does **not** provide sign-in or session middleware; it must be `npm run preview` (or `npm run dev` for development), per the [frontend README](../../frontend/README.md#build-and-preview).

### 2.3 Run the demo

1. Open `http://127.0.0.1:4173/giris` in Chrome. Close any older tabs of the app first — the service worker can otherwise serve a cached older build.
2. Sign in with the demo account (`frontend/.env.local`, set once per computer, never committed).
3. Go to `/isaretten-sese`. Click **"Modeli değiştir"** and select the private runtime model JSON (`runtime-model-sb64-all365-v1.json` — see [Section 5](#5-asset-locations-and-versions-ac-4)). The app verifies its checksum itself; a wrong file is rejected with a message, not a silent failure.
4. Choose **Kamera**, grant the camera permission when Chrome asks, and confirm the live preview appears.
5. Sign one of HASTANE, DOKTOR or YARDIM. On "Bitti", check the recognised sign and FPS reading, then **"Metne aktar"**.
6. On **"Metni kontrol edin"**, edit the Turkish text if needed, then **"Onayla ve seslendir"**. Confirm the sentence is spoken audibly before moving on — the button itself says "Seslendirme tamamlandı" when done.

## 3. Verification from a stopped state (AC-2)

The checklist below is [SB-70's own demo-computer checklist](../SB-70_Local_Piper_Service.md#demo-computer-checklist-ac-5-ac-6), run on **Yasmin's Windows 11 computer — the tested presentation candidate** — on 16 December 2026, at an earlier revision (`15e1b30`/`32cc710`). It covers starting from stopped, the session surviving a reload with Piper running, and six audible confirmations end to end.

Separately, the live-camera → recognition → edit → confirm → audible-Piper flow and a recoverable-failure/retry case were verified on 19–20 December 2026 at the current merged revision (`74f4050`, now on `main`), on two team members' own laptops (not the presentation candidate) — see the evidence posted on [PR #82](https://github.com/signBridge-FinalProject/signBridge/pull/82).

**Not yet done:** the full checklist has not been repeated on the presentation candidate (or whichever computer is finally used) at the current merged revision. AC-2 is not closed until that happens — this is the main item in [Section 6](#6-open-items-before-25-december).

## 4. Troubleshooting checklist (AC-3)

| Symptom | Check | Fix |
|---|---|---|
| Piper won't start: `error: port 8001 on 127.0.0.1 is already in use` | `Get-NetTCPConnection -LocalPort 8001 -State Listen \| Select-Object OwningProcess` (Windows) / `lsof -nP -iTCP:8001 -sTCP:LISTEN` (macOS) | Stop the other process, or set `SIGNBRIDGE_TTS_PORT` and tell whoever owns the client about the new port |
| Piper stuck: one request never returns, later ones get `504` | `/v1/health` still answers | Ctrl+C in the Piper terminal, restart; if the terminal is gone, find and stop the listening process (same commands as above), then restart |
| Piper reports `model_load_failed` or `/v1/health` is `failed` | Voice/config SHA-256 (see [Section 5](#5-asset-locations-and-versions-ac-4)) | Re-download or re-point `SIGNBRIDGE_TTS_MODEL` at the checksummed voice folder |
| No sound after "Onayla ve seslendir" | Browser console for a failed `POST` to `127.0.0.1:8001`; Piper terminal still running and `ready` | Restart Piper (above); confirm the app's origin is exactly `http://127.0.0.1:4173` (Piper rejects any other `Origin` with 403) |
| App shows an old build / login or capture UI looks outdated after an update | Service worker cache | Close every tab of the app, hard-reload, or clear site data for `127.0.0.1:4173` in Chrome settings, then reopen |
| Camera preview is black or capture never starts | Chrome's site permissions for `127.0.0.1:4173` | `chrome://settings/content/siteDetails?site=http%3A%2F%2F127.0.0.1%3A4173` → Camera → Allow; reload |
| "Bu yakalama kullanılamadı (el ve poz birlikte yeterince izlenemedi)" | Hand/pose both need to be visible | Move closer to frame, improve lighting, click **"Tekrar dene"** |
| FPS reads well under 15 | This computer vs. the ones already measured (11–20 FPS range so far; see PR #82) | Note the reading in the demo log; it does not block the flow but is worth knowing ahead of time |
| Sign-in fails or `/giris` won't load | `npm run preview` (not just `dist/`) is running; correct port | Restart per [Section 2.2](#22-start-the-application) |

## 5. Asset locations and versions (AC-4)

None of these are committed to the repository.

| Asset | Where it comes from | Where it lives locally | Version / integrity check |
|---|---|---|---|
| MediaPipe Tasks WASM runtime | `npm ci` installs `@mediapipe/tasks-vision`; `npm run prepare-assets` (runs automatically on `build`/`dev`) copies it | `frontend/public/wasm/` | `@mediapipe/tasks-vision` pinned to `1.3.0` in `frontend/package.json` |
| MediaPipe Holistic Landmarker model | `npm run fetch-model` in `frontend/`, or manually from the model card linked in `frontend/scripts/fetch-model.mjs` | `frontend/public/models/holistic_landmarker.task` | SHA-256 printed by the fetch script; matches the SB-76/SB-57 bundle, `e2dab61191e2dcd0a15f943d8e3ed1dce13c82dfa597b9dd39f562975a50c3f8` |
| Piper Turkish voice (`tr_TR-dfki-medium`) | Downloaded once per computer per [SB-70's setup steps](../SB-70_Local_Piper_Service.md#setup) | A private folder **outside** the repository, path given to `SIGNBRIDGE_TTS_MODEL` | Voice/config SHA-256 pinned in the SB-70 doc; the service checks both at every start |
| Classifier runtime model (`runtime-model-sb64-all365-v1.json`) | SB-83 private handover package | Loaded through the app's own "Modeli değiştir" file picker, not a server path | `MODEL_VERSION = 'sb64-all365-v1'`, checksum hardcoded in `frontend/src/recognition/inference.js` as `MODEL_SHA256`; the app itself rejects a mismatching file |

**Offline operation:** not claimed here. The production build's service worker caches the app shell after a first successful online load (per the [frontend README](../../frontend/README.md#build-and-preview)), but this guide has not yet been run with networking disabled end to end — see [Section 6](#6-open-items-before-25-december). Piper and the classifier model are local-only by design regardless of network state (no outbound calls once set up, per SB-70 section "Privacy and logging"), but that is not the same as a tested offline claim for the whole flow.

## 6. Open items before 25 December

- Run this guide start-to-finish, from a stopped state, on the actual presentation computer at the current `main` revision, and record the outcome (same shape as [SB-70's checklist](../SB-70_Local_Piper_Service.md#demo-computer-checklist-ac-5-ac-6)).
- Do one real network-disabled run before claiming offline operation anywhere.
- Confirm which computer is actually used for 25 December — Yasmin's Windows machine is the only one with a recorded full checklist so far (SB-70), but that was at an earlier revision.

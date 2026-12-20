# SignBridge-TR frontend

SB-54 introduces a Turkish-language PWA shell for the project’s TİD ↔ Turkish interface. We chose **React with Vite** because this milestone needs client-side routing, reusable components and a static build that runs independently of the backend. There is no server-rendering or server-side data requirement to justify Next.js here. SB-56 adds a single local demo account. The Vite development and preview servers handle its session on the same origin. Icons and fonts ship with the app.

## Run locally

Use Node.js 22.12 or newer with npm. Create `frontend/.env.local` on your own machine. Set `DEMO_USERNAME` and `DEMO_PASSWORD` to your chosen demo username and a strong, unique demo password (one `NAME=value` per line). This file is ignored by Git. Keep the names server-only: do not add a `VITE_` prefix. Restart the dev or preview server after changing the account.

From the repository root:

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open <http://127.0.0.1:5173/> and sign in to reach the mode selection. On Windows with PowerShell script execution disabled, use `npm.cmd` for `npm`. Press Ctrl+C to stop the server.

## Build and preview

From `frontend/`, run:

```sh
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

Open <http://127.0.0.1:4173/>. The build writes the app and a versioned service worker to `dist/`. Only the production build registers the worker. After a first successful online installation of the worker, it serves the shell, icons and fonts offline. The local demo needs the preview or dev server for sign-in, protected navigation and logout. Serving only `dist/` does not provide the session endpoint. The keyboard and installation guides remain public and available offline after installation.

## Speech service

Speech needs the local Piper service (SB-70) running on `127.0.0.1:8001`. The service accepts one origin, by default `http://127.0.0.1:4173`, so use the build and preview commands above; the dev server on port 5173 is rejected unless the service is configured for it. Without the service the screen works and shows a Turkish error after confirmation.

Optional build-time settings (restart `dev`, or rebuild for `preview`):

| Variable | Default | Meaning |
| --- | --- | --- |
| `VITE_TTS_PORT` | `8001` | Service port. The host is always `127.0.0.1`. |
| `VITE_TTS_TIMEOUT_MS` | `15000` | Client timeout until audio starts. **Provisional**, not agreed. |

## Add a screen

Register a child route under `Layout` in [src/main.jsx](src/main.jsx). Each screen renders one descriptive `h1` with `tabIndex={-1}`. The [shared layout](src/Layout.jsx) supplies the skip link, navigation, main landmark and footer. On a pathname change it sets the document title from the heading and moves focus there, including on browser Back and Forward. Initial loading leaves the skip link first in the tab order.

The public login is `/giris`. The current application routes are `/`, `/isaretten-sese`, `/sesten-isarete`, `/iki-yonlu`, `/hizli-ifadeler`, `/klavye` and `/kurulum`, with a recovery link for unknown paths. SB-54 covers MF1’s PWA launch foundation and MF12’s shared navigation and reading experience. SB-55 adds the mode selection on the home page and four static screen shells ([record](../docs/frontend/SB-55_Screen_Shells.md)). SB-59 adds typed-sentence speech to `/iki-yonlu`: the user enters, reviews and explicitly confirms a Turkish sentence ([record](../docs/frontend/SB-59_Turkish_Speech_Prototype.md)). Since SB-71 the confirmed sentence is spoken by the local Piper service instead of the browser voice, with no browser-speech fallback ([record](../docs/frontend/SB-71_Piper_Client.md)). Run `npm test` for its automated checks.

### SB-77 sign-to-speech pilot

1. Run `npm run fetch-model` before starting Vite or building. This downloads the public MediaPipe bundle. Start [local Piper](../docs/frontend/SB-71_Piper_Client.md).
2. Sign in, open **İşaretten sese** and select the private [SB-83 runtime export](../docs/datasets/SB-83_Model_Environment_Handover.md) from outside the repository. The browser checks its SHA-256 locally. Never put this file in public assets.
3. Open the camera, choose **Başla**, perform one sign and choose **Bitti**. [SB-74](../docs/frontend/SB-74_Browser_Inference.md) requires a pose and at least one hand together in at least half the frames. Other movements can still be classified as one of the three pilot signs.
4. Check the original prediction, choose **Metne aktar**, edit the draft and choose **İncele**. Only **Onayla ve seslendir** sends the reviewed text to Piper. Choose **Yeni yakalama** to discard the draft and stop audio.
5. Test DOKTOR, HASTANE and YARDIM separately. Record revision, environment, intended sign, original prediction, review and playback outcome, including failures. Keep private assets, identifiers and personal data out of the record.

### SB-80 recorded input

After selecting the model, choose **Yerel video**, **Video seç** and **Başla** with a permitted local clip. The **KAYITLI GİRDİ (RECORDED INPUT)** label stays with the capture panel through processing and review. **Videoyu kapat** or switching to **Kamera** clears the recorded session. The same landmark, feature and logistic regression pipeline processes both sources.

For the optional browser check, use installed Chrome and make the Playwright Node package available to the script (for example, via `NODE_PATH`). From `frontend`, run `npm run dev -- --host 127.0.0.1 --port 5178 --strictPort`. In another terminal in the same directory run:

```sh
node --env-file=.env.local scripts/check-recorded-input.cjs "<private-runtime-model>" "<permitted-sign-video>"
```

On 20 December 2026 the SB-80 working tree based on `6999535` passed this check on Windows with Node 24.14.0, headless Chrome 159.0.8154.110 and a 390 × 720 viewport. The label was visible at all four sampled playback events and after Escape and scrolling in both directions. Editing the transferred text and reviewing it left the original prediction unchanged. Switching to camera cleared the result and label. An earlier attempt with another clip returned a short-capture warning. The check requires a clip that passes the existing capture thresholds and stops before speech submission. It does not measure classification accuracy.

## Verify the local demo

| Action | Expected result |
| --- | --- |
| Open `/iki-yonlu` directly in a fresh browser context. | The login screen opens at `/giris`. |
| Submit a wrong password and try the protected URL again. | A Turkish error appears. Access still requires login. |
| Sign in with the configured account, open a mode, and refresh. | Login opens the existing mode selection. Refresh preserves the selected mode and session. |
| Choose “Çıkış yap”, use Back, reload, and open a protected URL directly. | Protected screens require a new login in each case. |
| After the production worker activates, go offline and reload `/klavye`. | The guide remains available. Protected routes require a live session check. |
| Navigate via Tab, Enter, Back and Forward at mobile and desktop widths. | Labels, focus outlines, a skip link and a descriptive page heading remain available. |

The server issues an opaque HttpOnly session cookie and keeps sessions in memory for up to four hours. Restarting the server ends all sessions. Use the loopback URLs above for the semester demo. This setup is for one local demo account.

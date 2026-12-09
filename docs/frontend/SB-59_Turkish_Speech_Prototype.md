# SB-59 — Speak a User-Confirmed Turkish Sentence in the Conversation Screen

- **Jira:** [SB-59](https://el-dili.atlassian.net/browse/SB-59)
- **Depends on:** [SB-55](https://el-dili.atlassian.net/browse/SB-55) (conversation screen shell). Independent verification is planned in [SB-58](https://el-dili.atlassian.net/browse/SB-58).
- **Status:** Implementation and automated checks done. One manual listening pass reported on Chrome/Windows (section 8). The unavailable-voice case was checked with a documented browser test setup. Independent verification (SB-58), review, merge and Confluence/Jira updates are pending.

## 1. Scope

The existing `/iki-yonlu` screen gets a text-driven speech prototype: the user types a Turkish sentence, reviews it, optionally edits it, and explicitly confirms. Only then is the sentence spoken once. It works without camera, microphone, sign recognition, backend or account, so it can be demonstrated on its own. The camera, microphone, sign and transcript areas of the screen remain placeholders.

This prototype does not verify the sign recognition or translation pipeline, and it does not verify SoW criterion 12 as a whole. It covers only speaking a user-confirmed typed sentence with a browser voice.

## 2. User flow

1. **Enter** a sentence in the labelled field "Türkçe cümle". Typing and editing never speak.
2. **İncele** (review) shows the exact sentence that will be spoken.
3. **Düzenle** (edit) returns to the field with the text intact and cancels any speech this feature started.
4. **Onayla ve seslendir** speaks the sentence once. While it is preparing or speaking, the button is disabled, so a double click or repeated keyboard activation cannot queue a second speech. "Durdur" cancels.
5. After the speech ends, the user can confirm again to replay. Nothing repeats by itself.

Empty or whitespace-only text cannot be reviewed or spoken. Leaving the screen cancels the speech this feature started. Every control is a native button or form control, so it is keyboard operable and shows the focus outline. Focus moves to the review heading when reviewing and to the field when editing. Progress ("hazırlanıyor", "seslendiriliyor", "tamamlandı") is announced through a polite live region and errors through an alert. "Seslendiriliyor" is shown only after the browser reports that the speech actually started.

## 3. Speech mechanism

The browser's Web Speech API `speechSynthesis` is used through `SpeechSynthesisUtterance`. All browser calls live in [`frontend/src/speech/browserSpeech.js`](../../frontend/src/speech/browserSpeech.js). [`speechSession.js`](../../frontend/src/speech/speechSession.js) holds the confirm/cancel/de-duplication logic, and [`SpeakPanel.jsx`](../../frontend/src/SpeakPanel.jsx) is the UI. The UI talks to a small engine contract (`getAvailability`, `subscribe`, `speak`, `cancel`), which makes it possible to swap the engine later.

**Voice selection.** Voices come from `getVoices()`. The list may load late, so the code listens to `voiceschanged` and removes the listener on unmount. Only a voice whose language tag is Turkish (`tr`, `tr-TR`, …) **and** whose `localService` is `true` is eligible. It is assigned explicitly to `utterance.voice`. No voice name is hard-coded. A remote Turkish voice, or a voice for another language, is never used as a fallback.

**Not implemented.** Piper or any other engine is not implemented. A future engine choice needs a separate evaluation and is not decided here.

## 4. Text handling and privacy

The only operation on the sentence is removing leading and trailing whitespace before speaking. It is not translated, corrected, normalised or rewritten. The text lives only in React component state. It is not written to `localStorage`, a database, analytics or the console, and it is not sent to any server by this code. Note that a browser or operating system voice is outside this code; this prototype only accepts voices marked as on-device.

## 5. Unavailable voice and errors

| Situation | Behaviour |
| --- | --- |
| No local Turkish voice | Message: "Bu cihazda kullanılabilir yerel Türkçe ses bulunamadı." No speech starts and no other voice is used. The text is kept. |
| `speechSynthesis` unsupported | A Turkish message says the browser does not support speech. The text is kept. |
| Playback error | A Turkish message is shown, the text is kept and the controls stay usable for a retry. |
| The browser ends the speech early (`canceled` or `interrupted` event) | The speech is not recorded as completed and no error is shown. The screen returns to its ready state, the text is kept and the user can confirm again. Nothing restarts by itself. |
| Voice list empty when the screen loads | Treated as "not yet known". The check runs again at confirmation, so a late-loading list still works. |

## 6. Run the demo

Use Node.js 22.12 or newer. From the repository root:

```sh
cd frontend
npm ci
npm test
npm run build
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open <http://127.0.0.1:5173/iki-yonlu>. On Windows PowerShell with script execution disabled, use `npm.cmd`.

## 7. Automated results (mocked, not audio evidence)

`npm test` (Node's built-in test runner, no added dependency) runs 18 tests in [`speech.test.js`](../../frontend/src/speech/speech.test.js). They test the speech modules only, against a mocked `speechSynthesis` object; they do not render or run the React component. They cover: no speech when a session is created, empty and whitespace-only text, the confirmed text being passed on (trimmed only), repeated activation producing one speech, selection of only a local Turkish voice, the no-voice and unsupported cases, playback errors, user cancellation ignoring late events, `voiceschanged` listener cleanup, and the browser ending a speech early (`canceled` or `interrupted`) with the real engine and session together: the session becomes ready again, does not record the speech as completed, and a new explicit confirmation starts a new speech. They also check that an unknown error code falls back to the Turkish playback message (`messages.js`). All 18 passed on 9 December 2026. `npm run build` and `git diff --check` also passed.

The following UI behaviours are not covered by automated tests: typing and editing in the screen, keeping the entered text in the UI, the disabled "İncele" button, focus movement and the status messages. They were checked manually. A manual browser pass with an injected mock exercised the screen (typing stayed silent, the review showed the trimmed sentence, a double click produced one speech, "Düzenle" kept the text and moved focus to the field, and the no-voice case showed the Turkish message with the text preserved). A mock produces no sound, so none of this proves audible playback. The real listening checks are in section 8.

## 8. Real-device listening check

Manual verification reported by Yasmin Malgir. This is the implementer's own check, not the independent verification planned in SB-58.

| Field | Value |
| --- | --- |
| Tester | Yasmin Malgir |
| Test date | 9 December 2026 |
| Browser | Chrome 158.0.8127.108, 64-bit Stable |
| Operating system | Windows 11 Version 26H2, Build 26300.9974 |
| Device model | Not reported |
| Tested revision | Local, uncommitted SB-59 working tree on top of base commit `eca49fa095d8e19297b3f68985b4e962491cf3bf` (the application changes are not in that commit) |
| Demo address | `http://127.0.0.1:5173/iki-yonlu` (development server) |

**Turkish voice.** The browser's voice list, read from the demo tab in a screenshot, contained one eligible candidate (Turkish language tag, `localService: true`): `Microsoft Tolga - Turkish (Turkey)`, `tr-TR`, `localService: true`. This is the voice the selection rule computes. `utterance.voice` was not observed directly during speech, so the voice actually used is not confirmed beyond that. With a single candidate the rule has no alternative.

| # | Case | Expected | Observed (reported) |
| --- | --- | --- | --- |
| 1 | Type a sentence | No speech while typing | No speech started |
| 2 | Edit the sentence, review, confirm | The latest edited sentence is spoken | The edited sentence was read correctly |
| 3 | Empty and whitespace-only input | "İncele" stays disabled | "İncele" stayed disabled |
| 4 | Rapid double click on confirm | Spoken once | Read once |
| 5 | Press "Düzenle" while speaking, then review again and confirm explicitly | Speech stops, text kept; the explicit confirmation speaks again | Speech stopped, text kept. After reviewing again and confirming explicitly, the sentence was spoken (reported by Yasmin Malgir, 9 December 2026) |
| 6 | Return to the home screen while speaking | Speech stops | Speech stopped |
| 7 | Keyboard: Tab to the controls, Enter to confirm | Visible focus; speech starts | Visible focus; speech worked |
| 8 | Unavailable local Turkish voice, documented browser test setup (see below) | Turkish message, text kept, no speech | No speech started on confirmation. The message "Bu cihazda kullanılabilir yerel Türkçe ses bulunamadı. Yazdığınız metin korundu." appeared. The entered sentence was kept. After a page reload removed the temporary filter, the warning disappeared and the re-confirmed sentence was spoken |

**Case 8 test setup.** Documented browser test setup; manually verified by Yasmin Malgir on 9 December 2026. In the real Chrome demo tab, `getVoices()` was temporarily overridden to filter out the Turkish voices and a `voiceschanged` event was dispatched. The screen was reopened through in-app (SPA) links without reloading the page. Windows settings and application files were not changed, and a page reload removed the override. This is not a test on a device that physically lacks a Turkish voice, and it is not the independent SB-58 verification. A test on a device without an installed Turkish voice is an optional additional compatibility check; it has not been performed and is not a closing condition for SB-59. The independent verification is tracked separately in SB-58 and is not claimed here.

The mock-based results of section 7 are separate from this table and are not listening evidence. The result applies to this one browser, operating system and voice. It is not generalised to other browsers, phones or voices.

### Follow-up re-check after review (PR #63)

A reviewer asked for a short listening re-check tied to the committed code, and for one long sentence. The results below are a user report by Yasmin Malgir; they are recorded separately from the table above and are not the independent SB-58 verification.

| Field | Value |
| --- | --- |
| Code under test | HEAD `c0278cbe5373a66e74747f9e7c0ed64bfc7a090c` plus **uncommitted** changes (`SpeakPanel.jsx`, `speech/speech.test.js`, new `speech/messages.js`). The test was not run on a clean commit. |
| Tester | Yasmin Malgir (user report) |
| Test date | Not recorded for this re-check |
| Browser, operating system, voice | Not re-recorded for this re-check. The values in the table above are not assumed to apply. |

| # | Case | Reported result |
| --- | --- | --- |
| 1 | Typing, and pressing "İncele" | No speech. After explicit confirmation the text was spoken once. |
| 2 | A long Turkish paragraph, spoken after explicit confirmation | Spoken without cutting off up to the phrase "hastaneden ayrılacağım". The paragraph length was not recorded. |
| 3 | Press "Düzenle" during a replay | Speech stopped and the text was kept. Confirming again after "Düzenle" was not reported in this re-check. |

Chrome long-utterance cut-offs were not seen in this one run. This does not show behaviour for other lengths, browsers or voices. If a long text fails later, the problem will be recorded here first; no automatic splitting, timer or other engine is added in this issue.

## 9. Known limitations

- Voice availability depends on the device. Some browsers expose no local Turkish voice.
- The result of this prototype does not show that the sign-to-speech pipeline works.
- A small render test for the React panel could be considered later. It is not part of this issue.
- Piper is a possible future candidate only. It is not implemented here.

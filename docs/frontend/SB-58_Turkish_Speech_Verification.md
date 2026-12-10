# SB-58 — Independent Verification of the Turkish Speech Flow

- **Jira:** [SB-58](https://el-dili.atlassian.net/browse/SB-58)
- **Verifies:** [SB-59](https://el-dili.atlassian.net/browse/SB-59) — the typed, user-confirmed Turkish speech on `/iki-yonlu` ([implementation record](SB-59_Turkish_Speech_Prototype.md)). Implementer: Yasmin Malgir.
- **Verifier:** Barış Hansu, who did not write or review the SB-59 code.
- **Status:** Protocol run on 10 Dec 2026 on one device. V6 was partially verified and two observations remain open (section 6). Independent approval, applicable checks and merge are pending (AC-6). The verification evidence and limitations are recorded in [Confluence](https://el-dili.atlassian.net/wiki/spaces/SIGNBRIDGE/pages/43548673) and linked from [Jira](https://el-dili.atlassian.net/browse/SB-58?focusedCommentId=10139) (AC-7).

## 1. Scope and independence

The verification covers only what SB-59 claims: nothing is spoken before explicit confirmation, the edited sentence is the one spoken, and the unavailable-Turkish-voice case shows a Turkish message without starting any voice. It does not verify sign recognition, translation or other browsers than the one recorded in section 3.

The SB-59 record holds the implementer's own listening check (SB-59 section 8). The evidence below comes from a separate run on the commit recorded in section 3. The observed results are written next to the expected results. Audible playback was checked by listening where recorded in the table.

## 2. Setup

1. Clean checkout of the commit under test: `git switch --detach <commit>`; `git status` must show no local changes. Record the commit in section 3.
2. Create `frontend/.env.local` with a demo account as described in the [frontend README](../../frontend/README.md). The file is ignored by Git and its content is not recorded here.
3. Use Node.js 22.12 or newer, as specified in the [frontend README](../../frontend/README.md). From `frontend/`, run `npm ci`, then `npm test`, and start the app with `npm run dev -- --host 127.0.0.1 --port 5173 --strictPort`. Record any deviation from this setup in section 3.
4. Open `http://127.0.0.1:5173/`, sign in, choose the two-way mode and open `/iki-yonlu`.
5. In the browser developer console on that page, paste the observation probe below **before** the first case. It only records what the page asks the browser to speak (text, selected voice, events); it does not change behaviour. Reloading the page removes it, so paste it again after a reload.

```js
window.__tts = { calls: [] };
const originalSpeak = SpeechSynthesis.prototype.speak;
SpeechSynthesis.prototype.speak = function (utterance) {
  const entry = {
    text: utterance.text,
    voice: utterance.voice && utterance.voice.name,
    voiceLang: utterance.voice && utterance.voice.lang,
    localService: utterance.voice && utterance.voice.localService,
    events: [],
  };
  for (const type of ['start', 'end', 'error']) {
    utterance.addEventListener(type, (e) => entry.events.push(type + (e.error ? ':' + e.error : '')));
  }
  window.__tts.calls.push(entry);
  return originalSpeak.call(this, utterance);
};
// Read the record at any time with: JSON.stringify(window.__tts.calls, null, 1)
// Clear it between cases with:      window.__tts.calls.length = 0
```

Test sentences (they contain ç, ğ, ı, ö, ş and ü, so mispronounced letters are audible):

- **A:** `Yarın sabah doktora gideceğim.`
- **B:** `Çocuğum öksürüyor, şimdi hastaneye gitmem gerekiyor.`
- **Long:** a Turkish paragraph of about 40 words typed or pasted by the verifier.

## 3. Test record (AC-1)

| Field | Value |
| --- | --- |
| Verifier and date | Barış Hansu, 10 Dec 2026, about 23:00 to 23:45 local time. The browser steps were carried out by the AI assistant Claude in the verifier's own Chrome at his request. The verifier listened and gave every listening result (see section 7). |
| Commit tested (full SHA, fresh clone) | Branch `SB-58` at `02d51c96b3feb19c38535bcc71000595ed31fb3f`. This is `main` at `7b3dc7e38e614ad77934c12d15bd71db19eac8a7` plus this document only, so the application code is that of `main`. |
| Browser and version | Google Chrome 158 (taken from the user agent, `Chrome/158.0.0.0`) |
| Operating system and version | macOS 26.6.2 (25G83) |
| Device | MacBook Air 13-inch, Apple M4, 2025, 16 GB |
| Turkish voice used (`name`, `lang`, `localService` from the probe) | `Yelda`, `tr-TR`, `localService` true. It was the only Turkish voice among the 199 voices listed. |
| Output device | Built-in speakers of the MacBook Air |
| Node.js | v20.20.2. The frontend README asks for 22.12 or newer; `npm ci` and `npm run dev` ran with an engine warning. `npm test` was not run on this machine. |

Review check on 11 Dec 2026: all 18 speech unit tests passed with Node.js 24.14.0 via `npm test` on the review checkout (`87e7b28`, which has the same application code as `02d51c9`). The manual device results above are from the 10 Dec run.

## 4. Cases, expected and observed (AC-2, AC-3, AC-4)

V1–V5 and V7–V9 met the application checks listed below, with V9 confirmed on repeat. V6 was partially verified. Speech was heard stopping after both actions, but the full 10-second observation window after "Durdur" was not recorded and only one of four "Düzenle" attempts confirmed an audible stop. O-1 and O-2 remain open (section 6).

| # | Steps | Expected | Observed |
| --- | --- | --- | --- |
| V1 | Type sentence A slowly into "Türkçe cümle". Wait 5 s. Press "İncele". | Silence while typing and after "İncele". The review shows exactly sentence A. The probe has 0 calls. | Typed character by character and waited 5 s: the field held A, probe 0 calls, `speaking` false. After "İncele" the review showed exactly A, probe 0 calls. Silence was checked with the probe. The verifier was not asked to confirm silence by ear in this case. |
| V2 | In the review press "Düzenle". The field still holds A. Replace it with sentence B, with a space before and after. Press "İncele". | Still silent. The review shows B without the surrounding spaces. The probe has 0 calls. | "Düzenle" returned to the field, which held A. B was typed with two spaces before and after. After "İncele" the review text was exactly B without the spaces. Probe 0 calls. |
| V3 | Press "Onayla ve seslendir" (AC-2: listen). | Sentence B is heard once, fully, with a Turkish voice. Sentence A is never heard. The probe has exactly 1 call: text equals B, `localService` true, `voiceLang` Turkish, events `start` then `end`. | Probe: 1 call, text equal to B, voice `Yelda`, `tr-TR`, `localService` true, events `start`, `end`. The page showed "Seslendirme tamamlandı." Verifier (listening): heard B once and completely, the same words as on the screen. The probe holds no call with A. In later runs the verifier remarked that the voice seemed to struggle with the word "öksürüyor". This concerns voice quality, not the application. |
| V4 | Clear the field, then type only spaces. | "İncele" stays disabled and Enter in the field does nothing. Silence. | Field with 5 spaces: "İncele" disabled, the page showed "Boş metin seslendirilmez. Önce bir cümle yazın." Enter in the field did nothing (no review, probe unchanged). No speech. |
| V5 | Review sentence B again and double-click "Onayla ve seslendir" quickly. | Sentence B is heard once. The probe has 1 call. | One double-click on the button: probe 1 call, events `start`, `end`. Verifier: heard B once. He also reported an English-sounding voice at a time he could not place. The page made only that one call (observation O-2, section 6). |
| V6 | While B is spoken press "Durdur"; confirm again and press "Düzenle" while it is spoken. Wait 10 s each time. | Speech stops at once each time. The text is kept. Nothing restarts without a new confirmation. | **Durdur.** The first attempt does not count: "Durdur" was pressed after the speech had already ended (tool delay). Second attempt, "Durdur" 1.2 s after the start (script click): `speaking` true before, false 0.3 s after, events `start`, `error:interrupted`, 1 call, no restart in the 6 s observed (the protocol asks for 10 s). The verifier first described the whole sentence because he had mixed up two runs. After a repeat with "Durdur" at 1.0 s (same events) he reported that the speech was cut in the middle of the sentence. The sentence stayed in the review each time. **Düzenle.** Four attempts. (1) at 1 s: events `start`, `error:interrupted`, the verifier heard nothing. (2) at 2 s: only `end`, no `start`, `speaking` false at 2 s; listening result not asked. (3) at 2 s: only `end`, the verifier heard nothing. (4) at 2 s: events `start`, `error:interrupted`, `speaking` false 0.3 s later, no restart in 10 s, the sentence stayed in the field; the verifier heard up to "şimdi" and then it was cut. Attempts 1 to 3 are observation O-1 (section 6). |
| V7 | Confirm B and, while it is spoken, go to the home screen through the navigation. | Speech stops. Nothing is heard after leaving. | The "Başlangıç" link was clicked by script (client-side navigation to `/`). Attempt 1, 2 s after the start: events `start`, `error:interrupted`, `speaking` false 0.3 s later, no restart in 10 s; the verifier heard nothing. Attempt 2, 3 s after the start (page reloaded, field filled by script): same events; the verifier heard up to "gerek", then it was cut. Nothing was heard after leaving. |
| V8 | Confirm the long paragraph (listen to the end). | The whole paragraph is heard without being cut off. The probe has events `start` then `end` for it. | 40-word paragraph (below), set in the field by script. Probe: 1 call, text identical to the paragraph, events `start`, `end`, about 20 s. Verifier: heard the whole paragraph to the last word without a cut-off. |
| V9 | Unavailable local Turkish voice (AC-3), see section 5. Type sentence A, "İncele", "Onayla ve seslendir". | A Turkish message "Bu cihazda kullanılabilir yerel Türkçe ses bulunamadı." appears. Silence. The probe has 0 new calls. The text is kept and no other voice speaks. | Test setup of section 5 (0 Turkish voices visible, `voiceschanged` dispatched). A was set in the field by script, then "İncele" and "Onayla ve seslendir" were pressed. Result: the red message "Bu cihazda kullanılabilir yerel Türkçe ses bulunamadı. Yazdığınız metin korundu." appeared under the buttons, probe 0 calls, `speaking` false, A stayed in the review. First run: the verifier reported hearing a sound; the source was not identified (observation O-2). Repeat run with no chat message sent during the 12 s window: the verifier heard nothing. After a page reload the override was gone, `Yelda` was listed again and V3 repeated with sentence A: probe 1 call, `start`, `end`, and the verifier heard it. |

Long paragraph used in V8: "Merhaba, bugün hava çok güzel olduğu için öğleden sonra arkadaşlarımla birlikte sahilde yürüyüş yapmayı, ardından küçük bir kafede oturup çay içmeyi ve akşam yemeğinden önce evde kalan işleri sakin sakin bitirmeyi düşünüyorum, sizin de bugün için güzel planlarınız olduğunu umuyorum."

Three further uninterrupted runs of B were done after V6 to check the engine: the probe showed `start`, `end` each time and the verifier heard all three.

## 5. Unavailable-voice setup (V9)

A device that really has no Turkish voice is used if one is available to the verifier; its operating system, browser and voice list are then recorded in section 3. Otherwise this documented setup is used, and the record must say that it is a test setup and not a device without a Turkish voice:

```js
const realGetVoices = speechSynthesis.getVoices.bind(speechSynthesis);
speechSynthesis.getVoices = () => realGetVoices().filter((v) => !/^tr([-_]|$)/i.test(v.lang));
speechSynthesis.dispatchEvent(new Event('voiceschanged'));
```

Stay on `/iki-yonlu` (the page listens for `voiceschanged`) or leave through the navigation and come back without reloading. A page reload removes the override. Run V9, then reload and repeat V3 once to show that speech works again.

## 6. Defects and retest (AC-4)

| Defect | Case | Linked issue | Retest result |
| --- | --- | --- | --- |
| _none confirmed_ | V1 to V9 | | |

Observations that are not confirmed defects and are still open:

| # | Observation | What is known | Next step |
| --- | --- | --- | --- |
| O-1 | In V6, the verifier heard nothing in "Düzenle" attempts 1 and 3. Attempt 2 had no listening result. Attempts 2 and 3 logged `end` without `start`. | The probe logged the expected text and voice. The page status was not recorded for these attempts. An `end` event without `start` can put an active request in the completed state, so the page may have shown "Seslendirme tamamlandı." The cause and the actual page status remain unknown. | Repeat V6 with the full 10-second observation window after each action. For each attempt, record whether speech was heard before the action, the event order, the visible page status and any restart. Record silent confirmations separately from attempts that verified a stop. If reproduced, file a defect linked to SB-59 and record the retest after a fix. |
| O-2 | The verifier heard an English-sounding voice during V5 and a sound during the first V9 run. | The page made no speech call that matches: 1 call in V5, 0 calls and `speaking` false in V9. A repeat of V9 with no chat message sent during the window was silent. The source was not identified. | Repeat V9 once more and note any sound with its time. |

## 7. Limits of this verification

The result applies to one device: MacBook Air (M4), macOS 26.6.2, Chrome 158, voice `Yelda`. A single listening pass cannot show that no long-text cut-off ever happens; the 40-word paragraph was heard once.

The listening results are the verifier's. The assistant performed the browser steps and read the probe. The recorded scripted steps include setting field values in V8 and V9, clicking "Durdur" and "Düzenle" in V6, clicking the navigation link in V7 and overriding the voice list in V9.

V9 used the test setup in section 5. The recorded restart observation lasted 6 s after "Durdur" and 10 s after the audible "Düzenle" stop. The manual run used Node.js 20.20.2 and skipped `npm test`. Observations O-1 and O-2 remain open.

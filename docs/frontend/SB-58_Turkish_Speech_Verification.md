# SB-58 — Independent Verification of the Turkish Speech Flow

- **Jira:** [SB-58](https://el-dili.atlassian.net/browse/SB-58)
- **Verifies:** [SB-59](https://el-dili.atlassian.net/browse/SB-59) — the typed, user-confirmed Turkish speech on `/iki-yonlu` ([implementation record](SB-59_Turkish_Speech_Prototype.md)). Implementer: Yasmin Malgir.
- **Verifier:** Barış Hansu, who did not write or review the SB-59 code.
- **Status:** Test protocol written. **No result is recorded yet** (sections 3 and 4). Nothing below is a claim that the cases passed.

## 1. Scope and independence

The verification covers only what SB-59 claims: nothing is spoken before explicit confirmation, the edited sentence is the one spoken, and the unavailable-Turkish-voice case shows a Turkish message without starting any voice. It does not verify sign recognition, translation or other browsers than the one recorded in section 3.

The SB-59 record already holds the implementer's own listening check (SB-59 section 8). That check is not reused as evidence here. Every case below is performed again by the verifier on a clean checkout of `main`, and the observed result is written next to the expected result. An automated mock test cannot show audible speech, so the "spoken" cases are checked by listening.

## 2. Setup

1. Clean checkout of the commit under test: `git switch --detach <commit>`; `git status` must show no local changes. Record the commit in section 3.
2. Create `frontend/.env.local` with a demo account as described in the [frontend README](../../frontend/README.md). The file is ignored by Git and its content is not recorded here.
3. From `frontend/`: `npm ci`, `npm test` (the 18 SB-59 speech tests must pass), then `npm run dev -- --host 127.0.0.1 --port 5173 --strictPort`.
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
| Verifier and date | _pending_ |
| Commit tested (full SHA, clean checkout) | _pending_ |
| Browser and version | _pending_ |
| Operating system and version | _pending_ |
| Device | _pending_ |
| Turkish voice used (`name`, `lang`, `localService` from the probe) | _pending_ |
| Output device (speakers or headphones) | _pending_ |

## 4. Cases, expected and observed (AC-2, AC-3, AC-4)

| # | Steps | Expected | Observed |
| --- | --- | --- | --- |
| V1 | Type sentence A slowly into "Türkçe cümle". Wait 5 s. Press "İncele". | Silence while typing and after "İncele". The review shows exactly sentence A. The probe has 0 calls. | _pending_ |
| V2 | In the review press "Düzenle". The field still holds A. Replace it with sentence B, with a space before and after. Press "İncele". | Still silent. The review shows B without the surrounding spaces. The probe has 0 calls. | _pending_ |
| V3 | Press "Onayla ve seslendir" (AC-2: listen). | Sentence B is heard once, fully, with a Turkish voice. Sentence A is never heard. The probe has exactly 1 call: text equals B, `localService` true, `voiceLang` Turkish, events `start` then `end`. | _pending_ |
| V4 | Clear the field, then type only spaces. | "İncele" stays disabled and Enter in the field does nothing. Silence. | _pending_ |
| V5 | Review sentence B again and double-click "Onayla ve seslendir" quickly. | Sentence B is heard once. The probe has 1 call. | _pending_ |
| V6 | While B is spoken press "Durdur"; confirm again and press "Düzenle" while it is spoken. Wait 10 s each time. | Speech stops at once each time. The text is kept. Nothing restarts without a new confirmation. | _pending_ |
| V7 | Confirm B and, while it is spoken, go to the home screen through the navigation. | Speech stops. Nothing is heard after leaving. | _pending_ |
| V8 | Confirm the long paragraph (listen to the end). | The whole paragraph is heard without being cut off. The probe has events `start` then `end` for it. | _pending_ |
| V9 | Unavailable local Turkish voice (AC-3), see section 5. Type sentence A, "İncele", "Onayla ve seslendir". | A Turkish message "Bu cihazda kullanılabilir yerel Türkçe ses bulunamadı." appears. Silence. The probe has 0 new calls. The text is kept and no other voice speaks. | _pending_ |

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
| _none recorded yet_ | | | |

A defect found here is linked to SB-59 (or a new issue) and its retest result is added to this table when a fix is available.

## 7. Limits of this verification

The result applies to one browser, operating system and voice. A single listening pass cannot show that no long-text cut-off ever happens. A device that physically lacks a Turkish voice is covered only if section 5 says so.

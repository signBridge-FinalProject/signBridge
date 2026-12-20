# SB-87 — Screen-capture backup of the full flow

- **Jira:** [SB-87](https://el-dili.atlassian.net/browse/SB-87)
- **Owner:** Barış. **Planned reviewer:** Yasmin.
- **Depends on:** [SB-77](SB-77_Sign_to_Speech.md) (end-to-end flow, merged `6999535`)
- **Status:** Two re-cut, fully labeled backup recordings attached to this PR's description, addressing Emir's review of the first version.

## 1. What this is for

If the live demo on 25 December fails for any reason (camera, Piper, or network), the team has a prerecorded fallback that still shows the real end-to-end flow with real output, clearly marked as a recording for its entire length, never presented as live.

## 2. Recordings (AC-1)

Both clips are screen recordings that show the participant's own camera feed and the application UI together in the same frame (SignBridge renders the live camera preview inside the page itself), so a single capture already satisfies "camera + app screen, side by side."

Both are re-cut from the raw footage already reviewed as live-camera evidence on [PR #82](https://github.com/signBridge-FinalProject/signBridge/pull/82):

- **Backup 1 — HASTANE, full flow (~18s).** Source: Ceren's screen recordings `Ekran_Kaydı_2026-12-19_233927.mp4` (the full HASTANE capture, starting at its own "Başla") concatenated with the first 8.5s of `...234020.mp4` (confirm and audible playback). The flow shown is: **Başla** → sign → **Bitti** (recognized sign and FPS reading shown) → **Metne aktar** → **Metni kontrol edin** → **İncele** → **Onayla ve seslendir** → the status line shows **"Seslendirme tamamlandı…"**.
  - The earlier version of this clip also prepended `...233800.mp4`, which turned out to be the tail end of an unrelated, already-finished **Yardım** take from the same session (not a HASTANE attempt) — a leftover "Yardım" review/playback with its own recognition never shown. That segment has been dropped; this clip now starts cleanly at the HASTANE capture's own "Başla".
- **Backup 2 — DOKTOR, full flow (~19s).** Source: a trimmed segment of `Ekran_Kaydı_2026-12-19_235334.mp4` (41–60s into that file), covering **Başla** → sign → **Bitti** → **Metne aktar** → **İncele** → **Onayla ve seslendir** → **"Seslendirme tamamlandı…"**.
  - DOKTOR was worth having as a second backup because it was the one sign that earlier local-video testing (pre-SB-77 live-camera evidence) never classified correctly — this clip shows it recognized correctly live.
  - **Selection disclosed:** in the full ~62s source file, Ceren made 4 live DOKTOR attempts in total in this session, and this clip is attempt 4: attempt 1 was rejected for capture quality ("Tekrar dene"), attempt 2 was captured but recognized as **Yardım** (discarded via "Yeni yakalama"), attempt 3 was again rejected for capture quality, and attempt 4 — the one in this clip — was recognized correctly as **Doktor**. This clip is that selected successful take, not a typical-case sample; it should not be read as evidence of DOKTOR's general recognition accuracy.

Both were tested at SB-77's merged revision (`74f4050`, squash-merged into `main` as `6999535`), on Ceren's own laptop (not the presentation computer — see [SB-86 in Jira](https://el-dili.atlassian.net/browse/SB-86) for that open item).

**Completion environment:** OS is Windows (the standard browser window chrome is visible throughout both recordings). The Piper voice is fixed at `tr_TR-dfki-medium`, checked by SHA-256 at every Piper start (see SB-70), so that is confirmed regardless of which machine ran it. Two details are still not available: the exact Chrome version (never shown on screen — the browser UI doesn't display it anywhere visible in these recordings) and the laptop's exact model/CPU class, plus whether audio was captured from system output or a microphone. These three remain an open item (see Section 6) until Ceren confirms them directly; they are not visible in the footage itself.

**On audio:** rather than relying only on the output-track level, the spoken audio in both clips was listened to directly and matches the confirmed on-screen text ("Hastane" and "Doktor" respectively) at the moment the status line shows "Seslendirme tamamlandı…". The output track is also non-silent (around -13 dB peak) during that segment, consistent with real Piper playback rather than a silent UI state, but the primary check is the listened match, not the dB reading alone.

**FPS observed in these clips:** readings fluctuate through each capture and are not uniformly above the 15 FPS target. Backup 1 (HASTANE) shows roughly 9.6–17.3 FPS during capture, dropping to about 9.6–9.8 FPS right around the recognition moment. Backup 2 (DOKTOR) shows roughly 9.1–19.2 FPS, with about 9.8 FPS at the moment of recognition. Both captures were below the 15 FPS target at the instant of recognition, even though they still recognized correctly.

## 3. Labeling (AC-3)

Both clips now carry:

- A full-width caption for the first 4 seconds: **"ÖNCEDEN KAYDEDİLMİŞ YEDEK GÖSTERİM — CANLI DEĞİLDİR / PRERECORDED BACKUP DEMO — NOT LIVE"**.
- A persistent corner watermark for the **entire duration** of the clip: **"ÖNCEDEN KAYDEDİLMİŞ / PRERECORDED"**, so a viewer who joins mid-playback, or who starts the clip partway through, still sees it is a recording.

If either clip is shown on 25 December, it must only be shown as this labeled backup, announced as a recording, never passed off as a live attempt.

## 4. Consent and content (AC-2)

The participant in both clips is Ceren Bilgenoğlu, a team member, recording her own team-project test session on her own device. Ceren has reviewed and approved the use of this footage as the official SB-87 backup. No AUTSL imagery or other restricted/licensed material appears in either clip — only the application UI and the participant signing to her own camera.

## 5. Backup availability

For the backup to be useful when the network or GitHub is unreachable, it must not depend on either. **Open item:** both files still need to be copied onto the presentation computer itself and onto a USB stick (with their file names and where they're kept noted here), and test-played offline on that computer. That hasn't happened yet — see Section 6.

## 6. Open items

- Confirm with Ceren and record: the exact Chrome version at recording time (or note "current version, may differ slightly from the recording" if asking her isn't practical), the laptop model/CPU class, and whether audio was captured from system output or a microphone. OS (Windows) and the Piper voice (`tr_TR-dfki-medium`) are already confirmed above.
- Copy both backup files onto the presentation computer and a USB stick, record their file names/location here, and confirm they play back with networking disabled.
- Not yet tried on the actual presentation computer (same open point as [SB-86 in Jira](https://el-dili.atlassian.net/browse/SB-86)) — these are backups for the live demo, not a replacement for it, so that gap doesn't block this ticket but is worth keeping in mind together with SB-86.
- Only Ceren appears in these two clips. If a shot of Yasmin's run is wanted as a third backup later, her WhatsApp-forwarded clips are lower frame rate (5.9–14.3 FPS vs. 9.1–19.2 FPS here) and were not re-encoded for this PR.

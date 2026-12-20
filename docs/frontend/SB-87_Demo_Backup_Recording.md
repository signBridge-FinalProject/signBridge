# SB-87 — Screen-capture backup of the full flow

- **Jira:** [SB-87](https://el-dili.atlassian.net/browse/SB-87)
- **Owner:** Barış. **Planned reviewer:** Yasmin.
- **Depends on:** [SB-77](SB-77_Sign_to_Speech.md) (end-to-end flow, merged `#82`)
- **Status:** Two labeled backup recordings attached to this PR's description, ready for review.

## 1. What this is for

If the live demo on 25 December fails for any reason (camera, Piper, network,
or just nerves), the team has a prerecorded fallback that still shows the
real end-to-end flow with real output, clearly marked as a recording, never
presented as live.

## 2. Recordings (AC-1)

Both clips are screen recordings that show the participant's own camera feed
and the application UI together in the same frame (SignBridge renders the
live camera preview inside the page itself), so a single capture already
satisfies "camera + app screen, side by side."

Both are built from the raw footage already reviewed as live-camera evidence
on [PR #82](https://github.com/signBridge-FinalProject/signBridge/pull/82),
re-encoded to a consistent resolution/frame rate and trimmed to one clean
take each:

- **Backup 1 — HASTANE, full flow (~31s).** Sign recognized → "Metne aktar"
  → "Metni kontrol edin" → "Onayla ve seslendir" → audible "Seslendirme
  tamamlandı". Source: Ceren's screen recording
  `Ekran_Kaydı_2026-12-19_233800/233927/234020.mp4` (three segments of one
  continuous session, concatenated).
- **Backup 2 — DOKTOR, full flow (~22s).** Same flow for the DOKTOR sign,
  from a different take in `Ekran_Kaydı_2026-12-19_235334.mp4`. Worth having
  as a second backup because DOKTOR was the one sign that local-video testing
  (pre-SB-77 live-camera evidence) never classified correctly — this clip
  shows it recognized correctly live.

Both were tested against SB-77's merged revision (`74f4050`, now on `main`),
on Ceren's own laptop (not the presentation computer — see
[SB-86](SB-86_Demo_Run_Guide.md) for that open item). Audio was confirmed
objectively (not just visually) by measuring the output track: both clips
have non-silent audio (around -13 dB peak) exactly during the "Seslendirme
tamamlandı" segment, consistent with real Piper playback rather than a
silent UI state.

## 3. Labeling (AC-3)

Both clips carry a burned-in caption for their first 4 seconds:
**"ÖNCEDEN KAYDEDİLMİŞ YEDEK GÖSTERİM — CANLI DEĞİLDİR / PRERECORDED BACKUP
DEMO — NOT LIVE"**. If either clip is shown on 25 December, it must only be
shown as this labeled backup, announced as a recording, never passed off as
a live attempt.

## 4. Consent and content (AC-2)

The participant in both clips is Ceren Bilgenoğlu, a team member, recording
her own team-project test session on her own device. Ceren has reviewed and
approved the use of this footage as the official SB-87 backup. No AUTSL
imagery or other restricted/licensed material appears in either clip — only
the application UI and the participant signing to her own camera.

## 5. Open items

- Not yet tried on the actual presentation computer (same open point as
  [SB-86](SB-86_Demo_Run_Guide.md#6-open-items-before-25-december)) — these
  are backups for the live demo, not a replacement for it, so that gap
  doesn't block this ticket but is worth keeping in mind together with SB-86.
- Only Ceren appears in these two clips. If a shot of Yasmin's run is wanted
  as a third backup later, her WhatsApp-forwarded clips are lower frame rate
  (5.9-14.3 FPS vs. 11.1-19.7 FPS here) and were not re-encoded for this PR.

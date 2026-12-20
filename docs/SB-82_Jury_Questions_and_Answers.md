# SB-82 — Jury questions and feedback record

[SB-82](https://el-dili.atlassian.net/browse/SB-82) · Owner Ceren · Planned reviewer Yasmin · Target 20 December 2026

## Readiness

This is a preparation brief for the 25 December presentation. [SB-77](https://el-dili.atlassian.net/browse/SB-77) integrated the sign-to-text-to-Piper flow, and [SB-81](https://el-dili.atlassian.net/browse/SB-81) recorded an independent live test. The designated demo-computer listening and timing check remains pending under SB-81 AC-3. Slide alignment under SB-79 is pending. Present measured results with their limitations.

## Opening answer

SignBridge-TR explores accessible communication from isolated Turkish Sign Language signs to editable Turkish text and, after explicit confirmation, local speech. The pilot is limited to HASTANE, DOKTOR and YARDIM. We will show the verified flow and explain its limitations. The broader two-way proposal remains outside this demo's scope.

## Likely questions and short answers

1. **What problem are you solving?**  
   The project explores a way to make short exchanges easier when a signer and a Turkish speaker do not share a language. A person can review the recognised text before it is spoken. The pilot demonstrates a constrained interaction, not a validated clinical tool.  
   Evidence · [SB-77](https://el-dili.atlassian.net/browse/SB-77), [project overview](../README.md).

2. **Which direction works in this demo?**  
    The integrated pilot on main (SB-77, PR #82) takes isolated signs to editable Turkish text and local Piper speech only after confirmation. It covers HASTANE, DOKTOR and YARDIM. Continuous translation, speech-to-sign and avatars are outside this demo. The SB-81 live test found 3/9 correct, 2 wrong and 4 rejected captures.  
    Evidence · [SB-77](https://el-dili.atlassian.net/browse/SB-77), [SB-81](https://el-dili.atlassian.net/browse/SB-81).

3. **Why only three signs?**  
   A small vocabulary makes it possible to inspect the complete path and measure errors within the available time. The baseline chooses one of the three classes, so an unsupported sign can be misclassified. We have not established open-vocabulary recognition.  
   Evidence · [SB-64](https://el-dili.atlassian.net/browse/SB-64).

4. **How does the recogniser represent a sign?**  
    The SB-72 contract uses selected pose and hand coordinates with presence flags, resampled to 16 steps of 98 features (1,568 values). SB-84 checks numeric parity on identical inputs. This does not establish that different landmark extractors are equivalent.  
    Evidence · [SB-72](https://el-dili.atlassian.net/browse/SB-72), [SB-84](https://el-dili.atlassian.net/browse/SB-84).

5. **Why logistic regression?**  
   It provides a compact baseline whose scores can be inspected and whose feature processing can be compared between Python and the browser. It only covers the three pilot classes. We have not established that it is the best model for general TİD.  
   Evidence · [SB-64](https://el-dili.atlassian.net/browse/SB-64), [SB-74](https://el-dili.atlassian.net/browse/SB-74).

6. **What accuracy did you measure?**  
    SB-64 scored 58/58 on its three-class validation set with 365 training clips and 57/58 with the 120-clip subset. Those are validation results, not live accuracy. In SB-81, the independent live session had DOKTOR 1/6, HASTANE 1/1 and YARDIM 1/2 correct, including rejected captures in the denominator. Total 3/9 correct, 2 wrong (DOKTOR predicted as HASTANE), 4 rejected. The small repeated sample does not establish general accuracy. AC-3 on the selected demo computer remains pending.  
    Evidence · [SB-64](https://el-dili.atlassian.net/browse/SB-64), [SB-81](https://el-dili.atlassian.net/browse/SB-81).

7. **How did you reduce data leakage?**  
   The baseline used the original signer-separated split and fitted scaling on training data only. The 58 validation clips came from six validation signers. We excluded the test split from that experiment. New-person transfer requires separate live measurement.  
   Evidence · [SB-64](https://el-dili.atlassian.net/browse/SB-64).

8. **What happens if hands are missing?**  
   Presence masks let the pipeline distinguish missing detections. The playback check suppressed each missing hand independently and restored the overlay on detection recovery. The synthetic fixture passed 40/40 checks with zero stale pixels and 8/8 resumes. Live detector misses can still affect recognition.  
   Evidence · [SB-66](https://el-dili.atlassian.net/browse/SB-66), [SB-72](https://el-dili.atlassian.net/browse/SB-72).

9. **How do you know the browser matches training?**  
    SB-84 compared Python and JavaScript on identical numeric inputs. With the handover model, vectors and private validation clips, its two NumPy environments each passed 851/851 required checks, plus two informational cases. SB-77 separately reran 793/793 required checks plus two informational cases with the verified handover model and without the private landmark directory. Python can reject invalid stored values behind a missing-group mask that the browser cannot inspect. SB-76 separately measured 5/6 extractor prediction agreement, including 3/3 native 1280×720 clips. Agreement is not accuracy or proof of extractor equivalence. The demo retained on-device Tasks with revalidation planned.  
    Evidence · [SB-76](https://el-dili.atlassian.net/browse/SB-76), [SB-84](https://el-dili.atlassian.net/browse/SB-84), [SB-77](https://el-dili.atlassian.net/browse/SB-77).

10. **What happens if recognition is wrong?**  
    SB-77 preserves the original prediction while allowing the text to be edited and explicitly confirmed before speech. Invalid captures can be retried. SB-81 observed two DOKTOR → HASTANE misclassifications and four rejected captures overall. The user should check the text; no open-vocabulary or clinical reliability claim is made.  
    Evidence · [SB-77](https://el-dili.atlassian.net/browse/SB-77), [SB-81](https://el-dili.atlassian.net/browse/SB-81).

11. **Why Piper and how fast is it?**  
    Piper runs locally after confirmation. SB-69 measured one synthesis run: the first WAV generation took 2.395273 s and subsequent samples 0.026193–0.047799 s including writing. SB-81 recorded click-to-playing values of 474.4, 812.3 and 732.4 ms; screen-recording onset estimates ranged from about 630 to 1,080 ms. HASTANE attempt 1 measured only play() to playing (306.6 ms). Playback events do not independently prove audible onset. The designated demo-computer check remains pending.  
    Evidence · [SB-69](https://el-dili.atlassian.net/browse/SB-69), [SB-81](https://el-dili.atlassian.net/browse/SB-81).

12. **Was the Turkish speech understandable?**  
    Two independent listeners found all six samples intelligible (6/6 each). Slight clipping was reported at the end of the first three words. The final three sentences had no reported clipping. One listener noted a synthetic voice quality.  
    Evidence · [SB-69](https://el-dili.atlassian.net/browse/SB-69).

13. **Does the system send private data outside the device?**  
    The app uses local browser recognition and loopback Piper with no text or audio persistence by default (SB-70/SB-77). Do not claim fully offline operation without a network-disabled run on the selected demo computer. SB-86 tracks setup verification. Keep private assets and recordings outside public records.  
    Evidence · [SB-70](https://el-dili.atlassian.net/browse/SB-70), [SB-77](https://el-dili.atlassian.net/browse/SB-77), [SB-86](https://el-dili.atlassian.net/browse/SB-86).

14. **Can you show or redistribute AUTSL material?**  
    SB-78 confirms academic access and records internal noncommercial experiments. Jury display of AUTSL video, frames or landmarks and deployment of the trained model in the demo remain unclear; public redistribution is outside the established scope. Seek the team/advisor's decision on these specific uses. Use permitted team footage and aggregate evidence while unresolved.  
    Evidence · [SB-78](https://el-dili.atlassian.net/browse/SB-78).

15. **What are the Piper licensing conditions?**  
    The engine package is GPL-3.0-or-later. The selected voice card identifies CC BY-NC-SA 4.0 for the DFKI dataset and CC0 for its rdh base. Keep attribution and review the intended model use and redistribution separately. Engine licensing does not grant rights to the weights.  
    Evidence · [SB-69](https://el-dili.atlassian.net/browse/SB-69), [Piper licensing guide](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md), [voice card](https://huggingface.co/rhasspy/piper-voices/blob/58a8b9408e89ae616f72cdef2df05ebce43aa58d/tr/tr_TR/dfki/medium/MODEL_CARD).

16. **How will you demonstrate accessibility?**  
    SB-81 verified basic Tab, Shift+Tab and Enter navigation on the tested home/mode links and confirmation button. No media/speech events occurred before confirmation in the instrumented trials. Text-edit navigation and Stop were not tested. The selected demo-computer run remains pending. A full accessibility conformance assessment has not been established.  
    Evidence · [SB-81](https://el-dili.atlassian.net/browse/SB-81), [SB-77](https://el-dili.atlassian.net/browse/SB-77).

17. **What if the camera or service fails during the presentation?**  
    SB-77 supports retry after invalid capture. SB-81 recorded one additional confirmation with no audible output and a return to the enabled button. Its cause and reproducibility are unknown; it was excluded from latency trials. Check the confirmed text and audio output, retry if appropriate, and verify the full listening flow on the selected demo computer. SB-80 labels recorded input through the real pipeline; SB-87 tracks a separately labelled screen-recorded backup. Verify backup playback before presentation and disclose failed live attempts.  
    Evidence · [SB-77](https://el-dili.atlassian.net/browse/SB-77), [SB-80](https://el-dili.atlassian.net/browse/SB-80), [SB-87](https://el-dili.atlassian.net/browse/SB-87), [SB-81](https://el-dili.atlassian.net/browse/SB-81).

18. **What would you improve next?**  
    Prioritise the observed DOKTOR/HASTANE confusion, rejected captures, demo-computer verification and unresolved permission decisions. Evaluate additional classes and unsupported-sign handling with appropriate data and independent testing. Continuous signing and avatars need separate validation.  
    Evidence · [SB-75](https://el-dili.atlassian.net/browse/SB-75), [SB-78](https://el-dili.atlassian.net/browse/SB-78), [SB-81](https://el-dili.atlassian.net/browse/SB-81).

## Update before rehearsal

- SB-77 integrated the sign-to-text-to-Piper flow; the tested SB-81 revision was `699953527103f736083b48db4509bbcb7de1c117`. See [SB-77](https://el-dili.atlassian.net/browse/SB-77) and [SB-81](https://el-dili.atlassian.net/browse/SB-81) for the observed results and limitations.
- Ceren records the SB-81 live results, timing methods and defects above. AC-3 remains pending until the selected presentation computer is tested. Confirm which guide the independent participant followed.
- SB-76 reports 5/6 extractor prediction agreement, including 3/3 native 1280×720 clips. SB-84 covers numeric parity on identical inputs, with the missing-group validation limitation. Do not conflate either with live accuracy.
- SB-78 leaves jury display and model deployment permissions unclear; the team/advisor must decide the specific uses. Public redistribution is outside the established scope.
- Yasmin reviews this brief and checks slide alignment under SB-79. Record review and unresolved questions before rehearsal.

## Jury feedback process

Ceren records each jury question, reviewer name where appropriate, answer given, follow-up and owner. Ask for clarification if a question is ambiguous. Mark unanswered questions for follow-up instead of guessing. Keep named notes in the team's access-controlled project storage. Share only a redacted summary in Jira or the repository. Do not include restricted videos, landmarks, credentials or private correspondence.

| Time / topic | Reviewer name (private record only) | Question | Answer given | Follow-up / owner | Status |
|---|---|---|---|---|---|
| | | | | | |

After the presentation, Ceren consolidates the notes, links follow-up issues where needed and records the redacted summary on SB-82. Retention and access follow the team's agreed project storage rules.

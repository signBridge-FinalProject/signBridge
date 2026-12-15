# SB-82 — Jury questions and feedback record

[SB-82](https://el-dili.atlassian.net/browse/SB-82) · Owner Ceren · Planned reviewer Yasmin · Target 20 December 2026

## Readiness

This is a preparation brief for the 25 December presentation. The integrated flow is tracked in [SB-77](https://el-dili.atlassian.net/browse/SB-77), and independent live verification in [SB-81](https://el-dili.atlassian.net/browse/SB-81). Both are pending at preparation time. Update answers with their actual results before rehearsal. Do not present planned behavior as a completed demonstration.

## Opening answer

SignBridge-TR explores accessible communication from isolated Turkish Sign Language signs to editable Turkish text and, after explicit confirmation, local speech. The pilot is limited to HASTANE, DOKTOR and YARDIM. We will show the verified flow and explain its limitations. The broader two-way proposal remains outside this demo's scope.

## Likely questions and short answers

1. **What problem are you solving?**  
   The project explores a way to make short exchanges easier when a signer and a Turkish speaker do not share a language. A person can review the recognised text before it is spoken. The pilot demonstrates a constrained interaction, not a validated clinical tool.  
   Evidence · [SB-77](https://el-dili.atlassian.net/browse/SB-77), [project overview](../README.md).

2. **Which direction works in this demo?**  
   The intended flow is sign to Turkish text to speech. The three isolated signs are HASTANE, DOKTOR and YARDIM. Continuous translation, speech-to-sign and an avatar are outside the pilot. Integrated behavior awaits SB-77 verification.  
   Evidence · [SB-77](https://el-dili.atlassian.net/browse/SB-77).

3. **Why only three signs?**  
   A small vocabulary makes it possible to inspect the complete path and measure errors within the available time. The baseline chooses one of the three classes, so an unsupported sign can be misclassified. We have not established open-vocabulary recognition.  
   Evidence · [SB-64](https://el-dili.atlassian.net/browse/SB-64).

4. **How does the recogniser represent a sign?**  
   The shared feature contract uses selected pose and both hand coordinates with presence flags. It specifies 98 features per step, resampled to 16 steps, giving 1,568 values. Python/browser parity is being checked separately.  
   Evidence · [SB-72](https://el-dili.atlassian.net/browse/SB-72), [SB-84](https://el-dili.atlassian.net/browse/SB-84).

5. **Why logistic regression?**  
   It provides a compact baseline whose scores can be inspected and whose feature processing can be compared between Python and the browser. It only covers the three pilot classes. We have not established that it is the best model for general TİD.  
   Evidence · [SB-64](https://el-dili.atlassian.net/browse/SB-64), [SB-74](https://el-dili.atlassian.net/browse/SB-74).

6. **What accuracy did you measure?**  
   In SB-64, the 365-clip training run scored 58/58 on the same three-class validation set, and the 120-clip subset run scored 57/58. The test split was excluded. These figures are validation results for that baseline. Live accuracy on a new person remains subject to SB-75 and SB-81.  
   Evidence · [SB-64](https://el-dili.atlassian.net/browse/SB-64), [SB-75](https://el-dili.atlassian.net/browse/SB-75), [SB-81](https://el-dili.atlassian.net/browse/SB-81).

7. **How did you reduce data leakage?**  
   The baseline used the original signer-separated split and fitted scaling on training data only. The 58 validation clips came from six validation signers. We excluded the test split from that experiment. New-person transfer requires separate live measurement.  
   Evidence · [SB-64](https://el-dili.atlassian.net/browse/SB-64).

8. **What happens if hands are missing?**  
   Presence masks let the pipeline distinguish missing detections. The playback check suppressed each missing hand independently and restored the overlay on detection recovery. The synthetic fixture passed 40/40 checks with zero stale pixels and 8/8 resumes. Live detector misses can still affect recognition.  
   Evidence · [SB-66](https://el-dili.atlassian.net/browse/SB-66), [SB-72](https://el-dili.atlassian.net/browse/SB-72).

9. **How do you know the browser matches training?**  
   SB-84 checks identical numeric inputs through Python and JavaScript, including masks, interpolation, resampling and model scores. SB-76 separately compares extractors on the same video. Until results are recorded, full browser parity remains unverified.  
   Evidence · [SB-84](https://el-dili.atlassian.net/browse/SB-84), [SB-76](https://el-dili.atlassian.net/browse/SB-76).

10. **What happens if recognition is wrong?**  
    The planned interface shows the model's original output and lets the user edit it before confirming speech. The original prediction must come from the model. SB-77 checks cancellation and stale results. We will report the observed behavior after integration.  
    Evidence · [SB-77](https://el-dili.atlassian.net/browse/SB-77), [SB-71](https://el-dili.atlassian.net/browse/SB-71).

11. **Why Piper and how fast is it?**  
    We evaluated local Turkish synthesis with piper-tts 1.9.1 and ONNX Runtime 1.32.0 on Windows CPU. Model load took 0.530194 s. The first synthesis took 2.395273 s and the next five took 0.026193–0.047799 s including WAV writing. This was one run, and end-to-end latency is still pending.  
    Evidence · [SB-69](https://el-dili.atlassian.net/browse/SB-69), [PR #68](https://github.com/signBridge-FinalProject/signBridge/pull/68).

12. **Was the Turkish speech understandable?**  
    One listener heard all six generated samples and confirmed correct, intelligible pronunciation for the final sentence. Per-sample notes for the other five and a second independent listener assessment remain pending. We will record any pronunciation issues before reporting a completed review.  
    Evidence · [SB-69](https://el-dili.atlassian.net/browse/SB-69).

13. **Does the system send private data outside the device?**  
    The demo design calls for local recognition and local speech after confirmation. The service work specifies loopback binding and no text or audio persistence by default. Verify the deployed configuration and network behavior in SB-70 and SB-86 before claiming fully offline operation.  
    Evidence · [SB-70](https://el-dili.atlassian.net/browse/SB-70), [SB-86](https://el-dili.atlassian.net/browse/SB-86).

14. **Can you show or redistribute AUTSL material?**  
    The documented access is academic, and internal noncommercial experiments were discussed. Jury display of videos, frames or landmarks and deployment of the trained model in the demo remain unclear. Public redistribution is outside the established scope. Seek team/advisor confirmation for the intended use and use permitted team footage or aggregate evidence while unresolved.  
    Evidence · [SB-78](https://el-dili.atlassian.net/browse/SB-78).

15. **What are the Piper licensing conditions?**  
    The engine package is GPL-3.0-or-later. The selected voice card identifies CC BY-NC-SA 4.0 for the DFKI dataset and CC0 for its rdh base. Keep attribution and review the intended model use and redistribution separately. Engine licensing does not grant rights to the weights.  
    Evidence · [SB-69](https://el-dili.atlassian.net/browse/SB-69), [Piper licensing guide](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md), [voice card](https://huggingface.co/rhasspy/piper-voices/blob/58a8b9408e89ae616f72cdef2df05ebce43aa58d/tr/tr_TR/dfki/medium/MODEL_CARD).

16. **How will you demonstrate accessibility?**  
    The planned flow supports review and explicit confirmation before audio. Independent verification includes keyboard focus and Enter behavior. We will report observed results from SB-81 and any defects. A full accessibility conformance assessment has not been established.  
    Evidence · [SB-81](https://el-dili.atlassian.net/browse/SB-81), [SB-77](https://el-dili.atlassian.net/browse/SB-77).

17. **What if the camera or service fails during the presentation?**  
    Show the recoverable error and retry only when safe. SB-80 plans a labelled recorded-input path through the real pipeline, and SB-87 plans a screen recording of the full flow. Use either only after verification, clearly label recorded input, and disclose any failed live attempt.  
    Evidence · [SB-77](https://el-dili.atlassian.net/browse/SB-77), [SB-80](https://el-dili.atlassian.net/browse/SB-80), [SB-87](https://el-dili.atlassian.net/browse/SB-87).

18. **What would you improve next?**  
    First measure new-person performance and resolve parity and permission questions. Then evaluate additional classes and unsupported-sign handling with appropriate data and independent testing. Continuous signing and avatar generation would need separate linguistic and technical validation.  
    Evidence · [SB-75](https://el-dili.atlassian.net/browse/SB-75), [SB-78](https://el-dili.atlassian.net/browse/SB-78), [project overview](../README.md).

## Update before rehearsal

- SB-77 owner supplies the tested commit, environment, actual flow outcomes for all three signs, recoverable errors and cancellation results.
- SB-81 supplies per-sign correct/total attempts, test conditions, observed end-to-end audio latency and defects. Keep results explicitly unmeasured until evidence arrives.
- SB-84 and SB-76 owners confirm parity results and limitations. SB-78 records academic access as confirmed, jury display and model deployment as unclear, and public redistribution as outside the current scope. Obtain a team/advisor decision on the unclear uses before demonstrating restricted material.
- Ceren updates answers and links to verified evidence. Yasmin reviews the brief and coordinates the slide/rehearsal alignment under SB-79. Record review and unresolved questions before the presentation.

## Jury feedback process

Ceren records each jury question, reviewer name where appropriate, answer given, follow-up and owner. Ask for clarification if a question is ambiguous. Mark unanswered questions for follow-up instead of guessing. Keep named notes in the team's access-controlled project storage. Share only a redacted summary in Jira or the repository. Do not include restricted videos, landmarks, credentials or private correspondence.

| Time / topic | Reviewer name (private record only) | Question | Answer given | Follow-up / owner | Status |
|---|---|---|---|---|---|
| | | | | | |

After the presentation, Ceren consolidates the notes, links follow-up issues where needed and records the redacted summary on SB-82. Retention and access follow the team's agreed project storage rules.

# SB-60 — MVP Vocabulary and Pilot Demo Scenario Proposal

- **Jira:** [SB-60](https://el-dili.atlassian.net/browse/SB-60) (2 SP). Owner: Yasmin Malgir (Jira assignee).
- **Dates:** the SB-60 issue is due **7 December 2026**; SB Sprint 5 ends **13 December 2026**.
- **Written:** 6 December 2026.
- **Status:** Draft for team review. The Sprint 5 three-class recognition pilot selection was made following coordination between Yasmin, Ceren and Kutay; the source is relayed team correspondence (section 7.1), not a Jira record. The full MVP vocabulary, the final product scenarios and the closure of I1 are not settled. No advisor approval and no independent pull request approval are recorded. Review, checks and merge are pending.
- **Depends on:** [SB-48](SB-48_Coverage_Audit.md) (name-level coverage audit), [SB-49](SB-49_Quality_Filter_and_Subset.md) (quality filter and subset script), [SB-46](SB-46_AUTSL_Verification.md) (verified labels and splits). Related: [SB-62](https://el-dili.atlassian.net/browse/SB-62) (real AUTSL landmarks, Ceren Bilgenoğlu), [SB-64](https://el-dili.atlassian.net/browse/SB-64) (three-class baseline, Kutay).

## 1. Summary

1. **Demo scenario:** HP-1 (hospital desk), narrowed to the **separate recognition of three isolated signs: HASTANE, DOKTOR and YARDIM**. This is not fluent TİD sentence translation and not a working end-to-end system.
2. **Sprint 5 recognition pilot:** AUTSL classes **52 (doktor)**, **83 (hastane)** and **211 (yardim)**, using RGB colour videos only.
3. **Full MVP vocabulary:** kept separate. Section 6 lists a reasoned candidate set. It is not an accepted vocabulary.

**Not yet verified for any pilot sign:** TİD meaning, landmark usability, model performance, and a full-video visual check. A class-name match is not any of these.

## 2. Sources and limits

| Source | State |
|---|---|
| SB-48 report and evidence CSVs, SB-49 report and results (`origin/main` at `04068ea`) | Read |
| Local aggregate quality run on train and validation (5 December 2026) | Aggregate outputs in [SB-60/](SB-60/); the script was not re-run for this document |
| Jira SB-60, SB-62, SB-64 (description, acceptance criteria, comments) | Read on 5 and 6 December 2026. No comments exist on the three issues. SB-60's description was updated on 6 December |
| Confluence: Sprint 5 Planning Record (v7), Sprint 4 and Sprint 3 Review – Advisor Feedback, Statement of Work v16 (relevant sections), SB-48 summary | Read |
| Team correspondence of 6 December 2026 (section 7) | Relayed by the SB-60 owner. **Not independently checked in Jira or elsewhere** |
| TİD reference or competent reviewer; advisor decision on vocabulary | Not available |

Jira shows SB-60, SB-62 and SB-64 as "Yapılacaklar" (To Do) when read. That status alone does not show whether work has started. No SB-62 measurement or SB-64 training result was available to this document. The test split was not used.

## 3. AC-1 — Scenario coverage against SB-48

"Matched" means a class with the same Turkish name and an agreeing English label exists in the AUTSL class list (name level). It does **not** mean the TİD sign is verified. The table has 14 scenario–gloss rows covering 12 distinct glosses (YARIN and Mİ occur in two scenarios). SB-48 did not place any of them in its "needs linguistic check" category. That does not mean their TİD meaning has been verified: SB-48 compared class names and English labels only, and no sign was checked by a TİD user, an interpreter or the Current TİD Dictionary (SB-48 §1).

| Scenario | Required gloss | SB-48 status |
|---|---|---|
| HP-1 Hospital desk | HASTANE | matched (name level) |
| | DOKTOR | matched (name level) |
| | YARDIM | matched (name level) |
| HP-2 Pharmacy | İLAÇ | matched (name level) |
| | YARIN | matched (name level) |
| | Mİ | missing |
| HP-3 Classroom | YARIN | matched (name level) |
| | OKUL | matched (name level) |
| | BULUŞMAK | missing |
| | Mİ | missing |
| HP-4 Café | ÇAY | matched (name level) |
| | BİR | missing |
| | SİMİT | missing |
| | LÜTFEN | missing |

| Scenario | Matched / required (distinct glosses) |
|---|---|
| HP-1 | 3/3 |
| HP-2 | 2/3 |
| HP-3 (HP-3P has the same signed input) | 2/4 |
| HP-4 | 1/4 |
| All happy paths, distinct glosses | 7/12 |

- A missing class (for example Mİ) does not show that TİD needs a separate manual sign; whether a question can be formed without one is an open linguistic question.
- Outside the signed input, SB-48 also records ECZANE and TEŞEKKÜR as matched, SAAT as **requiring linguistic verification**, and RANDEVU, KARIN, AĞRI, GİTMEK, SU and BUGÜN as missing.

## 4. AC-2 — Demo scenario recommendation

| Scenario | Proposal | Reason |
|---|---|---|
| **HP-1** | **Retain, narrowed** to the three-sign recognition pilot | All three signed glosses are matched at name level. Other hospital words in the scenario descriptions (RANDEVU, KARIN, AĞRI) have no class. |
| HP-2 | Defer | Mİ has no class. A TİD-competent reviewer should say whether the question needs a separate sign before the scenario is rewritten. |
| HP-3 / HP-3P | Defer | BULUŞMAK and Mİ are missing. HP-3P also depends on the open blind-user decision (D-23). |
| HP-4 | Defer or rewrite | Only ÇAY is matched and there are no number classes. |

**What the narrowed HP-1 does not claim:** the other HP-1 steps (sentence building, confirmation, speech output, speech-to-avatar) are separate work. No model has been trained, so no recognition has been shown.

**Advisor input (reviewed, not a decision):** in the Sprint 3 review the advisor suggested preferring everyday vocabulary, and the team raised narrowing the hospital scenario to what the dataset contains; no guidance on narrowing was recorded. The Sprint 4 review asks that the audit be used when choosing a demo scenario and that the I1 decision be recorded separately; it gives no vocabulary sign-off.

**Alternatives (SB-48 evidence only).** SB-48 §6 lists classes named in `happy-paths.md` that could replace missing glosses (for example *beraber*, *arkadas*, *nerede*, *olur*, *tamam*, *rica_etmek*, *tesekkur*). They are candidates, **not verified synonyms**; each changes the scenario sentence and needs a meaning check and a team or advisor decision. İLAÇ, ECZANE, YARIN, OKUL, ÇAY and TEŞEKKÜR are matched at name level but do not complete any other scenario. No claim is made that the three pilot classes will be recognised better than any alternative; no model has been measured.

## 5. AC-3 — Three pilot classes (recorded separately from the full vocabulary)

### 5.1 What has and has not been checked

| Check | 52 doktor | 83 hastane | 211 yardim |
|---|---|---|---|
| Class ID and class name against the local class list; English label agrees (name level) | Checked | Checked | Checked |
| Labelled samples, train / validation | 112 / 18 | 126 / 20 | 127 / 20 |
| Signers, train / validation | 28 / 5 | 31 / 6 | 31 / 6 |
| Basic quality thresholds (measured on colour videos) | No exclusions | No exclusions | No exclusions |
| TİD meaning in the HP-1 context | **Pending** (no reviewer feedback recorded) | **Pending** | **Pending** |
| Landmark output and usability | **Not measured** | **Not measured** | **Not measured** |
| Model performance | Not trained | Not trained | Not trained |

- The pilot keeps the original AUTSL train and validation splits, which have separate signers (SB-46).
- The pilot uses **RGB** colour videos only. Statement of Work v16 (section "Scope of Work (Deliverables)", sub-section "Out-of-scope / not part of agreed MVP") lists "RGB-D / Kinect-style depth input or equivalent non-RGB capture paths" as excluded from the current MVP.
- No class-specific landmark problem has been observed or verified. The order in which SB-62 measures the classes is a scheduling choice, not a finding.
- The two-hand detection rate alone should not be treated as a clip-usability criterion. SB-62 and SB-64 need to agree a usability criterion.
- This document does not redefine "verified class IDs" in SB-62 AC-1. Above is the evidence that exists; the meaning and landmark checks are pending.
- **The SB-62 sampling rule is not decided here.** The quality run below limits selection to 40 train videos per class. That limit is a parameter of the run, not an agreed sampling rule.

### 5.2 Quality run on train and validation (aggregate)

The run measured simple brightness, contrast, sharpness, motion and frozen-frame values on the colour videos of the three classes. It checks none of: whether the sign is correct, whether hands are visible, whether MediaPipe can track the signer. The aggregate outputs are in [SB-60/](SB-60/): [summary.csv](SB-60/summary.csv), [class-summary.csv](SB-60/class-summary.csv), [quality-distribution.csv](SB-60/quality-distribution.csv) and [run.json](SB-60/run.json). `run.json` lists `no_quality_selection: ["test"]`, a script parameter (the same default appears in the SB-49 record). The run read only train and validation; its outputs contain no test rows.

| Item | Record |
|---|---|
| Script | `ml/data/select_subset.py` (SB-49), `origin/main` at `04068ea`; the file is identical to the version `e000c69` used in the SB-49 full run |
| Run | 5 December 2026, Windows 11, Python 3.12.7, OpenCV 5.0.0, NumPy 2.4.6; the 14 unit tests in `test_select_subset.py` (small synthetic videos, no AUTSL data) passed in the terminal before the run |
| Parameters | `--classes 83,52,211`, 40 per class, train and validation only; defaults for all thresholds (frames ≥ 16, brightness 30–225, contrast ≥ 15, motion ≥ 0.5, frozen ratio ≤ 0.5) |
| Inputs | The SHA-256 values of the class list, train labels and validation labels match those recorded in SB-49 |

| Split | Measured | Excluded by thresholds | Passed but not selected | Selected | Distinct signers across the three classes |
|---|---|---|---|---|---|
| train | 365 | 0 | 245 | 120 | 31 |
| validation | 58 | 0 | 0 | 58 | 6 |
| **total** | **423** | **0** | **245** | **178** | |

- No colour video was missing or unreadable.
- The **245 train videos not selected passed every threshold**; they were left out only by the 40-per-class limit. They are not broken or unusable. Validation has at most 20 videos per class, so all were selected.
- The lowest train motion value was 0.629, above the 0.5 threshold. The per-class counts match the SB-49 class summary for the same classes.
- Having no exclusions says nothing about sign correctness, hand visibility, landmark success or model accuracy.

## 6. Proposed fuller MVP candidate set (separate; not an accepted vocabulary)

The evidence supports at most a candidate list of the **nine glosses matched at name level in SB-48**: HASTANE, DOKTOR, YARDIM, İLAÇ, ECZANE, YARIN, OKUL, ÇAY and TEŞEKKÜR. SAAT would join only after a positive linguistic check. Across the nine glosses, each class has 112–127 train and 16–20 validation labelled samples (SB-48 `coverage-glosses.csv`), and no threshold exclusions in the SB-49 run on train and validation.

Proposed conditions for adding a class (for the team and advisor to accept or change):

1. The sign's intended TİD meaning is confirmed by a TİD-competent reviewer or accepted reference, with the source recorded.
2. Usable landmark output exists in train and validation, using a usability criterion set beforehand.
3. The vocabulary is fixed without test results.
4. The avatar clip library is assessed separately.
5. The team and the advisor decide.

Statement of Work v16 (section "Purpose of the Project", objective O1) asks for an MVP vocabulary selected from the dataset classes "with priority for health, pharmacy, public services and daily conversation, and fixed after the coverage audit using training and validation data only". In the parts of the Statement of Work searched for this document (objective O1, "Acceptance criteria", "Requirements and planned verification", "Schedule of Deliverables", and the "Currency check" under "Literature Review"), no fixed MVP vocabulary size was found. The only count, "150 signs", is marked "partly outdated" in that "Currency check" table. This was a text search, not a full read of the whole document. The nine glosses cover health, pharmacy and everyday words; none was chosen specifically for public services. Whether this set is enough is a team and advisor decision. SB-60 does not set or approve it.

## 7. AC-4 — Decision status and follow-up

### 7.1 Sprint 5 pilot selection

HASTANE (83), DOKTOR (52) and YARDIM (211) were selected for the Sprint 5 recognition pilot following coordination between Yasmin, Ceren and Kutay. The source is team correspondence dated 6 December 2026, relayed by the SB-60 owner. It has not been independently checked in Jira or elsewhere.

This records the **Sprint 5 recognition pilot selection** only. It is not an advisor approval, an independent pull request approval, or a completed TİD meaning or landmark check. The full MVP vocabulary and the final product scenarios remain separate, open decisions.

### 7.2 Responsibilities

Sources are marked: **Jira** (read on 5 and 6 December 2026), **Confluence** (Sprint 5 Planning Record), **correspondence** (relayed, not independently verified).

- **SB-62, Ceren Bilgenoğlu (Jira):** run SB-50 on the authorised local data for the three pilot classes, validate the landmark outputs, and record the three verified class IDs and the sampling rule.
- **SB-64, Kutay (Jira):** prepare, train and evaluate the three-class baseline. Training starts after the train and validation outputs of all three classes are verified (**correspondence**; not stated in the SB-64 description).
- **Yasmin Malgir (SB-60 assignee, Jira):** coordinates, with the team and the advisor, the identification of a suitable TİD-competent person; records that person's feedback for each pilot sign once it is received; and coordinates the submission of the full MVP and scenario proposal for team and advisor evaluation and the documentation of the decision status. SB-60 AC-3 (**Jira**, as read on 6 December) asks to record reviewer feedback when it exists, or to mark the check as pending. This coordination does not mean she performs the TİD verification or approves the MVP scope alone. The TİD verifier is **not yet identified**.

### 7.3 Open items

| Open decision or evidence | Current status | Step needed | Follow-up | Target | State |
|---|---|---|---|---|---|
| TİD meaning of HASTANE, DOKTOR, YARDIM in the HP-1 context | No reviewer identified; no feedback recorded; check pending for each sign | Identify a competent reviewer; record feedback per sign, or keep the check marked pending | Coordination: Yasmin Malgir. Reviewer: **not yet identified** | 13 Dec 2026 proposed for obtaining an opinion; not a commitment | Open. If no opinion is obtained this sprint, the meaning check stays pending |
| Landmark usability for the three classes | Not measured | SB-62 outputs; agree a usability criterion | Ceren Bilgenoğlu (SB-62), with Kutay (SB-64) | SB-62 issue due 10 Dec (Jira, read 5 Dec) | Open |
| SB-62 sampling rule | Not decided | Record the rule in SB-62 | Ceren Bilgenoğlu (SB-62) | As SB-62 | Open |
| Three-class baseline | No training result available to this document | Train after all three classes are verified | Kutay (SB-64) | SB-64 issue due 13 Dec (Jira, read 5 Dec) | Open |
| Final product demo scenario (HP-1 or another) | The narrowed three-sign HP-1 pilot is selected for Sprint 5 (7.1). Approval of HP-1 as the final product scenario has not been given | Team and advisor review | Coordination: Yasmin Malgir; decision: team and advisor | — | Open |
| Fuller MVP vocabulary and scenarios (I1) | Candidate set in section 6 | Submit for evaluation; document open decisions and the result | Coordination: Yasmin Malgir; decision: team and advisor | — | Open. SoW v16 ("Schedule of Deliverables", Table 5) lists I1 "MVP vocabulary and scenarios fixed after the coverage audit" as expected on 29 Nov 2026; **no closure record was found, so closure could not be verified** |
| HP-2/HP-3/HP-4 rewrite or deferral, including the Mİ question | Deferred | Reviewer input, then a team and advisor decision | Coordination: Yasmin Malgir | — | Open |

The TİD meaning check is not an added closing condition for SB-60: AC-3 asks to record reviewer feedback when available, or to mark the check pending, and the pending check and its coordinator are recorded above.

## 8. Acceptance criteria and sections

| AC | Section |
|---|---|
| AC-1 | Section 3 |
| AC-2 | Section 4 |
| AC-3 | Sections 5 and 6 |
| AC-4 | Section 7 |

## 9. Known limitations

- Every class match is at name level. TİD meaning, landmark usability and model performance are not verified.
- The quality values are simple screening measures. A full-video visual check has not been made.
- The pilot selection comes from relayed correspondence and is not checked in Jira.
- The Sprint 5 three-class pilot selection followed coordination between Yasmin, Ceren and Kutay (section 7.1). The full MVP vocabulary, the final product scenarios, the TİD reviewer and the closure of I1 are not settled. No advisor approval and no independent pull request approval are recorded.

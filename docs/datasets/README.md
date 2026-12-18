# Dataset records

Index of the dataset documents for SignBridge-TR. Dataset files (videos, label files, the full class list or mapping, archives, credentials) are never stored in this repository; see the usage conditions in SB-16 and SB-46.

| Jira | Document | Content |
|---|---|---|
| [SB-12](https://el-dili.atlassian.net/browse/SB-12), [SB-52](https://el-dili.atlassian.net/browse/SB-52) | [tid-dataset-exploration.md](tid-dataset-exploration.md) | AUTSL and BosphorusSign22k comparison; format, label and suitability notes with their sources |
| [SB-16](https://el-dili.atlassian.net/browse/SB-16) | [SB-16_AUTSL_Access_Request.md](SB-16_AUTSL_Access_Request.md) | AUTSL access request and response record; usage commitments |
| [SB-46](https://el-dili.atlassian.net/browse/SB-46) | [SB-46_AUTSL_Verification.md](SB-46_AUTSL_Verification.md), evidence in [SB-46/](SB-46/) | Verified archives, counts, label format, class mapping and signer-independent splits |
| [SB-47](https://el-dili.atlassian.net/browse/SB-47) | [SB-47_Storage_and_Schema.md](SB-47_Storage_and_Schema.md), [SB-47_Validation.md](SB-47_Validation.md) | Lexicon metadata storage decision, schema and validation |
| [SB-48](https://el-dili.atlassian.net/browse/SB-48) | [SB-48_Coverage_Audit.md](SB-48_Coverage_Audit.md), evidence in [SB-48/](SB-48/) | Scenario coverage audit against the AUTSL class list |
| [SB-51](https://el-dili.atlassian.net/browse/SB-51) | [SB-51_Metadata_Import.md](SB-51_Metadata_Import.md) | Metadata import tool, schema boundary and fabricated-data validation |
| [SB-60](https://el-dili.atlassian.net/browse/SB-60) | [SB-60_MVP_Vocabulary_and_Pilot_Proposal.md](SB-60_MVP_Vocabulary_and_Pilot_Proposal.md), evidence in [SB-60/](SB-60/) | Proposal for the demo scenario, the three-class Sprint 5 recognition pilot and a candidate MVP vocabulary, with decision status |
| [SB-63](https://el-dili.atlassian.net/browse/SB-63) | [SB-63_AUTSL_Metadata_Import_Reconciliation.md](SB-63_AUTSL_Metadata_Import_Reconciliation.md) | Real AUTSL metadata import, count reconciliation and repeat-import results |
| [SB-61](https://el-dili.atlassian.net/browse/SB-61) | [SB-61_Landmark_Overlay.md](SB-61_Landmark_Overlay.md) | Hand landmark overlay for one video and its SB-50 `.npz`, frame-alignment check, rerun commands and limitations |
| [SB-66](https://el-dili.atlassian.net/browse/SB-66) | [SB-66_Missing_Hand_Demo.md](SB-66_Missing_Hand_Demo.md) | Missing-hand states and events, no-stale and resume checks, synthetic fixture, expected-vs-observed demo and teammate reproduction checklist |
| [SB-64](https://el-dili.atlassian.net/browse/SB-64) | [SB-64_Three_Class_Baseline.md](SB-64_Three_Class_Baseline.md) | Three-class (DOKTOR, HASTANE, YARDIM) recognition baseline on the SB-62 landmarks: commands, method and validation results |
| [SB-65](https://el-dili.atlassian.net/browse/SB-65) | [SB-65_Filtering_Demo.md](SB-65_Filtering_Demo.md) | Repeatable before-and-after walkthrough of the SB-49 filtering run from the committed aggregates |
| [SB-72](https://el-dili.atlassian.net/browse/SB-72) | [SB-72_Landmark_Feature_Contract.md](SB-72_Landmark_Feature_Contract.md) | Shared 543/553 landmark mapping, 98-value frame features, normalisation, gap handling and 16-step resampling contract |
| [SB-75](https://el-dili.atlassian.net/browse/SB-75) | [SB-75_New_Person_Early_Recognition.md](SB-75_New_Person_Early_Recognition.md) | Privacy-gated new-person evaluation protocol, 18-attempt aggregation and browser/fallback evidence plan |
| [SB-76](https://el-dili.atlassian.net/browse/SB-76) | [SB-76_Legacy_vs_Tasks_Extraction.md](SB-76_Legacy_vs_Tasks_Extraction.md) | Legacy vs Tasks paired landmark extraction metrics, native 1280x720 comparison, feature differences and LR prediction agreement |
| [SB-83](https://el-dili.atlassian.net/browse/SB-83) | [SB-83_Model_Environment_Handover.md](SB-83_Model_Environment_Handover.md) | Runtime model export without training IDs, parity vectors, video-to-score command, Python environments and the mediapipe 0.10.9 availability problem with measured fallback differences |


Order of the AUTSL records: access (SB-16) → verification (SB-46) → exploration summary (SB-12/SB-52) → coverage (SB-48) → metadata import tool (SB-51) → MVP and pilot proposal (SB-60) → real metadata import and reconciliation (SB-63) → three-class baseline (SB-64) → filtering demo (SB-65) → landmark-to-feature contract (SB-72) → model and environment handover (SB-83) → new-person pilot (SB-75) → legacy/Tasks extractor measurement (SB-76).

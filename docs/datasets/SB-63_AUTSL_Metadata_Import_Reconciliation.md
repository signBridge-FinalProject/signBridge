# SB-63: Real AUTSL Metadata Import and Reconciliation

**Jira:** [SB-63](https://el-dili.atlassian.net/browse/SB-63)
**Snapshot label:** `SB-46-verified-local-copy` (a team-defined local snapshot label, not a provider-issued version)
**Scope:** Metadata import only. No video files, landmark outputs, or media scan were used.

## Import configuration

The existing SB-51 importer was run against the authorised local AUTSL class mapping and the original train, validation, and test label files. The same SQLite database, snapshot label, inputs, and expected counts were used for both runs. The report path was the only run-specific argument that changed. `--media-root` was omitted.

Environment: Windows PowerShell, Python 3.14.3, SQLite 3.50.4. The importer uses Python's standard library.

**Run date:** The retained console transcript does not include an execution timestamp. The report was first committed on 8 December 2026, so the imports were completed by that date; the exact run date and time were not recorded.

**Importer tests:** No SB-51 test-suite run is recorded for this Windows/Python 3.14.3 import session. The SB-51 document records 53 tests on fabricated files under macOS/Python 3.11.4; that is separate test evidence.

## Exact import command

The first import was run from the repository root. Private local paths are replaced with `<private>` placeholders. The second run used the same command with only the `--report` path changed.

```powershell
python backend/db/import_dataset.py `
  --db "<private>\SignBridge-private\sb63_autsl.sqlite3" `
  --dataset-version "SB-46-verified-local-copy" `
  --local-snapshot `
  --mapping "<private>\AUTSL\verification\class-id-sign-mapping.csv" `
  --labels "train=<private>\AUTSL\train\train_labels.csv" "validation=<private>\AUTSL\labels\validation\ground_truth.csv" "test=<private>\AUTSL\labels\test\ground_truth.csv" `
  --expect "train=28142,validation=4418,test=3742,classes=226,signers=43,train_classes=226,validation_classes=226,test_classes=226" `
  --report "<private>\SignBridge-private\sb63_first_report.json"
```

## Input file hashes

| Input | Size (bytes) | SHA-256 |
|---|---:|---|
| `class-id-sign-mapping.csv` | 5,428 | `57A2A1FBAA2E1646089CBAAA346F8448039CF0DE2B6CDC6AA1BBC856A82F2EB1` |
| `train_labels.csv` | 653,817 | `13ab78789655d5ccde3a056968bc3c3433002a459d9ae383822bab5223e7b86c` |
| `validation/ground_truth.csv` | 102,264 | `12e74248fb6199ad41fa58aa85b151966e6da31912ec109b790c6c6d627c773b` |
| `test/ground_truth.csv` | 86,676 | `a3fe15717484beb2565fd812aba720afcccb36c43173f891ce31163af9137651` |

The mapping digest is from the authorised local PowerShell SHA-256 output. The label-file sizes and digests match the SB-48 input record.

## Reconciliation results

| Split | Samples | Signers | Classes |
|---|---:|---:|---:|
| Train | 28,142 | 31 | 226 |
| Validation | 4,418 | 6 | 226 |
| Test | 3,742 | 6 | 226 |
| **Total** | **36,302** | **43** | **226** |

All file, database, and expected-count comparisons matched in both runs.

## Repeat-import check

| Table | First run: inserted | Second run: inserted | Second run: unchanged |
|---|---:|---:|---:|
| `dataset_release` | 1 | 0 | 1 |
| `dataset_class` | 226 | 0 | 226 |
| `dataset_split` | 3 | 0 | 3 |
| `dataset_signer_split` | 43 | 0 | 43 |
| `video_sample` | 36,302 | 0 | 36,302 |

Both runs completed with exit code `0`. The database check reported `integrity_check = ok` and `foreign_key_violations = 0` after each run. The second run added no rows.

## Data handling

The populated SQLite database, source CSV files, and full JSON reports remain outside the repository. This document contains aggregate counts, input digests, and run results only.

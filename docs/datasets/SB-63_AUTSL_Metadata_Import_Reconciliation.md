# SB-63: Real AUTSL Metadata Import and Reconciliation

**Jira:** [SB-63](https://el-dili.atlassian.net/browse/SB-63)
**Snapshot label:** `SB-46-verified-local-copy` (a team-defined local snapshot label, not a provider-issued version)
**Scope:** Metadata import only. No video files, landmark outputs, or media scan were used.

## Import configuration

The existing SB-51 importer was run against the authorised local AUTSL mapping and the original train, validation, and test label files. The same SQLite database, snapshot label, inputs, and expected counts were used for both runs. The report path was the only run-specific argument that changed. `--media-root` was omitted.

Environment: Python 3.14.3, SQLite 3.50.4. The importer uses Python's standard library.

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

The populated SQLite database, source CSV files, and full JSON reports remain outside the repository. This document contains aggregate counts and run results only.

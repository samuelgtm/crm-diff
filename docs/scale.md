# How large a migration did the comparison check?

The fictional migration passed at 10,000 raw rows. A 100,000-row stretch run also reconciled. **The separate commercial owner comparison stops at 10,000 rows per cut.** It rejected the larger input. Keep the original complete cuts and escalate an unsupported population to its steward. Splitting one cut can hide duplicates and movement across the split.

## Repeat the measurement

Run each line separately from this source tree with Python 3.12. No service, package install or customer file is involved.

```sh
python -I -B -S check_scale.py
python -I -B -S scale.py
python -I -B -S scale.py --size 10000 --seed 38
python -I -B -S scale.py --size 100000 --seed 38
```

The default uses temporary files. Add `--out ../fictional-cut` to keep a new directory with the raw export, correction log, quarantine positions, normalized snapshots, crosswalk, commercial cuts and JSON report. Existing destinations are refused. A failed run can leave partial files in a requested directory. Treat only a complete, successful report as measured.

| Raw rows | Duplicate IDs | Rows quarantined | Admitted | Closed | Late corrections | Held open deals |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 10 | 20 | 980 | 30 | 30 | 60 |
| 10,000 | 100 | 200 | 9,800 | 300 | 300 | 600 |
| 100,000 | 1,000 | 2,000 | 98,000 | 3,000 | 3,000 | 6,000 |

Each shuffled group of 100 contributes 91 rows for branch A. Both occurrences of every duplicate are excluded before strict snapshot ingestion. Positions are local CSV record numbers with the header at 1. Closed deals remain in the population and contribute zero open exposure. Corrections effective January 5 and observed January 9 change only the staged edition. A second set of staged records points to the wrong branch. The harness verifies both sets by deal reference.

The control uses the seeded sum of group prices, with distinct currency offsets. Each group has 31 USD, 32 EUR and 32 CAD open deals. Within each currency one correction adds 37 minor units and one separate branch conflict holds its original value. The comparison must reconcile raw to eligible plus held in each unit. At 10,000 rows the expected balances in cents were

| Currency | Source | Staged | Eligible | Held |
| --- | ---: | ---: | ---: | ---: |
| USD | 1,488,368,559 | 1,488,372,259 | 1,392,344,781 | 96,027,478 |
| EUR | 1,536,700,448 | 1,536,704,148 | 1,440,656,670 | 96,047,478 |
| CAD | 1,537,020,448 | 1,537,024,148 | 1,440,956,670 | 96,067,478 |

## Observed envelope

One run per size on Windows AMD64, 24 logical CPUs, CPython 3.12.10, seed 38. Wall seconds use the monotonic performance counter. Peak is the process lifetime working set in MiB. Each process includes generation, validation, snapshot loading, comparison and a separate commercial probe with unique IDs and one seller change per 100 rows. Startup and final report serialization are outside the timer.

| Rows | Migration seconds | Commercial seconds | Total seconds | Peak MiB | Commercial outcome |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1,000 | 0.169 | 0.076 | 0.245 | 99.1 | HOLD, 10 changes |
| 10,000 | 0.612 | 0.251 | 0.863 | 117.6 | HOLD, 100 changes |
| 100,000 | 6.422 | 0.417 | 6.839 | 291.4 | INVALID, `check_row` |

Exit 0 means the expected results, including the 100k refusal, matched. The migration still requires review. Unexpected results exit 2. This exercise covers two branches and two contacts using the existing in-memory reader. It does not establish capacity for wide files, larger relationship tables, arbitrary graph joins or live imports. Keep the [small example](../README.md) for routine checks and the [reviewed import procedure](private-import.md) for actual cutovers. Never drop duplicate rows from real evidence to make a review pass.

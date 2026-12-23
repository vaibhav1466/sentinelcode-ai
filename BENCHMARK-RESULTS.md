# Inventory microbenchmark

Local Python 3.14.7, 2026-12-23. Three consecutive collections of the same synthetic temporary tree with 1,000 files of 4,096 bytes each. Includes traversal, hashing and manifest construction. Excludes SQLite, startup and fixture creation. Cache state uncontrolled. Reproduce with `PYTHONPATH=src python3 benchmarks/inventory.py`.

{"files": 1000, "seconds": [0.202617, 0.042232, 0.02987], "distinct_manifests": 1}

No accuracy, security coverage, model cost or patch quality measurements were made.

The pre-change rerun on 2026-12-23 returned 1,000 files, one distinct manifest and durations of 0.024071, 0.023045 and 0.020643 seconds. This measured the original inventory only.

## 0.3.0 synthetic administrative records

One local run of PYTHONPATH=src python3 benchmarks/records.py under Python 3.14.7. All timings are milliseconds inside an open transaction. Setup and commit excluded.

| Operation | Result |
|---|---|
| Initial 500 records | 11.862 ms, 100 distinct, 400 duplicates |
| Repeat identical batch | 10.705 ms, zero added |
| 100 aggregate contexts | 1.185 ms |
| 100 mock responses | 3.409 ms, 100 accepted by schema |
| 100 repeated consultations | 3.024 ms, 100 cache hits |
| One-based LF line bounds | 200/200 expected results on a 100-line file |
| External tokens | 0 |

No real model, security labels, false-positive accuracy, quotation accuracy or live scanner effectiveness were measured. No speedup claim follows from one timing sample.

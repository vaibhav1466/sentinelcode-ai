# Verification · 2026-12-23

## Desktop development build · 2026-12-27

On Linux with Python 3.14.7 and PySide6 Essentials 6.12.1, the offline wheel installation in `tests/verify.sh` passed all 38 tests under Xvfb with the structure dependencies present. CLI inventory, review, doctor and structural export smoke checks succeeded. A separate base Python run passed 31 tests and skipped seven optional cases. The installed desktop entry point opened the synthetic demo under X11 and removed its temporary store on close.

The desktop checks cover authorization, project registration, review changes, historical read-only controls, file filtering, stale decisions and export. Service tests cover project isolation, manifest and snapshot matching, gate exit codes, redaction, rollback and old schema handling. Testing used synthetic data. Other desktop platforms and production scale remain unverified.

## Initial CLI verification

Linux, Python 3.14.7, pip 26.1.1, setuptools 78.1.1. Initial nine CLI tests passed. After tightening registration, sh tests/verify.sh built and installed the wheel offline in a temporary directory. All 12 unittest cases passed in 1.477 seconds. The installed executable initialized storage, registered a synthetic tree, indexed one file, recorded DOC1 as inconclusive, showed that count and returned database ok.

Strategy uses temporary trees and databases, real CLI parsing and controlled failure injection. SR1 and SR6 cover authorization, aliases, root replacement and metadata handling. SR2 covers links, FIFO, limits and truncated reads. SR3 checks absence of a marker in SQLite. SR4 checks isolation, invalid IDs, stale decisions and history. SR5 covers rollback after injected audit failure and unknown schema refusal. This is sampled coverage. Concurrent filesystem races, crash recovery, other interpreters and deployment environments remain untested.

## 0.2.0 verification · 2026-12-23

Before source modifications the original wheel passed 12 tests in 5.031 seconds and its CLI smoke workflow. The inventory benchmark repeated one manifest across three runs.

After changes the installed 0.2.0 wheel with the optional grammars passed 16 tests in 3.364 seconds. The smoke test exported snapshot 2 with class Example at main.py line 1. The base environment passed 14 tests with two optional tests skipped. The expanded fixture initially omitted its services directory. Creating it in test setup fixed that test failure.

The suite exercises four manifest formats, five grammar modes, malformed TypeScript, oversized PHP, unsupported files, control IDs, project scope, graph rollback, v1 project preservation, PHP and TypeScript links and cache reuse after deleting a Python module. It does not establish language completeness or native parser isolation.

## Phase 3 partial release · 0.3.0

The original installed v0.2.0 wheel passed all 16 tests in 4.061 seconds and the CLI graph smoke test before edits. With the same Python 3.14.7 host and local grammar dependencies, STRUCTURE_LIB="$PWD/.venv/lib" sh tests/verify.sh built v0.3.0 and passed 27 tests in 22.852 seconds plus the CLI smoke workflow.

New tests cover process denial of open and socket via SIGSYS, worker protocol rejection, simulated crash, real timeout and retry, stale and symlink references, malformed imports, duplicate provenance, project isolation, disposition history, deletion refusal, mock response and byte limits, context exclusion, v2 backup, simulated migration failure, restart and restoration. The failed migration test injects invalid SQL just before commit. It does not simulate power loss. The v2 fixture preserved a requirement decision. A v3 backup restored matching observation history. No user database was migrated.

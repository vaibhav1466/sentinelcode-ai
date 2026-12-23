# Handoff · 0.3.0

Work from /home/samurai/project/sentinelcode-ai. The project is outside Git. No remote publication. On this machine Python 3.14.7 and the optional native dependencies installed via pip --target .venv/lib are available. This directory is an ignored package target, not an activated virtual environment. Run

```sh
STRUCTURE_LIB="$PWD/.venv/lib" sh tests/verify.sh
PYTHONPATH=src:.venv/lib python3 -m sentinelcode.cli --help
```

On another machine install the structure extra as documented in README. tests/verify.sh builds a fresh wheel without downloading dependencies. Set STRUCTURE_LIB to the absolute installed package directory to enable the extra CLI smoke step.

The default CLI needs only the Python runtime on Linux. Structural mode needs the extra and libseccomp.so.2. Confirm 27 tests and graph smoke output. Run PYTHONPATH=src python3 benchmarks/records.py for administrative benchmarks.

Schema bootstrap in database.py chains graph.MIGRATION and records.MIGRATION. Backup the private v2 state with backup before init. Restore to a new directory only. Never convert a user's active state without their approval. tests/test_phase3.py includes a populated v2 fixture and SQL rollback test.

Read isolation.py and worker.py together for the parent and child contract. graph.Builder invokes the child only on uncached eligible files. archive.py handles restricted SARIF metadata, review.py manages human records and mock consultations, recovery.py checks copies. See README for exact input limits and required fileSha256. No scanner or external model runs.

Phase 3 remains partial. Next prioritize a repository-wide time limit, administrative pagination and crash testing. Preserve snapshot scoping, explicit structural opt-in, no report prose in context, no automatic acceptance and the private-state assumption.

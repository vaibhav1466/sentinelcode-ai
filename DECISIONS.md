# Decisions

- Use Linux directory descriptors and no-follow opens. Portability is deferred to preserve traversal guarantees.
- Use argparse, dataclasses, sqlite3 and unittest. The current host lacks uv, pytest and Typer. No third-party runtime packages are needed. Evaluate SQLAlchemy and Alembic when adding PostgreSQL.
- Rehash every file. Metadata alone cannot establish unchanged content. Deduplicate file metadata in storage and compute deltas by digest.
- Use enumerated decisions and public IDs to avoid free-text secrets. Keep paths private. Avoid invoking Git in untrusted workspaces. A supplied revision is an assertion only.

- Choose SQLite adjacency storage over a second graph service or in-memory NetworkX mirror. The ledger already provides scoped snapshots, indexes, referential integrity and rollback.
- Require --structure to persist extra metadata. Pin the verified native modules in an optional extra. The parser consumes the hash buffer without reopening repository paths.

- Worker-per-cache-miss prioritizes a clean process boundary over throughput. No permissive fallback when seccomp is unavailable.
- Keep a narrow offline archive with content hashes and fixed reason codes. Exclude untrusted report prose from storage and provider context. Retain unverified assertions as human records.

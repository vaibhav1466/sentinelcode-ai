# SentinelCode AI architecture

The local product records what files existed and which explicit requirements a human reviewed. It makes no vulnerability or compliance determination.

## Desktop and review gate

The optional PySide6 desktop and CLI use the same ledger operations for registration, inventory, requirement creation and decisions. The desktop runs one transaction at a time in a background thread. Each operation owns its SQLite connection. Only the main thread updates widgets. Desktop registration includes the first inventory in the same write transaction.

`workspace.py` builds project-scoped snapshot views. File comparisons use stored hashes and include deletions. Requirement registration applies to the current snapshot and future snapshots. Historical views use the next inventory event ID as the cutoff for requirements added later. Every snapshot replays only its own decisions. The latest accepted decision for every registered requirement is necessary for the gate, with at least one requirement required. The CLI additionally checks the supplied snapshot is current and compares the expected manifest.

`handoff.py` reads the selected review in one transaction and writes a limited HTML and JSON packet in a fresh private directory. Export files need their own retention policy. An interrupted export can leave an incomplete directory. Neither handoffs nor gate responses are signed.

## Data flow and contracts

1. CLI parses a project slug, local directory and explicit authorization. Registration binds the canonical directory, device and inode to a project in a private operator store. No repository configuration is trusted.
2. Inventory accepts that binding and returns a bounded sequence of file records (relative path, size, SHA-256, language). Filesystem access ends here. A canonical manifest digest identifies the observed bytes. Optional operator commit labels have separate provenance.
3. A transaction writes an immutable snapshot and a scoped audit event. Comparison uses the preceding snapshot in the same project. Content changes and deletions both count.
4. A requirements registrar accepts public requirement IDs. Human review binds one ID and one snapshot to a disposition and reason code. Latest decision wins for display. Older events remain available.
5. Reporting reads a single consistent database view. JSON output is local and confidential. Review coverage counts decisions, never files proven secure.

## Extension boundaries

Future workers receive a project, snapshot, task ID, schema version and input digest. They return typed artifacts with producer version, provenance and completion status. The coordinator alone owns persistence. Use a unique task key and transactional lease with expiry for retries. Cancelled tasks produce no trusted output. Separate human decisions from machine artifacts. Workers have no command, network or repository write capability.

Planned architecture metadata consists of modules and import edges keyed by snapshot and parser version. A future documentation assistant can summarize approved public policy text under a budget, with no repository access or authority to record decisions. A separate approval service would bind a human change request to a diff digest and test receipt. Any local execution service requires an independently enforced sandbox and an explicit test allowlist. CI consumes only approved policy records. A read-only API needs authenticated project membership and field-level output restrictions before exposing aggregate views.

## Storage evolution

Local schema is versioned in database.py. Future PostgreSQL deployment separates projects, repository bindings, snapshots, file identities, requirements, review sessions, decisions and events. Add tasks, agents, tool receipts, providers, usage, cost, reference editions, exceptions with expiry, change proposals, regression receipts and report artifacts only alongside their lifecycle controls. Use project-scoped foreign keys and row policies. Migrate through additive changes, backfill, verify counts and restore a backup in staging before cutover.

## Structural indexing in v2

The opt-in observer captures only eligible file bytes while hashing the already-open descriptor. The structure module maps extensions to native grammars, walks concrete syntax trees and emits a compact abstract representation of declarations and imports. It also parses manifest names, classification hints and control IDs. Add new adapters through GRAMMARS, parser factories and syntax extraction. Bump the engine revision on semantic changes.

Graph storage uses SQLite adjacency lists. A graph belongs to one snapshot. Vertices reference snapshot files. Typed edges reference their source and optional file target within the same snapshot. Terminal annotations use relation and label. Incoming and outgoing indexes support reverse and forward queries. Import resolution runs against the complete current file set after traversal. Stored edge sets remain available after files change. Graph export checks project ownership before reading nodes or edges.

The analysis cache is keyed by project, SHA-256, input kind and extractor plus grammar versions. Cache hits reuse facts including parse statuses. A moved file receives a new path classification. Resolution runs again even for cache hits. Cache writes, graph, manifest and audit event share a transaction. Per-file parse errors appear in node status. Global limits abort the transaction.

## v3 administrative archive

CLI routes supplied JSON bytes to archive.parse and archive.ingest. The importer checks the referenced snapshot, stored file digest, current file bytes and line bounds. It stores a receipt digest and a normalized observation keyed by project, snapshot and a digest of tool label, version, hashed tool/rule identity, level, location and expected content hash. The origin join preserves multiple receipt associations. Identical records in the same receipt collapse. Receipt association and human review events use the same transaction as their changes.

records.MIGRATION adds receipt, observation, origin, disposition and consultation. Composite foreign keys bind records to their owning project and snapshot. SQLite triggers block updates and deletes on dispositions. Current status comes from the last disposition. A database administrator can change the schema. This is no tamper-proof log.

review.context selects hashes and bounded aggregate component, requirement and decision counts. No source snippets, report text or instructions enter the mock provider. A 2,048-byte cap applies before invocation. Response validation permits only a fixed human-review action and boolean metadata. Consultation cache keys include the observation ID, mock revision and context digest. Human review is a separate command.

isolation.extract launches worker.py under an isolated interpreter with a clean environment, closed unrelated descriptors and anonymous bounded output. Trusted imports precede seccomp installation. Only then does the worker consume bytes. The parent validates the result structure. Recovery uses SQLite online backup, integrity and foreign key checks and a streamed SQL dump comparison before linking a new file into place.

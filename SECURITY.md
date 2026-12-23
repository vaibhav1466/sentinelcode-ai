# Security and privacy policy

Use a trusted private home directory outside all input trees. Never place source files, credentials or private text in CLI arguments. Paths, hashes, revision labels, IDs, local UIDs and timestamps are confidential. Keep output and storage on an access-controlled encrypted volume. Nothing is sent to a provider. Only register explicitly authorized trees and stop use if authorization expires.

The ledger retains history indefinitely. Establish a retention schedule before use. For offline backup, stop writers after successful completion, run doctor, copy the closed store to private storage and verify the copy with --home and doctor. No automatic deletion or rotation. Report issues privately to the deploying maintainer using synthetic data.

Structural mode additionally stores identifiers, module specifiers, public control IDs, package names, component hints and their locations. These can contain sensitive strings. Filtering syntax cannot guarantee redaction. Only enable it for trees approved for this metadata collection. Keep graph JSON and cache backups private.

## Release 0.3.0

The Linux parser worker has a two-second CPU limit, five-second subprocess timeout, 256 MiB address space, disabled core dumps and 2 MiB output limit. A syscall allowlist blocks new filesystem opens, networking and child creation after setup. Use trusted interpreter and package paths. Confinement supplements a dedicated low-privilege offline environment. The main process still parses JSON. There is no repository-wide time budget.

Archive input is limited to 2 MiB, 1,000 records, 1 MiB per referenced UTF-8 file and 32 MiB total unique referenced file bytes. Message bodies, snippets, fixes, unknown tool names and arbitrary properties are discarded. Known tool names, limited numeric versions, declared levels, hashes, paths and line numbers remain confidential. Hashes can reveal predictable values. Never use credentials as identifiers. A supplied digest establishes byte equality only. No reporter authentication, quote validation or empirical impact verification occurs.

Use trusted private backup parents. Keep backups encrypted externally and restrict access to the operator. Interrupted copies can leave a private pending directory. Recovery refuses existing destinations. Verify the selected home before any migration.

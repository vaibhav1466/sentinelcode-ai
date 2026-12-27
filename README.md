# SentinelCode AI · local inventory and human review ledger

This release records repository metadata and human decisions. It has no AI runtime or vulnerability scanner. Read THREAT-MODEL.md before use.

## Local browser preview

From the repository root run `PYTHONPATH=src python3 preview/serve.py` and open [localhost:4173](http://localhost:4173/). This loopback-only demo uses generated sample data. Review changes live in your browser tab and reset on reload. The preview cannot open a private store or inventory your folders. Use the desktop app below for persistent reviews.

## Desktop review workspace

Try the Linux desktop with temporary sample data. Install from this trusted project directory in a dedicated Python 3.11+ virtual environment.

```sh
python3 -m pip install '.[gui]'
sentinelcode-gui --demo
```

![Desktop overview with synthetic project data](docs/desktop-overview.png)

In the demo, open **Dependency-review** from **Needs attention**. Its previous acceptance is visible beside the current inconclusive decision. Record a choice in the [review queue](docs/desktop-review.png), then check **Decision history**. Use **Files** to compare the two inventories. A normal exit deletes the demo, including demo exports.

Run `sentinelcode-gui` for the private store in `~/.sentinelcode`, or specify `--home /absolute/path/to/state` to use the same store as the CLI. A missing store is initialized on first use. Existing older schemas require a separate backup and CLI upgrade. The desktop uses the base metadata inventory. Structural indexing and the SARIF archive remain CLI operations.

1. Choose **New project**, select a frozen folder and confirm authorization. Registration and the first inventory commit together. All ignored and untracked files are included except entries named `.git`.
2. Add public requirement IDs, one per line. Keep evidence in the team's controlled register. Each requirement starts pending on every new snapshot. Previous snapshots remain read-only.
3. Use **Review queue** to record decisions. A rejected requirement requests changes. Pending and inconclusive items still need review. Only a nonempty set of accepted requirements satisfies the gate.
4. Choose **Export review** to save `review.html` and `review.json` together in a fresh private directory inside the store. These include the snapshot identity, file counts, requirement IDs and decision history. They omit source text, paths and OS user IDs. Treat the files as confidential. The database backup command excludes exported files.

### Check the human review gate from a script

Keep the snapshot number and manifest SHA-256 returned by `index` for the exact build under review. The desktop also shows the full digest when you click the shortened hash in **Inventory**.

```sh
sentinelcode gate "$PROJECT" "$SNAPSHOT_ID" --manifest "$MANIFEST_SHA256"
```

The command emits JSON and returns 0 only if the snapshot is the project's latest, its stored manifest equals the supplied digest, and every registered requirement has an accepted decision. At least one requirement must exist. A failed gate returns 3 with JSON on stdout. An unknown project or snapshot returns 1. Invalid arguments return 2. Treat any nonzero exit as a stop.

The command checks the ledger only. It does not rehash the working tree, verify a Git commit, evaluate imported records or prove software security. Keep the association between the build and the captured snapshot in your release records. The desktop is for one local operator. Team members can review the exported handoff offline.

## Run locally

Use Linux and Python 3.11+ from this package's trusted root, outside any tree being indexed. The base CLI has no third-party dependencies. For an installed command, use `python3 -m pip install .` in a dedicated virtual environment. The following example uses the source directly and an isolated sample.

```sh
example=$(mktemp -d)
mkdir "$example/tree"
printf 'sample\n' > "$example/tree/README.md"
sentinel_local() {
  PYTHONPATH=src python3 -m sentinelcode.cli --home "$example/state" "$@"
}
sentinel_local init
sentinel_local project create example "$example/tree" --authorized
sentinel_local index example --changed-files
sentinel_local manifest example 1
sentinel_local require example DOC1
sentinel_local review example DOC1 1 inconclusive
sentinel_local report example
sentinel_local doctor
```

Use the snapshot ID from index. Each index creates a new snapshot even if identical. Review accepts accepted, rejected or inconclusive and stores a fixed reason code. Link public requirement IDs to a separate controlled evidence register. Use status for the latest summary and project list for registered roots. Report includes all events. The default private state location is ~/.sentinelcode. Place --home before the command.

Index reads **all regular files including ignored and untracked files** except entries named .git. Only register an entire authorized, frozen tree. Use a dedicated export with neutral file names. No source body is saved. An optional --commit label does not attest that the tree matches Git. The SHA-256 manifest covers sorted path, byte length, digest and extension-derived language tuples encoded as compact ASCII JSON.

JSON goes to stdout on success. Execution failures return 1 with sanitized JSON on stderr, usage errors return 2 with argparse diagnostics and interrupted execution returns 130 during a transaction. Success only confirms command completion.

## Verification and records

Run `PYTHONPATH=src python3 -m unittest discover -s tests -v` or `sh tests/verify.sh` with pip, setuptools 68+ and wheel available locally. See PROJECT-STATUS.md, TEST-RESULTS.md, SECURITY.md and HANDOFF.md.

## Optional structural inventory

Install with `python3 -m pip install '.[structure]'` in a trusted environment. This adds native Tree-sitter grammars. The default metadata inventory remains dependency-free. For an existing v1 store, close writers, back it up and run `sentinelcode init` with the same home to upgrade to v3. Older binaries cannot open v3. Old snapshots remain inventory-only.

After the local example above, with the extra installed, try

```sh
printf 'class Sample: pass\n' > "$example/tree/sample.py"
printf '## Control DOC1\n' > "$example/tree/SECURITY-CONTROLS.md"
sentinel_local index example --structure
sentinel_local graph example 2
```

Use the actual returned snapshot number. Each node has a component hint and parsing status. Each edge includes a source, relation, label, optional one-based line and optional resolved file target. A null target is normal for annotations and unresolved imports. Framework signals represent package names or imports only. Use exact headings like `## Control DOC1` in SECURITY-CONTROLS.md for public control IDs. They never create or approve requirements.

Review the metadata policy in SECURITY.md before enabling this mode. See KNOWN-LIMITATIONS.md for file types and parsing limits.

## 0.3.0 · private archive and recovery

Linux structural mode additionally needs libseccomp.so.2 and memfd support. A worker failure aborts the snapshot. For an existing v2 store, use fresh destinations outside the repository and a trusted private parent directory. Stop writers first.

```sh
sentinelcode --home /private/state backup /private/pre-upgrade
sentinelcode --home /private/state init
sentinelcode --home /private/state doctor
sentinelcode --home /private/pre-upgrade restore /private/recovery
sentinelcode --home /private/recovery init
```

Backup and restore both copy the entire store, including all projects. Neither replaces existing state. Use --home to select the recovered directory. A v1 store needs a manual offline backup before init.

### Archive contract

Only a restricted SARIF 2.1.0 metadata profile is accepted. Supply JSON on stdin. Each run needs tool.driver.name and a results array. Each result needs ruleId, properties.fileSha256 containing the lowercase SHA-256 of the exact referenced bytes, and one locations entry with physicalLocation.artifactLocation.uri and physicalLocation.region.startLine. Optional endLine is inclusive. URI must be a plain relative path without escapes or parent components. The hash property is a SentinelCode convention. Ordinary SARIF exports without it will fail. Only supply records from an authorized workflow. Report metadata is untrusted.

```sh
sentinelcode reports import example 1 < approved-metadata.sarif
sentinelcode findings list example
sentinelcode findings show example 1
sentinelcode providers list
sentinelcode providers doctor
sentinelcode findings consult example 1
sentinelcode findings review example 1 inconclusive missing-evidence
sentinelcode findings history example 1
sentinelcode usage example
```

Replace the example snapshot and observation numbers with actual IDs. A record starts as imported. Review accepts the pairs pending-review/assigned, inconclusive/missing-evidence or conflicting-records, rejected/incorrect-record or duplicate or not-applicable, and source-supported/human-evidence-review. The subsequent ordered pairs are human-approved/manual-approval, remediation-proposed/change-requested and remediated/human-regression-review. All are human assertions for the latest snapshot. Keep supporting documentation in a separate controlled register. A new snapshot never inherits approvals.

The only provider is mock-v1. It checks whether requirements were registered, returns a fixed human-review action and cannot change a disposition. There are no API keys, model settings or network calls. Usage counts cache entries. Run `PYTHONPATH=src python3 benchmarks/records.py` for the synthetic receipt benchmark.

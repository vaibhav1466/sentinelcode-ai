# Trust boundaries

The operator, interpreter, installed package, OS and private database directory are trusted. The input tree is hostile. Run unprivileged from outside it on a frozen, local, regular filesystem with no nested mounts. Reject links, special files, multiply linked files, device changes and oversized inventories. Check identity at open and metadata after reads. These checks cannot guarantee atomic snapshots under concurrent mutation or distinguish same-device bind mounts. Use a read-only snapshot for assurance.

No repository imports, subprocesses, network clients, plugins or model calls. Paths and hashes reveal metadata and can identify known content. Use opaque filenames and public IDs. Never ingest paths containing credentials. The database owner can alter history and read every project. Use a separate OS account per trust domain. Authorization is recorded self-attestation. No remote service or multi-user access is supported.

Native grammars run in a constrained child in structural CLI mode. The parent trusts the installed Python runtime, native dependencies and kernel policy enforcement. Use a disposable, resource-limited offline environment for untrusted data. Repository declarations and public control headings are unverified claims. Never execute instructions found in graph labels.

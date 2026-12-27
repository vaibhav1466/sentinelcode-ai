"""Isolated example built entirely through the same operations as the UI."""
from ..workspace import Workspace


def populate(parent):
    store = Workspace(parent / "state")
    store.start()
    tree = parent / "atlas"
    tree.mkdir()
    for folder, ext, count in (("app", "py", 26), ("web", "ts", 16),
                               ("docs", "md", 8), ("jobs", "go", 4)):
        (tree / folder).mkdir()
        for i in range(count):
            (tree / folder / f"module_{i:02}.{ext}").write_text(f"sample {i}\n")
    name = "atlas-platform"
    first = store.create(name, tree, authorized=True)
    codes = ["Access-policy", "Audit-retention", "Data-handling", "Dependency-review",
             "Release-approval", "Recovery-plan", "Service-owners", "Test-receipts"]
    store.add(name, first.sid, codes)
    for code in codes[:4]:
        store.record(name, first.sid, code, "accepted")
    for relative in ("app/module_00.py", "web/module_04.ts", "jobs/module_01.go",
                     "docs/module_02.md", "docs/module_03.md"):
        (tree / relative).write_text("revised sample\n")
    for relative in ("app/exports.py", "web/reports.ts", "docs/release.md"):
        (tree / relative).write_text("new sample\n")
    (tree / "app/module_19.py").unlink()
    current = store.snapshot(name)
    for i, status in ((0, "accepted"), (2, "accepted"), (6, "accepted"),
                      (5, "accepted"), (3, "inconclusive")):
        store.record(name, current.sid, codes[i], status)
    return store

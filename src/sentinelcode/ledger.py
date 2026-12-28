"""Project registry, snapshot indexing and audit trail commands.

Every state change appends an event row through ``audit`` so the local ledger
keeps a reviewable history of registrations, scans and human decisions.
"""
import os
import re
from collections import Counter
from pathlib import Path

from .database import audit
from .graph import Builder, export
from .inventory import collect, identity, open_root

REASONS = {"accepted": "evidence-confirmed", "rejected": "evidence-conflicts",
           "inconclusive": "evidence-missing"}
IDENTIFIER = re.compile("[a-zA-Z][a-zA-Z0-9_-]{0,63}")


def project_by_name(db, name):
    project = db.execute("SELECT * FROM project WHERE name=?", (name,)).fetchone()
    if not project:
        raise LookupError
    return project


def register(db, home, name, path):
    if not IDENTIFIER.fullmatch(name) or ".." in path.parts:
        raise ValueError
    root = path.absolute()
    # The state directory must live outside the scanned tree (and vice versa),
    # otherwise indexing would observe the ledger itself.
    if home.is_relative_to(root) or root.is_relative_to(home):
        raise ValueError
    for row in db.execute("SELECT root FROM project"):
        other = Path(row["root"])
        if root.is_relative_to(other) or other.is_relative_to(root):
            raise ValueError
    fd = open_root(root)
    try:
        device, inode = identity(os.fstat(fd))
    finally:
        os.close(fd)
    db.execute("INSERT INTO project VALUES(?,?,?,?)", (name, str(root), device, inode))
    audit(db, name, "authorized")
    return {"registered": name, "root": str(root)}


def rows(db, sql, *args):
    return [dict(row) for row in db.execute(sql, args)]


def latest(db, name):
    return db.execute("SELECT * FROM snapshot WHERE project=? ORDER BY id DESC LIMIT 1",
                      (name,)).fetchone()


def require(db, name, code):
    if not IDENTIFIER.fullmatch(code):
        raise ValueError
    db.execute("INSERT INTO requirement VALUES(?,?)", (name, code))
    audit(db, name, "required", code=code)
    return {"added": code}


def decide(db, name, code, snapshot, status):
    current = latest(db, name)
    if not current or current["id"] != snapshot or status not in REASONS:
        raise ValueError
    event = audit(db, name, "reviewed", snapshot, code)
    db.execute("INSERT INTO decision VALUES(?,?,?)", (event, status, REASONS[status]))
    return {"event": event, "decision": status}


def index(db, project, commit, details, structured):
    name = project["name"]
    previous = latest(db, name)
    old = {} if not previous else dict(db.execute(
        "SELECT path,digest FROM file WHERE snapshot=?", (previous["id"],)))
    graph = Builder(db, name) if structured else None
    files, digest = collect(project, graph)
    # Diff against the previous manifest before inserting the new snapshot;
    # ``old`` is drained as paths are matched so leftovers are deletions.
    changes = {"added": [], "modified": [], "deleted": []}
    for f in files:
        prior = old.pop(f.path, None)
        if prior != f.digest:
            changes["added" if prior is None else "modified"].append(f.path)
    changes["deleted"] = sorted(old)
    sid = db.execute("INSERT INTO snapshot(project,manifest,declared_commit) VALUES(?,?,?)",
                     (name, digest, commit)).lastrowid
    db.executemany("INSERT INTO content VALUES(?,?,?) ON CONFLICT DO NOTHING",
                   ((name, f.digest, f.size) for f in files))
    db.executemany("INSERT INTO file VALUES(?,?,?,?,?)",
                   ((name, sid, f.path, f.digest, f.language) for f in files))
    summary = graph.save(sid) if graph else None
    audit(db, name, "structured" if graph else "indexed", sid)
    return {"structure": summary, "snapshot": sid, "manifest": digest, "declared_commit": commit,
            "files": len(files), "languages": dict(Counter(f.language for f in files)),
            "changes": changes if details else {k: len(v) for k, v in changes.items()}}


def report(db, name):
    # Requirements default to pending; only decisions attached to the latest
    # snapshot count toward the current status.
    current = latest(db, name)
    sid = current["id"] if current else None
    history = rows(db, """SELECT e.*,d.status,d.reason FROM event e
                       LEFT JOIN decision d ON d.event=e.id WHERE project=? ORDER BY e.id""", name)
    requirements = {r[0]: "pending" for r in db.execute(
        "SELECT code FROM requirement WHERE project=? ORDER BY code", (name,))}
    for event in history:
        if event["snapshot"] == sid and event["status"]:
            requirements[event["code"]] = event["status"]
    return {"project": name, "current": dict(current) if current else None,
            "requirements": requirements, "counts": dict(Counter(requirements.values())),
            "history": history, "scope": "Human decisions only. No automated security verdict."}


def execute(db, home, args):
    cmd = args.command
    if cmd == "init":
        return {"schema": 3}
    if cmd == "providers":
        from .review import Offline
        if args.operation == "doctor":
            return Offline().respond(b'{"requirements":0}')
        return [Offline.name]
    if cmd == "doctor":
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or db.execute(
                "PRAGMA foreign_key_check").fetchone():
            raise ValueError
        return {"database": "ok"}
    if cmd == "project":
        if args.operation == "list":
            return rows(db, "SELECT name,root FROM project ORDER BY name")
        return register(db, home, args.name, args.path)
    name = args.name
    project = project_by_name(db, name)
    if cmd == "reports":
        from .archive import ingest
        return ingest(db, project, args.snapshot, args.raw)
    if cmd in ("findings", "usage"):
        from .review import execute as review
        return review(db, args)
    if cmd == "index":
        return index(db, project, args.commit, args.changed_files, args.structure)
    if cmd == "graph":
        return export(db, name, args.snapshot)
    if cmd == "require":
        return require(db, name, args.code)
    if cmd == "review":
        return decide(db, name, args.code, args.snapshot, args.status)
    if cmd == "manifest":
        data = rows(db, "SELECT * FROM snapshot WHERE project=? AND id=?", name, args.snapshot)
        if not data:
            raise LookupError
        return {"snapshot": data[0], "files": rows(db, """
            SELECT path,digest,bytes,language FROM file JOIN content USING(project,digest)
            WHERE project=? AND snapshot=? ORDER BY path""", name, args.snapshot)}
    result = report(db, name)
    if cmd == "status":
        del result["history"]
    return result

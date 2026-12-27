"""Snapshot-scoped views for the desktop. No Qt imports or shared connections."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from . import ledger
from .database import session


@dataclass
class View:
    projects: list[str]
    name: str | None
    snapshots: list[dict]
    snapshot: dict | None
    previous: int | None
    requirements: dict[str, str]
    prior: dict[str, str]
    languages: dict[str, int]
    changes: dict[str, int]
    history: list[dict]

    @property
    def sid(self):
        return self.snapshot["id"] if self.snapshot else None

    @property
    def historical(self):
        return bool(self.snapshots and self.sid != self.snapshots[0]["id"])

    @property
    def counts(self):
        return Counter(self.requirements.values())

    @property
    def all_accepted(self):
        return bool(self.snapshot and self.requirements and
                    all(v == "accepted" for v in self.requirements.values()))

    @property
    def gate(self):
        if not self.snapshot:
            return "No snapshot"
        if not self.requirements:
            return "No requirements"
        if self.counts["rejected"]:
            return "Changes requested"
        if not self.all_accepted:
            return "Needs review"
        return "All accepted"


def _decisions(db, name, sid):
    # Replay only this snapshot. Never copy a previous decision into a new one.
    return dict(db.execute("""
        SELECT e.code, d.status FROM event e JOIN decision d ON d.event=e.id
        WHERE e.project=? AND e.snapshot=? ORDER BY e.id
    """, (name, sid)))


def _requirements(db, name, next_id):
    if next_id is None:
        return [r[0] for r in db.execute(
            "SELECT code FROM requirement WHERE project=? ORDER BY code", (name,))]
    # Registration is project-wide. Freeze old snapshots at the next inventory event.
    # Event IDs disambiguate many writes within a single second.
    return [r[0] for r in db.execute("""
        SELECT code FROM requirement WHERE project=? AND code NOT IN (
            SELECT code FROM event WHERE project=? AND code IS NOT NULL
            AND action='required' AND id >= (
                SELECT min(id) FROM event WHERE project=? AND snapshot=?
                AND action IN ('indexed','structured')
            )
        ) ORDER BY code
    """, (name, name, name, next_id))]


# Both sides are scoped to snapshots of the same project, including deleted files.
FILES = """
WITH files AS (
    SELECT f.path, f.language, c.bytes AS size, o.bytes AS old_size,
        CASE WHEN p.path IS NULL THEN 'Added'
             WHEN f.digest=p.digest THEN 'Unchanged' ELSE 'Modified' END AS change
    FROM file f JOIN content c ON c.project=f.project AND c.digest=f.digest
    LEFT JOIN file p ON p.project=f.project AND p.snapshot=:previous AND p.path=f.path
    LEFT JOIN content o ON o.project=p.project AND o.digest=p.digest
    WHERE f.project=:name AND f.snapshot=:sid
    UNION ALL
    SELECT p.path, p.language, NULL, o.bytes, 'Deleted'
    FROM file p JOIN content o ON o.project=p.project AND o.digest=p.digest
    WHERE p.project=:name AND p.snapshot=:previous AND NOT EXISTS (
        SELECT 1 FROM file f WHERE f.project=p.project AND f.snapshot=:sid AND f.path=p.path
    )
)
"""


def _file_args(view):
    return dict(name=view.name, sid=view.sid, previous=view.previous)


def read_view(db, name=None, sid=None):
    projects = [r[0] for r in db.execute("SELECT name FROM project ORDER BY name")]
    if name is None:
        name = projects[0] if projects else None
    if name is not None and name not in projects:
        raise LookupError
    snapshots = ledger.rows(db, """
        SELECT id, created, manifest FROM snapshot WHERE project=? ORDER BY id DESC
    """, name)
    if sid is not None and not any(s["id"] == sid for s in snapshots):
        raise LookupError
    pos = next((i for i, s in enumerate(snapshots) if s["id"] == sid), 0)
    current = snapshots[pos] if snapshots else None
    previous = snapshots[pos + 1]["id"] if pos + 1 < len(snapshots) else None
    next_id = snapshots[pos - 1]["id"] if pos else None
    view = View(projects, name, snapshots, current, previous, {}, {}, {}, {}, [])
    decisions = _decisions(db, name, view.sid)
    view.requirements = {code: decisions.get(code, "pending")
                         for code in _requirements(db, name, next_id)}
    if not current:
        return view
    if previous:
        view.prior = _decisions(db, name, previous)
    view.languages = dict(db.execute("""
        SELECT language, count(*) FROM file WHERE project=? AND snapshot=?
        GROUP BY language ORDER BY count(*) DESC, language
    """, (name, view.sid)))
    view.changes = dict(db.execute(
        FILES + "SELECT change, count(*) FROM files GROUP BY change", _file_args(view)))
    view.history = ledger.rows(db, """
        SELECT e.id, e.created, e.code, d.status, d.reason
        FROM event e JOIN decision d ON d.event=e.id
        WHERE e.project=? AND e.snapshot=? ORDER BY e.id DESC
    """, name, view.sid)
    return view


def check_gate(db, name, sid, manifest):
    """Check a supplied snapshot identity without reading the live working tree."""
    view = read_view(db, name, sid)
    matches = view.snapshot["manifest"] == manifest
    return {"project": name, "snapshot": sid, "latest": not view.historical,
            "manifest_matches": matches, "counts": dict(view.counts),
            "requirements": view.gate,
            "outstanding": [c for c, s in view.requirements.items() if s != "accepted"],
            "passed": matches and not view.historical and view.all_accepted,
            "scope": "Human requirement decisions only. No live tree or automated security checks."}


class Workspace:
    """A short transaction per operation. Safe to call from a background worker."""

    def __init__(self, home):
        self.home = Path(home).expanduser().resolve()

    def start(self):
        # Only bootstrap a missing store. Existing stores require explicit CLI migration.
        with session(self.home, init=not (self.home / "ledger.sqlite").exists()) as db:
            return read_view(db)

    def load(self, name, sid=None):
        with session(self.home) as db:
            return read_view(db, name, sid)

    def create(self, name, path, *, authorized):
        if authorized is not True or not Path(path).is_absolute():
            raise ValueError
        with session(self.home, write=True) as db:
            ledger.register(db, self.home, name, Path(path))
            ledger.index(db, ledger.project_by_name(db, name), None, False, False)
            return read_view(db, name)

    def snapshot(self, name):
        with session(self.home, write=True) as db:
            ledger.index(db, ledger.project_by_name(db, name), None, False, False)
            return read_view(db, name)

    def add(self, name, sid, codes):
        if not codes:
            raise ValueError
        with session(self.home, write=True) as db:
            project = ledger.project_by_name(db, name)
            current = ledger.latest(db, project["name"])
            if sid != (current["id"] if current else None):
                raise ValueError
            for code in codes:
                ledger.require(db, name, code)
            return read_view(db, name)

    def record(self, name, sid, code, status):
        with session(self.home, write=True) as db:
            ledger.decide(db, name, code, sid, status)
            return read_view(db, name, sid)

    def files(self, view, mode="Changes", search="", offset=0, limit=100):
        if mode not in ("Changes", "Current files", "Added", "Modified", "Deleted"):
            raise ValueError
        if not view.sid or not 1 <= limit <= 500 or offset < 0:
            raise ValueError
        params = _file_args(view) | dict(mode=mode, search=search, limit=limit + 1, offset=offset)
        with session(self.home) as db:
            result = db.execute(FILES + """
                SELECT * FROM files WHERE instr(lower(path),lower(:search)) > 0 AND (
                    (:mode='Changes' AND change!='Unchanged') OR
                    (:mode='Current files' AND change!='Deleted') OR change=:mode
                ) ORDER BY path LIMIT :limit OFFSET :offset
            """, params).fetchall()
            return [dict(row) for row in result[:limit]], len(result) > limit

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from sentinelcode import handoff, ledger
from sentinelcode.cli import main
from sentinelcode.database import session
from sentinelcode.workspace import Workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.tree = self.base / "tree"
        self.tree.mkdir()
        self.store = Workspace(self.base / "private")
        self.assertEqual(self.store.start().gate, "No snapshot")

    def create(self):
        return self.store.create("alpha", self.tree, authorized=True)

    def test_authorized_atomic_registration(self):
        with self.assertRaises(ValueError):
            self.store.create("alpha", self.tree, authorized=False)
        with self.assertRaises(ValueError):
            self.store.create("not an ID", self.tree, authorized=True)
        (self.tree / "link").symlink_to(self.base)
        with self.assertRaises(ValueError):
            self.create()
        self.assertEqual(self.store.start().projects, [])

    def test_no_implicit_upgrade(self):
        with session(self.store.home) as db:
            db.execute("PRAGMA user_version=2")
        with self.assertRaises(ValueError):
            self.store.start()
        with session(self.store.home, legacy=True) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)

    def test_gate_and_cli_parity(self):
        view = self.create()
        sid = view.sid
        self.assertEqual(view.gate, "No requirements")
        self.assertEqual(self.store.add("alpha", sid, ["A", "B"]).gate, "Needs review")
        for code, status, gate in [("A", "accepted", "Needs review"),
                                   ("B", "inconclusive", "Needs review"),
                                   ("B", "rejected", "Changes requested"),
                                   ("B", "accepted", "All accepted")]:
            view = self.store.record("alpha", sid, code, status)
            self.assertEqual(view.gate, gate)
        with session(self.store.home) as db:
            report = ledger.report(db, "alpha")
            self.assertEqual(report["counts"], view.counts)
            self.assertEqual(report["requirements"], view.requirements)
        self.assertEqual(len(view.history), 4)
        self.assertEqual(view.history[0]["reason"], "evidence-confirmed")

    def test_gate_exit_codes_and_snapshot_binding(self):
        view = self.create()

        def gate(expected, digest=view.snapshot["manifest"]):
            output = io.StringIO()
            with redirect_stdout(output):
                result = main(["--home", str(self.store.home), "gate", "alpha",
                               str(view.sid), "--manifest", digest])
            self.assertEqual(result, expected)
            data = json.loads(output.getvalue())
            self.assertEqual(data["passed"], expected == 0)
            return data

        gate(3)
        self.store.add("alpha", view.sid, ["A"])
        self.assertEqual(gate(3)["outstanding"], ["A"])
        self.store.record("alpha", view.sid, "A", "accepted")
        gate(0)
        self.assertFalse(gate(3, "0" * 64)["manifest_matches"])
        replacement = self.store.snapshot("alpha")
        self.assertEqual(view.snapshot["manifest"], replacement.snapshot["manifest"])
        self.assertFalse(gate(3)["latest"])

    def test_historical_snapshot_and_interleaved_projects(self):
        first = self.create()
        self.store.add("alpha", first.sid, ["R1"])
        self.store.record("alpha", first.sid, "R1", "accepted")
        tree = self.base / "other"
        tree.mkdir()
        other = self.store.create("beta", tree, authorized=True)
        current = self.store.snapshot("alpha")
        self.assertEqual(current.previous, first.sid)
        self.assertEqual(current.prior, {"R1": "accepted"})
        self.assertEqual(current.requirements, {"R1": "pending"})
        self.store.add("alpha", current.sid, ["R2"])
        old = self.store.load("alpha", first.sid)
        self.assertTrue(old.historical)
        self.assertEqual(old.requirements, {"R1": "accepted"})
        self.assertEqual(old.gate, "All accepted")
        for sid in (first.sid, other.sid):
            with self.assertRaises(ValueError):
                self.store.record("alpha", sid, "R1", "rejected")
            with self.assertRaises(ValueError):
                self.store.add("alpha", sid, ["Stale"])
        with self.assertRaises(LookupError):
            self.store.load("alpha", other.sid)
        with self.assertRaises(LookupError):
            handoff.export(self.store, "alpha", other.sid)
        self.assertEqual(self.store.load("beta").requirements, {})

    def test_batch_is_atomic(self):
        sid = self.create().sid
        for codes, exception in [(["A", "invalid text"], ValueError),
                                 (["A", "A"], sqlite3.IntegrityError)]:
            with self.assertRaises(exception):
                self.store.add("alpha", sid, codes)
            self.assertEqual(self.store.load("alpha").requirements, {})

    def test_deltas_filter_paging_and_immutable_baseline(self):
        for name in ("remove.txt", "keep.txt", "edit.py"):
            (self.tree / name).write_text("abc")
        first = self.create()
        (self.tree / "remove.txt").unlink()
        (self.tree / "edit.py").write_text("def")
        (self.tree / "new%.js").touch()
        now = self.store.snapshot("alpha")
        self.assertEqual(now.changes, dict(Added=1, Modified=1, Deleted=1, Unchanged=1))
        self.assertEqual(now.languages, {"Python": 1, "Other": 1, "JavaScript": 1})
        a, more = self.store.files(now, limit=2)
        self.assertTrue(more)
        b, more = self.store.files(now, offset=2, limit=2)
        self.assertFalse(more)
        self.assertEqual([e["change"] for e in a + b], ["Modified", "Added", "Deleted"])
        self.assertIsNone(b[0]["size"])
        self.assertEqual(len(self.store.files(now, "Current files")[0]), 3)
        self.assertEqual(self.store.files(now, search="%")[0][0]["size"], 0)
        self.assertEqual(self.store.files(now, "Deleted")[0][0]["old_size"], 3)
        self.assertEqual(len(self.store.files(first)[0]), 3)

    def test_minimal_handoff(self):
        (self.tree / "sensitive_path.md").write_text("source text marker")
        sid = self.create().sid
        self.store.add("alpha", sid, ["DOC"])
        view = self.store.record("alpha", sid, "DOC", "accepted")
        dest = handoff.export(self.store, "alpha", sid)
        self.assertNotEqual(dest, handoff.export(self.store, "alpha", sid))
        self.assertEqual(dest.parent, self.store.home)
        self.assertEqual(dest.stat().st_mode & 0o077, 0)
        for path in (dest / "review.html", dest / "review.json"):
            text = path.read_text()
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            self.assertIn(view.snapshot["manifest"], text)
            for private in (str(self.tree), "sensitive_path.md", "source text marker", '"actor"'):
                self.assertNotIn(private, text)
        data = json.loads((dest / "review.json").read_text())
        self.assertEqual(data["gate"], "All accepted")
        self.assertEqual(data["decisions_newest_first"], view.history)

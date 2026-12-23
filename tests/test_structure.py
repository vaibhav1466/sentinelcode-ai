import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sentinelcode import structure, graph, ledger
from sentinelcode.database import SCHEMA, session

installed = importlib.util.find_spec("tree_sitter") is not None


class Structure(unittest.TestCase):
    def test_manifests(self):
        for kind, data, expected in [
            ("requirements.txt", b"flask>=2", "Flask"),
            ("pyproject.toml", b'[project]\ndependencies=["fastapi"]', "FastAPI"),
            ("package.json", b'{"dependencies":{"next":"*"}}', "Next.js"),
            ("composer.json", b'{"require":{"laravel/framework":"*"}}', "Laravel")
        ]:
            with self.subTest(kind=kind):
                status, facts = structure.extract(kind, data)
                self.assertEqual(status, "parsed")
                self.assertIn(("framework-signal", expected, None), facts)
        self.assertEqual(structure.extract("package.json", b"{")[1], [])

    @unittest.skipUnless(installed, "needs structure extra")
    def test_languages(self):
        for kind, data, target in [
            ("python", b"from .utils import y\nclass A: pass\ndef f(): pass", ".utils"),
            ("javascript", b"const y=require('./utils'); class A {} const f=()=>3;", "./utils"),
            ("typescript", b"import y from './utils'; class A {} function f():void{}", "./utils"),
            ("tsx", b"import y from './utils'; class A {} const f=()=> <div/>;", "./utils"),
            ("php", b"<?php use Foo\\Bar; class A {} function f(){}", "Foo\\Bar")
        ]:
            with self.subTest(kind=kind):
                status, facts = structure.extract(kind, data)
                self.assertEqual(status, "parsed")
                pairs = {(tag, label) for tag, label, _ in facts}
                self.assertTrue({("class", "A"), ("function", "f"), ("imports", target)} <= pairs)

    def test_migrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            db = sqlite3.connect(home / "ledger.sqlite")
            db.executescript(SCHEMA)
            db.execute("INSERT INTO project VALUES('old','/example',1,2)")
            db.commit()
            db.close()
            with session(home, init=True) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
                self.assertEqual(db.execute("SELECT name FROM project").fetchone()[0], "old")
                self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())

    @unittest.skipUnless(installed, "needs structure extra")
    def test_snapshot_graph(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "state"
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "services").mkdir()
            for path, data in {
                "app.py": b"import util\n# private-note",
                "util.py": b"x=1", "bad.ts": b"class {", "unknown.bin": b"\xff",
                "big.php": b"x" * (structure.MAX_SOURCE + 1),
                "SECURITY-CONTROLS.md": b"## Control SEC-1\nprivate-note",
                "a.yaml": b"private-note",
                "services/Bar.php": b"<?php namespace Foo; class Bar {}",
                "app.php": b"<?php use Foo\\Bar;",
                "app.ts": b"import data from './data';",
                "data.ts": b"export default 1;",

            }.items():
                (root / path).write_bytes(data)
            with session(home, init=True) as db:
                ledger.register(db, home, "p", root)
            def collect(db):
                return ledger.execute(db, home, SimpleNamespace(command="index", name="p",
                    commit=None, changed_files=False, structure=True))
            with session(home, write=True) as db:
                result = collect(db)
                self.assertEqual(result["structure"]["statuses"], {"parsed": 7,
                    "invalid-or-unsupported": 1, "unsupported": 1, "classified": 1, "size-limit": 1})
            (root / "util.py").unlink()
            with session(home, write=True) as db, patch.object(graph.isolation, "extract",
                                                               side_effect=AssertionError):
                self.assertEqual(collect(db)["structure"]["cache_hits"], 7)
                old = graph.export(db, "p", 1)
                self.assertIn("SEC-1", str(old))
                self.assertIn("util.py", [edge["target"] for edge in old["edges"]])
                targets = {e["target"] for e in graph.export(db, "p", 2)["edges"] if e["target"]}
                self.assertEqual(targets, {"services/Bar.php", "data.ts"})
                self.assertIn("services", {node["component"] for node in old["nodes"]})
                with self.assertRaises(LookupError):
                    graph.export(db, "other", 1)
            with self.assertRaises(ValueError), patch.object(graph, "MAX_EDGES", 0):
                with session(home, write=True) as db:
                    collect(db)
            with session(home) as db:
                self.assertEqual(ledger.latest(db, "p")["id"], 2)
            self.assertNotIn(b"private-note", (home / "ledger.sqlite").read_bytes())

import hashlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from sentinelcode.cli import main, parser
from sentinelcode.database import session


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.repo = self.base / "tree"
        self.repo.mkdir()
        self.home = self.base / "store"
        self.call("init")
        self.call("project", "create", "alpha", self.repo, "--authorized")

    def call(self, *args, rc=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = main(["--home", str(self.home), *map(str, args)])
        self.assertEqual(result, rc, err.getvalue())
        return json.loads(err.getvalue() if rc else out.getvalue())

    def test_authorization(self):
        for flags in [[], ["--auth"]]:
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                parser().parse_args(["project", "create", "x", "tree", *flags])
        self.call("project", "create", "x", self.base, "--authorized", rc=1)
        self.call("project", "create", "x", self.repo, "--authorized", rc=1)
        self.assertEqual(len(self.call("project", "list")), 1)

    def test_scope_alias(self):
        other = self.base / "other"
        other.mkdir()
        alias = self.base / "alias"
        alias.symlink_to(other)
        self.call("project", "create", "beta", alias, "--authorized", rc=1)
        self.call("project", "create", "beta", alias / "..", "--authorized", rc=1)

    def test_inventory(self):
        marker = b"private body never persisted"
        path = self.repo / "module.py"
        path.write_bytes(marker)
        (self.repo / ".git").mkdir()
        (self.repo / ".git" / "config").write_bytes(marker)
        result = self.call("index", "alpha", "--commit", "a" * 40)
        self.assertEqual(result["languages"], {"Python": 1})
        record = self.call("manifest", "alpha", result["snapshot"])["files"][0]
        self.assertEqual(record["digest"], hashlib.sha256(marker).hexdigest())
        self.assertEqual(path.read_bytes(), marker)
        self.assertNotIn(marker, (self.home / "ledger.sqlite").read_bytes())
        self.assertEqual(self.call("index", "alpha")["manifest"], result["manifest"])
        path.write_bytes(b"changed")
        (self.repo / "app.ts").touch()
        self.assertEqual(self.call("index", "alpha", "--changed-files")["changes"],
                         dict(added=["app.ts"], modified=["module.py"], deleted=[]))
        path.unlink()
        self.assertEqual(self.call("index", "alpha")["changes"]["deleted"], 1)

    def test_history(self):
        self.call("require", "alpha", "SR1")
        sid = self.call("index", "alpha")["snapshot"]
        self.call("review", "alpha", "unknown", sid, "accepted", rc=1)
        for status in ("inconclusive", "rejected", "accepted"):
            self.call("review", "alpha", "SR1", sid, status)
        self.assertEqual(self.call("status", "alpha")["counts"], {"accepted": 1})
        self.call("index", "alpha")
        self.call("review", "alpha", "SR1", sid, "accepted", rc=1)
        result = self.call("report", "alpha")
        self.assertEqual(result["counts"], {"pending": 1})
        self.assertEqual(len(result["history"]), 7)

    def test_isolation(self):
        other = self.base / "other"
        other.mkdir()
        self.call("project", "create", "beta", other, "--authorized")
        sid = self.call("index", "alpha")["snapshot"]
        self.call("manifest", "beta", sid, rc=1)
        self.assertIsNone(self.call("status", "beta")["current"])

    def test_unsupported_inputs(self):
        entry = self.repo / "item"
        entry.symlink_to(self.home)
        self.call("index", "alpha", rc=1)
        entry.unlink()
        os.mkfifo(entry)
        self.call("index", "alpha", rc=1)
        entry.unlink()
        entry.touch()
        os.link(entry, self.repo / "other")
        self.call("index", "alpha", rc=1)
        self.assertIsNone(self.call("status", "alpha")["current"])

    def test_resource_limits(self):
        (self.repo / "a").write_text("xx")
        for limit in ("MAX_BYTES", "MAX_ENTRIES", "MAX_FILE"):
            with patch("sentinelcode.inventory." + limit, 0):
                self.call("index", "alpha", rc=1)

    def test_replaced_root(self):
        self.repo.rename(self.base / "old")
        self.repo.mkdir()
        self.call("index", "alpha", rc=1)

    def test_transaction(self):
        with patch("sentinelcode.ledger.audit", side_effect=sqlite3.Error):
            self.call("index", "alpha", rc=1)
        self.assertIsNone(self.call("status", "alpha")["current"])

    def test_private_storage(self):
        self.call("init")
        self.call("doctor")
        self.home.chmod(0o755)
        self.call("doctor", rc=1)
        self.home.chmod(0o700)
        with session(self.home) as db:
            db.execute("PRAGMA user_version=99")
        self.call("init", rc=1)

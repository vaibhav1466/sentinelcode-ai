"""Verified copies to fresh private state directories only."""
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .database import session


def verify(db):
    if [r[0] for r in db.execute("PRAGMA integrity_check")] != ["ok"]:
        raise ValueError
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError


def copy_store(home, destination):
    # Destination must be a fresh, non-symlinked directory outside the current
    # state directory and outside every registered project tree.
    dest = destination.absolute()
    if dest.resolve() != dest or dest.is_relative_to(home):
        raise ValueError
    with session(home, legacy=True) as source:
        for (root,) in source.execute("SELECT root FROM project"):
            if dest.is_relative_to(Path(root)):
                raise ValueError
        verify(source)
        dest.mkdir(mode=0o700)
        partial = dest / "pending.sqlite"
        try:
            with closing(sqlite3.connect(partial)) as target:
                source.backup(target)
                verify(target)
                if any(a != b for a, b in zip(source.iterdump(), target.iterdump(), strict=True)):
                    raise ValueError
            os.link(partial, dest / "ledger.sqlite")
        finally:
            partial.unlink(missing_ok=True)
    return {"verified": True}

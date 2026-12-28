"""SQLite ledger schema and guarded connection management.

Only metadata is persisted here (paths, digests, decisions, audit events);
repository source text is never stored in the database. Every connection goes
through ``session`` so directory permissions, ownership and schema version are
checked before any query runs.
"""
import os
import sqlite3
from contextlib import contextmanager

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE project(
 name TEXT PRIMARY KEY, root TEXT UNIQUE NOT NULL, device INTEGER NOT NULL,
 inode INTEGER NOT NULL, UNIQUE(device,inode));
CREATE TABLE snapshot(
 id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES project(name),
 manifest TEXT NOT NULL, declared_commit TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(project,id));
CREATE TABLE content(
 project TEXT NOT NULL REFERENCES project(name), digest TEXT NOT NULL,
 bytes INTEGER NOT NULL, PRIMARY KEY(project,digest));
CREATE TABLE file(
 project TEXT NOT NULL, snapshot INTEGER NOT NULL, path TEXT NOT NULL,
 digest TEXT NOT NULL, language TEXT NOT NULL, PRIMARY KEY(snapshot,path),
 FOREIGN KEY(project,snapshot) REFERENCES snapshot(project,id),
 FOREIGN KEY(project,digest) REFERENCES content(project,digest));
CREATE TABLE requirement(
 project TEXT NOT NULL REFERENCES project(name), code TEXT NOT NULL,
 PRIMARY KEY(project,code));
CREATE TABLE event(
 id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES project(name),
 action TEXT NOT NULL, snapshot INTEGER, code TEXT, actor INTEGER NOT NULL,
 created TEXT DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project,snapshot) REFERENCES snapshot(project,id),
 FOREIGN KEY(project,code) REFERENCES requirement(project,code));
CREATE TABLE decision(
 event INTEGER PRIMARY KEY REFERENCES event(id),
 status TEXT NOT NULL CHECK(status IN ('accepted','rejected','inconclusive')),
 reason TEXT NOT NULL);
PRAGMA user_version=1;
COMMIT;
"""


@contextmanager
def session(home, init=False, write=False, legacy=False):
    if init:
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Private state directory: owned by the caller, no group/other permissions,
    # and never a symlink, so the ledger cannot be redirected by another user.
    meta = home.lstat()
    if not home.is_dir() or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
        raise PermissionError
    path = home / "ledger.sqlite"
    if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1)):
        raise PermissionError
    mode = "rwc" if init else "rw"
    db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        # Schema versions are applied in order: base ledger -> graph -> records.
        # Older read-only callers can still open v2 databases via legacy=True.
        if init and version == 0:
            db.executescript(SCHEMA)
            version = 1
        if init and version == 1:
            from .graph import MIGRATION
            db.executescript(MIGRATION)
            version = 2
        if init and version == 2:
            from .records import MIGRATION
            db.executescript(MIGRATION)
        elif version != 3 and not (legacy and version == 2):
            raise ValueError
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    finally:
        db.close()


def audit(db, name, action, snapshot=None, code=None):
    return db.execute(
        "INSERT INTO event(project,action,snapshot,code,actor) VALUES(?,?,?,?,?)",
        (name, action, snapshot, code, os.getuid())
    ).lastrowid

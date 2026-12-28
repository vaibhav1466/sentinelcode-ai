"""Archive a bounded subset of SARIF metadata, never scanner messages."""
import hashlib
import json
import os
import re
import stat
from pathlib import PurePosixPath

from .database import audit
from .inventory import hash_file, identity, open_root

MAX_REPORT = 2 * 1024**2
MAX_DOCUMENT = 1024**2
TOOLS = {"semgrep", "codeql", "bandit", "gitleaks", "trivy", "osv-scanner"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


# Reject duplicate JSON keys and NaN/Infinity constants: both would let two
# different encodings of the same report hash to the same observation.
def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def reject(value):
    raise ValueError


def parse(raw):
    if len(raw) > MAX_REPORT:
        raise ValueError
    try:
        doc = json.loads(raw.decode("utf8"), object_pairs_hook=unique, parse_constant=reject)
        if doc["version"] != "2.1.0" or not isinstance(doc["runs"], list) or not doc["runs"]:
            raise ValueError
        records = []
        for run in doc["runs"]:
            driver = run["tool"]["driver"]
            name = driver["name"].lower()
            if not name or not isinstance(run["results"], list):
                raise ValueError
            tool = name if name in TOOLS else "other"
            version = driver.get("semanticVersion", driver.get("version", ""))
            if not re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", version):
                version = None
            for item in run["results"]:
                if len(records) >= 1000:
                    raise ValueError
                rule = item["ruleId"]
                if not isinstance(rule, str) or not 1 <= len(rule) <= 256:
                    raise ValueError
                level = item.get("level", "unspecified")
                if level not in ("none", "note", "warning", "error", "unspecified"):
                    raise ValueError
                locations = item["locations"]
                if not isinstance(locations, list) or len(locations) != 1:
                    raise ValueError
                loc = locations[0]["physicalLocation"]
                artifact = loc["artifactLocation"]
                path = artifact["uri"]
                if ("uriBaseId" in artifact or not isinstance(path, str)
                        or not re.fullmatch(r"[\w./@-]{1,1024}", path)
                        or path.startswith("/") or any(p in ("", ".", "..") for p in path.split("/"))):
                    raise ValueError
                region = loc["region"]
                start = region["startLine"]
                end = region.get("endLine", start)
                if type(start) is not int or type(end) is not int or not 1 <= start <= end:
                    raise ValueError
                expected = item["properties"]["fileSha256"]
                if not re.fullmatch("[0-9a-f]{64}", expected):
                    raise ValueError
                records.append((tool, version, digest((name + "\0" + rule).encode()),
                                level, path, start, end, expected))
        return records
    except (TypeError, AttributeError, KeyError, IndexError, RecursionError) as exc:
        raise ValueError from exc


def line_count(project, path, expected):
    # Walk the registered root component by component with O_NOFOLLOW so a
    # symlink swapped in after indexing cannot redirect the read off-scope.
    file = PurePosixPath(path)
    root = open_root(project["root"])
    try:
        if identity(os.fstat(root)) != (project["device"], project["inode"]):
            raise ValueError
        for part in file.parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY, dir_fd=root)
            os.close(root)
            root = child
            if os.fstat(root).st_dev != project["device"]:
                raise ValueError
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        info = os.stat(file.name, dir_fd=root, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError
        fd = os.open(file.name, flags, dir_fd=root)
        try:
            meta = os.fstat(fd)
            if (identity(meta) != identity(info) or meta.st_dev != project["device"]
                    or meta.st_nlink != 1 or meta.st_size > MAX_DOCUMENT):
                raise ValueError
            data = bytearray()
            if hash_file(fd, meta, data) != expected or b"\0" in data:
                raise ValueError
            data.decode("utf8")
            return data.count(b"\n") + int(bool(data) and not data.endswith(b"\n"))
        finally:
            os.close(fd)
    finally:
        os.close(root)


def ingest(db, project, sid, raw):
    name = project["name"]
    key = (name, sid)
    records = parse(raw)
    if not db.execute("SELECT 1 FROM snapshot WHERE project=? AND id=?", key).fetchone():
        raise LookupError
    # Re-importing the same bytes is idempotent: receipt and observation rows
    # key on digests, so duplicates only bump the duplicate counter.
    db.execute("INSERT INTO receipt(project,snapshot,digest) VALUES(?,?,?) ON CONFLICT DO NOTHING",
               (*key, digest(raw)))
    rid = db.execute("SELECT id FROM receipt WHERE project=? AND snapshot=? AND digest=?",
                     (*key, digest(raw))).fetchone()[0]
    counts = {}
    added = 0
    total = 0
    for record in records:
        path, end, expected = record[4], record[6], record[7]
        if (path, expected) not in counts:
            row = db.execute("""SELECT bytes FROM file JOIN content USING(project,digest)
                WHERE project=? AND snapshot=? AND path=? AND digest=?""",
                             (*key, path, expected)).fetchone()
            if not row:
                raise ValueError
            total += row[0]
            if total > 32 * MAX_DOCUMENT:
                raise ValueError
            counts[path, expected] = line_count(project, path, expected)
        if end > counts[path, expected]:
            raise ValueError
        fingerprint = digest(json.dumps(record).encode())
        added += db.execute("""INSERT INTO observation(project,snapshot,fingerprint,tool,
            version,rule_digest,level,path,first_line,last_line,file_digest)
            VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                            (*key, fingerprint, *record)).rowcount
        oid = db.execute("SELECT id FROM observation WHERE project=? AND snapshot=? AND fingerprint=?",
                         (*key, fingerprint)).fetchone()[0]
        db.execute("INSERT INTO origin VALUES(?,?,?,?) ON CONFLICT DO NOTHING", (*key, rid, oid))
    audit(db, name, "receipt", sid)
    return {"receipt": rid, "added": added, "duplicates": len(records) - added}

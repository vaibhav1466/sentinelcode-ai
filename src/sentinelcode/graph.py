"""Project-local parse cache and snapshot adjacency lists."""
import json
import posixpath
from collections import Counter, defaultdict
from importlib.metadata import version

from . import structure
from . import isolation

MAX_EDGES = 100_000
MIGRATION = """
BEGIN IMMEDIATE;
CREATE TABLE analysis(
 project TEXT NOT NULL REFERENCES project(name), digest TEXT NOT NULL,
 grammar TEXT NOT NULL, engine TEXT NOT NULL, status TEXT NOT NULL, facts TEXT NOT NULL,
 PRIMARY KEY(project,digest,grammar,engine));
CREATE TABLE graph(
 snapshot INTEGER PRIMARY KEY REFERENCES snapshot(id), engine TEXT NOT NULL);
CREATE TABLE vertex(
 snapshot INTEGER NOT NULL REFERENCES graph(snapshot), path TEXT NOT NULL,
 component TEXT NOT NULL, status TEXT NOT NULL, PRIMARY KEY(snapshot,path),
 FOREIGN KEY(snapshot,path) REFERENCES file(snapshot,path));
CREATE TABLE edge(
 snapshot INTEGER NOT NULL, source TEXT NOT NULL, relation TEXT NOT NULL,
 label TEXT NOT NULL, line INTEGER, target TEXT,
 FOREIGN KEY(snapshot,source) REFERENCES vertex(snapshot,path),
 FOREIGN KEY(snapshot,target) REFERENCES vertex(snapshot,path));
CREATE INDEX outgoing ON edge(snapshot,source);
CREATE INDEX incoming ON edge(snapshot,target);
PRAGMA user_version=2;
COMMIT;
"""


def resolve(source, label, paths, php_classes):
    # Best-effort import target resolution without source text. PHP classes are
    # resolved through namespace+class (only when unambiguous); Python counts
    # leading dots for relative imports; JS/TS only resolves explicit ./ paths.
    if source.lower().endswith(".php"):
        candidates = php_classes.get(label.lstrip("\\"), set())
        return next(iter(candidates)) if len(candidates) == 1 else None
    if source.lower().endswith(".py"):
        dots = len(label) - len(label.lstrip("."))
        base = posixpath.dirname(source) if dots else ""
        stem = posixpath.join(base, "../" * max(0, dots - 1), label[dots:].replace(".", "/"))
        suffixes = (".py", "/__init__.py")
    elif source.lower().endswith((".js", ".jsx", ".ts", ".tsx")) and label.startswith(("./", "../")):
        stem = posixpath.join(posixpath.dirname(source), label)
        extensions = (".js", ".jsx", ".ts", ".tsx")
        suffixes = ("", *extensions, *("/index" + ext for ext in extensions))
    else:
        return None
    stem = posixpath.normpath(stem)
    matches = [stem + ext for ext in suffixes if stem + ext in paths]
    return matches[0] if len(matches) == 1 else None


class Builder:
    def __init__(self, db, project):
        self.db, self.project = db, project
        # Engine tag includes parser package versions so cached analyses are
        # invalidated when tree-sitter grammars change.
        packages = ("tree-sitter", "tree-sitter-python", "tree-sitter-javascript",
                    "tree-sitter-typescript", "tree-sitter-php")
        self.engine = "3:" + ",".join(map(version, packages))
        self.vertices = {}
        self.edges = []
        self.hits = 0

    def wants(self, path, size):
        return bool(structure.classify(path)[0]) and size <= structure.MAX_SOURCE

    def observe(self, file, data):
        kind, component = structure.classify(file.path)
        if not kind:
            status = "classified" if component == "configuration" else "unsupported"
        elif file.size > structure.MAX_SOURCE:
            status = "size-limit"
        else:
            # Content-addressed cache: identical digest+grammar+engine reuses
            # the previous facts, which is why unchanged files cost no worker.
            key = (self.project, file.digest, kind, self.engine)
            row = self.db.execute(
                "SELECT status,facts FROM analysis WHERE project=? AND digest=? AND grammar=? AND engine=?",
                key).fetchone()
            if row:
                self.hits += 1
                status, facts = row[0], json.loads(row[1])
            else:
                status, facts = isolation.extract(kind, bytes(data))
                self.db.execute("INSERT INTO analysis VALUES(?,?,?,?,?,?)",
                                (*key, status, json.dumps(facts)))
            if len(self.edges) + len(facts) > MAX_EDGES:
                raise ValueError
            self.edges.extend((file.path, *fact) for fact in facts)
        self.vertices[file.path] = (component, status)

    def save(self, sid):
        self.db.execute("INSERT INTO graph VALUES(?,?)", (sid, self.engine))
        self.db.executemany("INSERT INTO vertex VALUES(?,?,?,?)",
                            ((sid, path, *info) for path, info in self.vertices.items()))
        namespaces = {path: label for path, tag, label, _ in self.edges if tag == "namespace"}
        php_classes = defaultdict(set)
        for path, tag, label, _ in self.edges:
            if tag == "class" and path in namespaces:
                php_classes[namespaces[path] + "\\" + label].add(path)
        self.db.executemany("INSERT INTO edge VALUES(?,?,?,?,?,?)", (
            (sid, path, tag, label, line,
             resolve(path, label, self.vertices, php_classes) if tag == "imports" else None)
            for path, tag, label, line in self.edges))
        return {"cache_hits": self.hits, "edges": len(self.edges),
                "statuses": dict(Counter(status for _, status in self.vertices.values()))}


def export(db, project, sid):
    row = db.execute("SELECT engine FROM graph JOIN snapshot ON snapshot.id=graph.snapshot "
                     "WHERE project=? AND id=?", (project, sid)).fetchone()
    if not row:
        raise LookupError
    nodes = db.execute("SELECT path,language,component,status FROM vertex JOIN file "
                       "USING(snapshot,path) WHERE snapshot=? ORDER BY path", (sid,))
    edges = db.execute("SELECT source,relation,label,line,target FROM edge WHERE snapshot=? "
                       "ORDER BY source,relation,label,line", (sid,))
    return {"project": project, "snapshot": sid, "engine": row[0],
            "nodes": list(map(dict, nodes)), "edges": list(map(dict, edges))}

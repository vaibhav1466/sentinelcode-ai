"""Project-scoped administrative review records."""
MIGRATION = """
BEGIN IMMEDIATE;
CREATE TABLE receipt(
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, snapshot INTEGER NOT NULL,
 digest TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project,snapshot) REFERENCES snapshot(project,id),
 UNIQUE(project,snapshot,digest), UNIQUE(project,snapshot,id));
CREATE TABLE observation(
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, snapshot INTEGER NOT NULL,
 fingerprint TEXT NOT NULL, tool TEXT NOT NULL, version TEXT,
 rule_digest TEXT NOT NULL, level TEXT NOT NULL, path TEXT NOT NULL,
 first_line INTEGER NOT NULL, last_line INTEGER NOT NULL, file_digest TEXT NOT NULL,
 created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project,snapshot) REFERENCES snapshot(project,id),
 FOREIGN KEY(snapshot,path) REFERENCES file(snapshot,path),
 UNIQUE(project,snapshot,fingerprint), UNIQUE(project,snapshot,id));
CREATE TABLE origin(
 project TEXT NOT NULL, snapshot INTEGER NOT NULL, receipt INTEGER NOT NULL,
 observation INTEGER NOT NULL, PRIMARY KEY(receipt,observation),
 FOREIGN KEY(project,snapshot,receipt) REFERENCES receipt(project,snapshot,id),
 FOREIGN KEY(project,snapshot,observation) REFERENCES observation(project,snapshot,id));
CREATE TABLE disposition(
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, snapshot INTEGER NOT NULL,
 observation INTEGER NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL,
 actor INTEGER NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project,snapshot,observation) REFERENCES observation(project,snapshot,id));
CREATE TRIGGER no_edit BEFORE UPDATE ON disposition BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER no_delete BEFORE DELETE ON disposition BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TABLE consultation(
 project TEXT NOT NULL, snapshot INTEGER NOT NULL, observation INTEGER NOT NULL,
 provider TEXT NOT NULL, context_digest TEXT NOT NULL, response TEXT NOT NULL,
 created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project,snapshot,observation) REFERENCES observation(project,snapshot,id),
 PRIMARY KEY(observation,provider,context_digest));
PRAGMA user_version=3;
COMMIT;
"""

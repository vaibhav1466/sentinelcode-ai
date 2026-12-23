"""Synthetic administrative throughput. Does not measure security quality."""
import json
import tempfile
from pathlib import Path
from time import perf_counter

from sentinelcode import archive, database, ledger, review


def timed(operation):
    start = perf_counter()
    value = operation()
    return value, round((perf_counter() - start) * 1000, 3)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "tree"
    root.mkdir()
    data = b"sample\n" * 100
    (root / "doc.txt").write_bytes(data)
    home = Path(tmp) / "state"

    def report(numbers):
        results = [{"ruleId": "DOC", "properties": {"fileSha256": archive.digest(data)},
                    "locations": [{"physicalLocation": {"artifactLocation": {"uri": "doc.txt"},
                                   "region": {"startLine": i}}}]} for i in numbers]
        return json.dumps({"version": "2.1.0", "runs": [
            {"tool": {"driver": {"name": "fixture"}}, "results": results}]}).encode()

    with database.session(home, init=True, write=True) as db:
        ledger.register(db, home, "demo", root)
        project = db.execute("SELECT * FROM project").fetchone()
        ledger.index(db, project, None, False, False)
        payload = report(list(range(1, 101)) * 5)
        def load():
            return archive.ingest(db, project, 1, payload)
        first, initial = timed(load)
        second, repeated = timed(load)
        items = db.execute("SELECT * FROM observation ORDER BY id").fetchall()
        contexts, prep = timed(lambda: [review.context(db, item) for item in items])
        def run():
            return [review.consult(db, item, review.Offline()) for item in items]
        responses, cold = timed(run)
        cached, warm = timed(run)
        correct = 0
        for number in range(1, 201):
            db.execute("SAVEPOINT trial")
            try:
                archive.ingest(db, project, 1, report([number]))
                correct += number <= 100
            except ValueError:
                correct += number > 100
            finally:
                db.execute("ROLLBACK TO trial")
                db.execute("RELEASE trial")
        print(json.dumps({"first": first, "repeat": second, "ms_import": initial,
                          "ms_repeat": repeated, "ms_contexts": prep, "ms_mock": cold,
                          "ms_cached": warm, "cache_hits": sum(r["cached"] for r in cached),
                          "valid_responses": len(responses), "line_checks_correct_of_200": correct,
                          "external_tokens": 0}, indent=2))

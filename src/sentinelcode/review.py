"""Administrative review. Only human actions may change dispositions."""
import json
import os
from typing import Protocol

from .archive import digest
from .database import audit

# Each target status accepts only the reasons listed here; the PREVIOUS map
# below enforces the one-way promotion chain for human sign-off states.
REASONS = {
    "pending-review": ("assigned",),
    "inconclusive": ("missing-evidence", "conflicting-records"),
    "rejected": ("incorrect-record", "duplicate", "not-applicable"),
    "source-supported": ("human-evidence-review",),
    "human-approved": ("manual-approval",),
    "remediation-proposed": ("change-requested",),
    "remediated": ("human-regression-review",),
}
PREVIOUS = {"human-approved": "source-supported", "remediation-proposed": "human-approved",
            "remediated": "remediation-proposed"}
ADVICE = "Record the applicable requirement, owner decision and regression test before closure."


class Provider(Protocol):
    name: str

    def respond(self, context: bytes) -> dict: ...


class Offline:
    name = "mock-v1"

    def respond(self, context):
        return {"action": "human-review", "requirements_recorded":
                bool(json.loads(context)["requirements"])}


def context(db, item):
    name, sid = item["project"], item["snapshot"]
    snapshot = db.execute("SELECT manifest FROM snapshot WHERE project=? AND id=?",
                          (name, sid)).fetchone()
    components = db.execute("""SELECT component,count(*) FROM vertex WHERE snapshot=?
                             GROUP BY component ORDER BY component LIMIT 32""", (sid,))
    payload = {"manifest": snapshot[0], "record": item["fingerprint"],
               "components": dict(components),
               "requirements": db.execute("SELECT count(*) FROM requirement WHERE project=?",
                                          (name,)).fetchone()[0],
               "decisions": db.execute("SELECT count(*) FROM disposition WHERE observation=?",
                                       (item["id"],)).fetchone()[0]}
    return json.dumps(payload, sort_keys=True).encode()


def consult(db, item, provider: Provider, budget=2048):
    data = context(db, item)
    if len(data) > budget or provider.name != Offline.name:
        raise ValueError
    # Cache key includes a digest of the prompt context: if recorded requirements
    # or decisions changed, the cached consultation no longer applies.
    key = (item["id"], provider.name, digest(data))
    cached = db.execute("""SELECT response FROM consultation WHERE observation=?
                        AND provider=? AND context_digest=?""", key).fetchone()
    if cached:
        response = json.loads(cached[0])
    else:
        try:
            response = provider.respond(data)
        except (TimeoutError, OSError) as exc:
            raise ValueError from exc
        if (type(response) is not dict or set(response) != {"action", "requirements_recorded"}
                or response["action"] != "human-review"
                or type(response["requirements_recorded"]) is not bool):
            raise ValueError
        db.execute("""INSERT INTO consultation(project,snapshot,observation,provider,
                   context_digest,response) VALUES(?,?,?,?,?,?)""",
                   (item["project"], item["snapshot"], *key, json.dumps(response)))
    audit(db, item["project"], "consulted", item["snapshot"])
    return {"mock": response, "cached": bool(cached), "advice": ADVICE}


def execute(db, args):
    name = args.name
    if args.command == "usage":
        return {"mock_cache_entries": db.execute(
            "SELECT count(*) FROM consultation WHERE project=?", (name,)).fetchone()[0],
            "external_tokens": 0, "cost": 0}
    query = """SELECT o.*,coalesce((SELECT status FROM disposition
             WHERE observation=o.id ORDER BY id DESC LIMIT 1),'imported') AS status
             FROM observation o WHERE project=?"""
    if args.operation == "list":
        return [dict(r) for r in db.execute(query + " ORDER BY id", (name,))]
    item = db.execute(query + " AND id=?", (name, args.number)).fetchone()
    if not item:
        raise LookupError
    if args.operation == "show":
        return dict(item) | {"receipts": [r[0] for r in db.execute(
            "SELECT receipt FROM origin WHERE observation=? ORDER BY receipt", (item["id"],))]}
    if args.operation == "history":
        return [dict(r) for r in db.execute(
            "SELECT * FROM disposition WHERE project=? AND observation=? ORDER BY id",
            (name, item["id"]))]
    if args.operation == "consult":
        return consult(db, item, Offline())
    if args.reason not in REASONS[args.status]:
        raise ValueError
    if args.status in PREVIOUS and PREVIOUS[args.status] != item["status"]:
        raise ValueError
    sid = item["snapshot"]
    if sid != db.execute("SELECT max(id) FROM snapshot WHERE project=?", (name,)).fetchone()[0]:
        raise ValueError
    db.execute("""INSERT INTO disposition(project,snapshot,observation,status,reason,actor)
               VALUES(?,?,?,?,?,?)""", (name, sid, item["id"], args.status, args.reason, os.getuid()))
    audit(db, name, "disposition", sid)
    return {"id": item["id"], "human_status": args.status}

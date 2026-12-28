"""Offline team handoff. Deliberately omit roots, file paths, UIDs and source."""
import json
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from tempfile import mkdtemp

from .database import session
from .workspace import read_view

SCOPE = ("This gate covers registered requirements and human decisions only. "
         "It does not establish code security or compliance.")


def packet(view):
    if not view.snapshot:
        raise ValueError
    return {
        "format": "sentinelcode-review-v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": view.name, "snapshot": view.snapshot, "baseline": view.previous,
        "historical": view.historical, "gate": view.gate, "scope": SCOPE,
        "files": sum(view.languages.values()), "changes": view.changes,
        "requirements": view.requirements, "decisions_newest_first": view.history,
    }


def _table(headers, rows):
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>"
                   for row in rows)
    if not body:
        body = f'<tr><td colspan="{len(headers)}">No records</td></tr>'
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render(data):
    # Every dynamic field goes through html.escape and the document carries a
    # deny-all CSP, so exported review pages are safe to open offline.
    name = escape(data["project"])
    snapshot = data["snapshot"]
    sid = snapshot["id"]
    baseline = f'Compared with #{data["baseline"]}' if data["baseline"] else "Initial inventory"
    scope = "Historical" if data["historical"] else "Latest at export"
    delta = data["changes"]
    items = sorted(data["requirements"].items(), key=lambda pair: pair[1] == "accepted")
    requirements = _table(("Requirement", "Decision"), items)
    history = _table(("Event", "Recorded (UTC)", "Requirement", "Decision", "Reason"),
                     ((e["id"], e["created"], e["code"], e["status"], e["reason"])
                      for e in data["decisions_newest_first"]))
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{name} · Review #{sid}</title>
<style>
body{{font:15px/1.55 system-ui;color:#16243d;margin:4% auto;padding:0 4%;max-width:920px}}
h1{{font-size:30px;overflow-wrap:anywhere}}h2{{margin:28px 0 12px;font-size:18px}}
aside{{border-left:4px solid #445ad6;padding:15px 20px;background:#f1f4ff}}
small,footer{{color:#506078}}footer{{margin:24px 0}}strong{{font-size:19px}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #dae0ec;
padding:8px;text-align:left;overflow-wrap:anywhere}}th{{background:#f5f7fb}}
code{{overflow-wrap:anywhere}}tr{{break-inside:avoid}}
</style>
<header>SentinelCode AI &nbsp; / &nbsp; Confidential review</header>
<h1>{name} · Snapshot #{sid}</h1>
<p>{scope} · Captured {escape(snapshot["created"])} UTC</p>
<aside><strong>{escape(data["gate"])}</strong><br>{escape(data["scope"])}</aside>
<h2>File inventory</h2>
<p>{baseline} · {data["files"]} files · {delta.get("Added", 0)} added ·
{delta.get("Modified", 0)} modified · {delta.get("Deleted", 0)} deleted</p>
<small>Manifest SHA-256</small><br><code>{escape(snapshot["manifest"])}</code>
<h2>Requirements</h2>{requirements}
<h2>Decision history</h2>{history}
<footer>Generated {escape(data["generated_utc"])} · Supporting evidence is held separately.</footer>
</html>"""


def export(workspace, name, sid):
    # Capture decisions and counts in one read transaction. No operator-selected
    # output directories in the repository and no existing files overwritten.
    with session(workspace.home) as db:
        data = packet(read_view(db, name, sid))
    output = Path(mkdtemp(prefix=f"review-{sid}-", dir=workspace.home))
    for filename, content in (("review.json", json.dumps(data, indent=2)), ("review.html", render(data))):
        path = output / filename
        path.touch(mode=0o600, exist_ok=False)
        path.write_text(content, encoding="utf-8")
    return output

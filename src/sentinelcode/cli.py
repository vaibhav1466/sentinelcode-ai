"""Command-line entry point: argument parsing and JSON result output.

Business rules live in the ledger/review modules; this layer only validates
argument formats, applies the restrictive umask and maps exceptions to a
generic JSON error (never echoing file contents or paths back to the caller).
"""
import argparse
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

from .database import session
from .recovery import copy_store
from .review import REASONS as DISPOSITIONS
from .ledger import IDENTIFIER, REASONS, execute


def identifier(value):
    if not IDENTIFIER.fullmatch(value):
        raise argparse.ArgumentTypeError("Use a short public identifier")
    return value


def revision(value):
    if not re.fullmatch("[0-9a-f]{40}|[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("Expected full lowercase Git object ID")
    return value


def manifest_digest(value):
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("Expected a lowercase SHA-256 manifest digest")
    return value


def parser():
    root = argparse.ArgumentParser(prog="sentinelcode", allow_abbrev=False)
    root.add_argument("--home", type=Path, default=Path.home() / ".sentinelcode")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Initialize private storage")
    commands.add_parser("doctor", help="Check SQLite integrity")
    gate = commands.add_parser("gate", help="Check recorded human acceptance of a snapshot",
                               allow_abbrev=False)
    gate.add_argument("name", type=identifier)
    gate.add_argument("snapshot", type=int)
    gate.add_argument("--manifest", type=manifest_digest, required=True)
    for action in ("backup", "restore"):
        copy = commands.add_parser(action, help="Copy --home to a fresh verified directory")
        copy.add_argument("destination", type=Path)
    commands.add_parser("providers").add_argument("operation", choices=["list", "doctor"])
    commands.add_parser("usage").add_argument("name", type=identifier)
    reports = commands.add_parser("reports").add_subparsers(dest="operation", required=True)
    load = reports.add_parser("import", help="Read bounded SARIF metadata from stdin")
    load.add_argument("name", type=identifier)
    load.add_argument("snapshot", type=int)
    findings = commands.add_parser("findings").add_subparsers(dest="operation", required=True)
    for action in ("list", "show", "history", "review", "consult"):
        sub = findings.add_parser(action)
        sub.add_argument("name", type=identifier)
        if action != "list":
            sub.add_argument("number", type=int)
        if action == "review":
            sub.add_argument("status", choices=DISPOSITIONS)
            sub.add_argument("reason", choices=sum(DISPOSITIONS.values(), ()))
    projects = commands.add_parser("project", help="Manage scope").add_subparsers(
        dest="operation", required=True)
    projects.add_parser("list")
    create = projects.add_parser("create", allow_abbrev=False)
    create.add_argument("name", type=identifier)
    create.add_argument("path", type=Path)
    create.add_argument("--authorized", required=True, action="store_true",
                        help="Confirm permission to inventory this entire tree")
    for name, description in [
        ("graph", "Export snapshot structure"), ("index", "Hash the registered tree"), ("manifest", "Export a snapshot"),
        ("require", "Register a public requirement ID"),
        ("review", "Record a human decision for the latest snapshot"),
        ("status", "Show current decisions"), ("report", "Include audit history")
    ]:
        command = commands.add_parser(name, help=description, allow_abbrev=False)
        command.add_argument("name", type=identifier)
        if name == "index":
            command.add_argument("--structure", action="store_true",
                                 help="Store symbols, imports and public control IDs")
            command.add_argument("--commit", type=revision, help="Unverified operator label")
            command.add_argument("--changed-files", action="store_true", help="Include paths")
        if name in ("review", "require"):
            command.add_argument("code", type=identifier)
        if name in ("review", "manifest", "graph"):
            command.add_argument("snapshot", type=int)
        if name == "review":
            command.add_argument("status", choices=REASONS)
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    # New state files (ledger, exports) are owner-only by default.
    prior = os.umask(0o077)
    try:
        home = args.home.resolve()
        write = args.command in ("project", "index", "require", "review")
        if args.command in ("backup", "restore"):
            result = copy_store(home, args.destination)
        else:
            write = write or args.command in ("reports", "findings")
            if args.command == "reports":
                from .archive import MAX_REPORT
                args.raw = sys.stdin.buffer.read(MAX_REPORT + 1)
            with session(home, args.command == "init", write) as db:
                if args.command == "gate":
                    from .workspace import check_gate
                    result = check_gate(db, args.name, args.snapshot, args.manifest)
                else:
                    result = execute(db, home, args)
    except ImportError:
        print(json.dumps({"error": "Install sentinelcode-ai[structure]"}), file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, ValueError, LookupError, OverflowError, RuntimeError) as exc:
        print(json.dumps({"error": type(exc).__name__, "operation": args.command,
                          "hint": "Check private storage, registered scope, snapshot and limits"}),
              file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    finally:
        os.umask(prior)
    print(json.dumps(result, sort_keys=True, indent=2))
    if args.command == "gate" and not result["passed"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())

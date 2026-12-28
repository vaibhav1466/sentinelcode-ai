"""One short-lived Linux worker per uncached input."""
import json
import os
import re
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path

from .structure import MAX_FACTS, MAX_SOURCE

TIMEOUT = 5
OUTPUT = 2 * 1024**2
TAGS = {"class", "function", "method", "namespace", "imports", "depends",
        "documents", "framework-signal"}


def decode(raw):
    status, facts = json.loads(raw)
    if status not in ("parsed", "invalid-or-unsupported", "fact-limit", "unsupported-syntax"):
        raise ValueError
    if not isinstance(facts, list) or len(facts) > MAX_FACTS or (status != "parsed" and facts):
        raise ValueError
    for entry in facts:
        if not isinstance(entry, list) or len(entry) != 3:
            raise ValueError
        tag, label, line = entry
        if not isinstance(tag, str) or tag not in TAGS or not isinstance(label, str):
            raise ValueError
        if not re.fullmatch(r"[\w@./$\\ -]{1,160}", label):
            raise ValueError
        if line is not None and (type(line) is not int or not 1 <= line <= MAX_SOURCE + 1):
            raise ValueError
    return status, facts


def extract(kind, data):
    if len(data) > MAX_SOURCE:
        raise ValueError
    packages = ("tree-sitter", "tree-sitter-python", "tree-sitter-php",
                "tree-sitter-javascript", "tree-sitter-typescript")
    roots = sorted({str(distribution(p).locate_file("").resolve()) for p in packages})
    worker = Path(__file__).resolve().with_name("worker.py")
    args = [sys.executable, "-ISB", str(worker), kind, *roots]
    # The parser child runs in an isolated interpreter (-I, -S, -B) with a
    # scrubbed env and its JSON facts written to an anonymous memfd instead of
    # a temp file, so no report passes through the filesystem.
    with os.fdopen(os.memfd_create("parser"), "w+b") as output:
        try:
            subprocess.run(args, input=data, stdout=output, stderr=subprocess.DEVNULL,
                           env={}, cwd="/", timeout=TIMEOUT, check=True, close_fds=True)
            output.seek(0)
            return decode(output.read(OUTPUT + 1))
        except (subprocess.SubprocessError, RecursionError, TypeError) as error:
            raise ValueError("parser failure") from error

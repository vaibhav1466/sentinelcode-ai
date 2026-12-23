"""Synthetic metadata throughput only."""
import json
import tempfile
import time
from pathlib import Path

from sentinelcode.inventory import collect

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for i in range(1000):
        (root / f"sample{i}.txt").write_bytes(bytes([i % 256]) * 4096)
    project = dict(root=root, device=root.stat().st_dev, inode=root.stat().st_ino)
    elapsed = []
    manifests = set()
    for _ in range(3):
        start = time.perf_counter()
        files, digest = collect(project)
        elapsed.append(round(time.perf_counter() - start, 6))
        manifests.add(digest)
        if len(files) != 1000:
            raise RuntimeError("Incomplete inventory")
    print(json.dumps(dict(files=len(files), seconds=elapsed, distinct_manifests=len(manifests))))

"""Bounded local metadata collection. Never interpret repository content."""
import hashlib
import json
import os
import stat
from dataclasses import astuple, dataclass
from pathlib import Path

DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
MAX_ENTRIES = 50_000
MAX_BYTES = 512 * 1024**2
MAX_FILE = 32 * 1024**2
LANGUAGES = {
    "py": "Python", "js": "JavaScript", "jsx": "JavaScript",
    "ts": "TypeScript", "tsx": "TypeScript", "php": "PHP",
    "java": "Java", "go": "Go", "cs": "C#", "rb": "Ruby",
}


@dataclass(frozen=True, order=True)
class File:
    path: str
    size: int
    digest: str
    language: str


def identity(info):
    return info.st_dev, info.st_ino


def stamp(info):
    return (*identity(info), info.st_size, info.st_ctime_ns, info.st_mtime_ns)


def open_root(path):
    if not Path(path).is_absolute() or ".." in Path(path).parts:
        raise ValueError
    fd = os.open("/", DIRECTORY)
    try:
        for component in Path(path).parts[1:]:
            child = os.open(component, DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def hash_file(fd, info, buffer=None):
    digest = hashlib.sha256()
    remaining = info.st_size
    while remaining:
        chunk = os.read(fd, min(remaining, 131072))
        if not chunk:
            raise ValueError
        digest.update(chunk)
        if buffer is not None:
            buffer.extend(chunk)
        remaining -= len(chunk)
    # Re-check inode metadata after reading to detect a concurrent truncate or
    # replace between stat() and the final read.
    if stamp(os.fstat(fd)) != stamp(info):
        raise ValueError
    return digest.hexdigest()


def collect(project, observer=None):
    files = []
    entries = total = 0

    def visit(parent, prefix, depth):
        nonlocal entries, total
        before = os.fstat(parent)
        if depth > 48:
            raise ValueError
        with os.scandir(parent) as children:
            for child in children:
                entries += 1
                name = child.name
                path = prefix + name
                if entries > MAX_ENTRIES or not name.isprintable() or len(path) > 1024:
                    raise ValueError
                if name == ".git":
                    continue
                info = child.stat(follow_symlinks=False)
                directory = stat.S_ISDIR(info.st_mode)
                if info.st_dev != project["device"]:
                    raise ValueError
                if not directory:
                    total += info.st_size
                    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                            or info.st_size > MAX_FILE or total > MAX_BYTES):
                        raise ValueError
                flags = DIRECTORY if directory else os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                fd = os.open(name, flags, dir_fd=parent)
                try:
                    if stamp(os.fstat(fd)) != stamp(info):
                        raise ValueError
                    if directory:
                        visit(fd, path + "/", depth + 1)
                    else:
                        ext = Path(name).suffix.lower()[1:]
                        capture = observer and observer.wants(path, info.st_size)
                        buffer = bytearray() if capture else None
                        file = File(path, info.st_size, hash_file(fd, info, buffer),
                                    LANGUAGES.get(ext, "Other"))
                        files.append(file)
                        if observer:
                            observer.observe(file, buffer)
                finally:
                    os.close(fd)
        if stamp(before) != stamp(os.fstat(parent)):
            raise ValueError

    root = open_root(project["root"])
    try:
        if identity(os.fstat(root)) != (project["device"], project["inode"]):
            raise ValueError
        visit(root, "", 0)
    finally:
        os.close(root)
    files.sort()
    encoded = json.dumps([astuple(f) for f in files], separators=(",", ":")).encode()
    return files, hashlib.sha256(encoded).hexdigest()

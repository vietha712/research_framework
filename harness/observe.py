"""Record which files an experiment opens while it runs, and refuse the ones it must not open."""
from __future__ import annotations

import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

IGNORED_SUFFIXES = (".py", ".pyc", ".pyi", ".so")
IGNORED_PARTS = (".venv", ".git", "__pycache__")
_ACTIVE: list = []
_HOOKED = False


def relative(root: Path, path) -> str:
    """The resolved `path` as written from `root`, so that two spellings of one file compare equal."""
    return os.path.relpath(Path(root, path).resolve(), root.resolve())


def _audit(event: str, args: tuple) -> None:
    if event != "open" or not _ACTIVE or not isinstance(args[0], (str, bytes, os.PathLike)):
        return
    root, forbidden, log = _ACTIVE[-1]
    path = Path(os.fsdecode(args[0])).resolve()
    if any(path.is_relative_to(f) for f in forbidden):
        raise PermissionError(f"an experiment may not open {relative(root, path)}")
    if path.suffix in IGNORED_SUFFIXES or set(path.parts) & set(IGNORED_PARTS) or path.is_dir():
        return
    mode, flags = args[1], args[2] or 0
    writes = any(c in mode for c in "wax+") if isinstance(mode, str) else bool(flags & (os.O_WRONLY | os.O_RDWR))
    os.write(log, f"{'writes' if writes else 'reads'}\t{relative(root, path)}\n".encode())


@contextmanager
def watch(root: Path, forbidden=()):
    """Yield the sets `reads` and `writes`, filled on exit with the files opened meanwhile, forked workers included."""
    global _HOOKED
    if not _HOOKED:
        sys.addaudithook(_audit)
        _HOOKED = True
    seen = {"reads": set(), "writes": set()}
    handle, name = tempfile.mkstemp(prefix="harness-opens-")
    os.close(handle)
    log = os.open(name, os.O_RDWR | os.O_APPEND)
    os.unlink(name)
    _ACTIVE.append((root.resolve(), [(root / f).resolve() for f in forbidden], log))
    try:
        yield seen
    finally:
        _ACTIVE.pop()
        os.lseek(log, 0, os.SEEK_SET)
        with os.fdopen(log, "rb") as lines:
            for line in lines.read().decode().splitlines():
                kind, path = line.split("\t", 1)
                seen[kind].add(path)

"""Record which files an experiment opens while it runs, and refuse the ones it must not open."""
from __future__ import annotations

import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

IGNORED_SUFFIXES = (".py", ".pyc", ".pyi", ".so")
IGNORED_PARTS = (".venv", ".git", "__pycache__")
SYSTEM = tuple(Path(p) for p in {sys.prefix, sys.base_prefix, "/usr", "/lib", "/lib64", "/etc", "/proc", "/sys",
                                 "/dev", "/opt", "/run", "/snap", "/var/lib"})
CHANGES = ("os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.truncate", "os.symlink", "os.link", "os.chmod")
REFUSED = ("os.system", "os.exec", "os.posix_spawn", "os.spawn")
_ACTIVE: list = []
_HOOKED = False


def relative(root: Path, path) -> str:
    """The resolved `path` as written from `root`, so that two spellings of one file compare equal."""
    return os.path.relpath(Path(root, path).resolve(), root.resolve())


def _note(kind: str, target) -> None:
    root, forbidden, log, _ = _ACTIVE[-1]
    path = Path(root, os.fsdecode(target)).resolve()
    if any(path.is_relative_to(f) for f in forbidden):
        raise PermissionError(f"an experiment may not touch {relative(root, path)}")
    system = any(path.is_relative_to(s) for s in SYSTEM) and not path.is_relative_to(root)
    if set(path.parts) & set(IGNORED_PARTS) or system or path.is_dir() and kind == "reads":
        return
    if kind == "writes" or path.suffix not in IGNORED_SUFFIXES:
        os.write(log, f"{kind}\t{relative(root, path)}\n".encode())


def _audit(event: str, args: tuple) -> None:
    if not _ACTIVE:
        return
    named = bool(args) and isinstance(args[0], (str, bytes, os.PathLike))
    if event == "open" and named:
        mode, flags = args[1], args[2] or 0
        writes = any(c in mode for c in "wax+") if isinstance(mode, str) else bool(flags & (os.O_WRONLY | os.O_RDWR))
        _note("writes" if writes else "reads", args[0])
    elif event in CHANGES and named:
        for target in args[:2 if event in ("os.rename", "os.symlink", "os.link") else 1]:
            if isinstance(target, (str, bytes, os.PathLike)):
                _note("writes", target)
    elif event in REFUSED:
        raise PermissionError(f"an experiment may not call {event}; start a program listed in TOOLS with subprocess")
    elif event == "subprocess.Popen":
        argv = [os.fsdecode(a) for a in (args[1] if isinstance(args[1], (list, tuple)) else [args[1]])]
        program = Path(os.fsdecode(args[0]) if args[0] else argv[0]).name
        if program not in _ACTIVE[-1][3]:
            raise PermissionError(f"an experiment may not start {program}: it is not in TOOLS")
        for argument in argv[1:]:
            if Path(_ACTIVE[-1][0], argument).is_file():
                _note("reads", argument)


@contextmanager
def watch(root: Path, forbidden=(), tools=()):
    """Yield the sets `reads` and `writes`, filled on exit with the files touched meanwhile, forked workers included."""
    global _HOOKED
    if not _HOOKED:
        sys.addaudithook(_audit)
        _HOOKED = True
    seen = {"reads": set(), "writes": set()}
    handle, name = tempfile.mkstemp(prefix="harness-opens-")
    os.close(handle)
    log = os.open(name, os.O_RDWR | os.O_APPEND)
    os.unlink(name)
    entry = (root.resolve(), [(root / f).resolve() for f in forbidden], log, tuple(tools))
    _ACTIVE.append(entry)
    try:
        yield seen
    finally:
        intact = bool(_ACTIVE) and _ACTIVE[-1] is entry
        if intact:
            _ACTIVE.pop()
        os.lseek(log, 0, os.SEEK_SET)
        with os.fdopen(log, "rb") as lines:
            for line in lines.read().decode().splitlines():
                kind, path = line.split("\t", 1)
                seen[kind].add(path)
        if not intact:
            raise PermissionError("the watch on file access was removed while the experiment ran")

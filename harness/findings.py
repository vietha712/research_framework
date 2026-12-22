"""Keep the register of what went wrong, and hold every closed finding to the guard and the test that closed it."""
from __future__ import annotations

import re
from pathlib import Path

from harness import trace

REGISTER = "findings.md"
HEADING = re.compile(r"^## (F-\d+) (.+)$", re.M)
FIELDS = ("Found", "Cause", "Guard", "Test", "Status")
STATUS = re.compile(r"open|closed|accepted: \S.*")
FOREIGN = "harness:"
INTRO = ("# Findings\n\nWhat went wrong, why, and what now prevents it. An entry is closed by a guard and a test "
         "that fails if the fault returns; `python -m harness check` holds every entry to that.\n")


def entries(root: Path) -> list:
    """One dict per finding in the register: `id`, `title` and the text of each field it has."""
    path = root / REGISTER
    parts = HEADING.split(path.read_text()) if path.exists() else [""]
    return [{"id": ident, "title": title.strip(), **dict(re.findall(r"^(\w+): (.*\S)\s*$", body, re.M))}
            for ident, title, body in zip(parts[1::3], parts[2::3], parts[3::3], strict=True)]


def unresolved(root: Path) -> list:
    """The findings that are still open."""
    return [f"{REGISTER}: {entry['id']} is open: {entry['title']}" for entry in entries(root)
            if entry.get("Status") == "open"]


def problems(root: Path) -> list:
    """Findings that are malformed, or closed without a guard and an existing test."""
    found = entries(root)
    ids = [entry["id"] for entry in found]
    tests = {name.split("::")[1] for name in trace.marks(root / "tests")}
    out = [f"{REGISTER}: {ident} appears twice" for ident in sorted(set(ids)) if ids.count(ident) > 1]
    for entry in found:
        where, status = f"{REGISTER}: {entry['id']}", entry.get("Status", "")
        needed = ("Found", "Status") if status == "open" else ("Found", "Cause", "Status")
        out += [f"{where} has no {field}" for field in needed if not entry.get(field)]
        if status and not STATUS.fullmatch(status):
            out.append(f"{where}: status {status!r} is not open, closed or accepted: <reason>")
        if status == "closed":
            named = [name.strip() for name in entry.get("Test", "").split(",") if name.strip()]
            out += [f"{where} is closed without a {field}" for field in ("Guard", "Test") if not entry.get(field)]
            out += [f"{where} names the test {name}, which does not exist" for name in named
                    if not name.startswith(FOREIGN) and name not in tests]
    return out


def add(root: Path, title: str, today: str) -> str:
    """Append an open finding with the next free id to the register and return the id."""
    path = root / REGISTER
    text = path.read_text() if path.exists() else INTRO
    ident = f"F-{max([int(entry['id'][2:]) for entry in entries(root)], default=0) + 1}"
    entry = f"## {ident} {title}\nFound: {today}\nCause:\nGuard:\nTest:\nStatus: open\n"
    path.write_text(text.rstrip("\n") + "\n\n" + entry)
    return ident

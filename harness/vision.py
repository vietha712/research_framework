"""Check that the vision file states the problem, where each question stands and how it changed."""
from __future__ import annotations

import json
import re
from pathlib import Path

HEADER = ("Reviewed against:", "Pending:")
SECTIONS = ("If you are lost", "Objective", "Problem", "Limit of current practice", "Core commitments",
            "Research questions", "Working assumptions", "Out of scope", "Gates", "Change log")
STATUS = re.compile(r"open|supported|refuted|not tested|dropped|superseded by \S+")
CLASSES = ("status", "amendment", "deviation", "exploratory")
TIMINGS = ("before results", "after results")
NOTE = re.compile(r"\]\((research_notes/[^)]+)\)")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
NEEDS_EVIDENCE = "needs a real, confirmatory result file as evidence"


def _rows(section: str) -> list:
    """The rows of the first table in `section`, each a dict keyed by the lower-case header cells."""
    lines = [line.strip().strip("|").split("|") for line in section.splitlines() if line.strip().startswith("|")]
    if len(lines) < 2:
        return []
    keys = [cell.strip().lower() for cell in lines[0]]
    return [dict(zip(keys, (cell.strip() for cell in line), strict=False)) for line in lines[2:]]


def _evidence(root: Path, evidence: str) -> dict | None:
    """The result file an evidence cell names, when it is a real, confirmatory one."""
    path = root / evidence.strip("`")
    if not evidence or not path.is_file():
        return None
    doc = json.loads(path.read_text())
    manifest = doc.get("manifest", {})
    return doc if manifest.get("data_kind") == "real" and manifest.get("run_kind") == "confirmatory" else None


def _verdicts(tree) -> set:
    return set().union(*map(_verdicts, tree.values())) if isinstance(tree, dict) else {tree}


def _cited(root: Path, name: str) -> list:
    """(id, evidence path) of every research question the vision file states as supported or refuted."""
    text = (root / name).read_text() if (root / name).exists() else ""
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    body = next((b for title, b in zip(parts[1::2], parts[2::2], strict=True) if "Research questions" in title), "")
    return [(row.get("id"), row.get("evidence", "").strip("`")) for row in _rows(body)
            if row.get("status") in ("supported", "refuted")]


def _question_problems(root: Path, rows: list) -> list:
    ids = [row.get("id", "") for row in rows]
    out = [f"research question {i}: repeated id" for i in sorted(set(ids)) if ids.count(i) > 1]
    for row in rows:
        status = row.get("status", "")
        if not STATUS.fullmatch(status):
            out.append(f"research question {row.get('id')}: status {status!r} is not in the vocabulary")
        elif status in ("supported", "refuted"):
            doc = _evidence(root, row.get("evidence", ""))
            named = set(re.findall(r"\w+", row.get("hypothesis", "")))
            stored = doc.get("payload", {}).get("verdicts", {}) if doc else {}
            if doc is None:
                out.append(f"research question {row.get('id')}: {status} {NEEDS_EVIDENCE}")
            elif status not in _verdicts({k: v for k, v in stored.items() if k in named}):
                out.append(f"research question {row.get('id')}: {status} is not a verdict of its hypothesis in "
                           f"{row['evidence'].strip('`')}")
    return out


def _change_problems(rows: list) -> list:
    out = []
    for row in rows:
        label = f"change log {row.get('date')}"
        if not DATE.fullmatch(row.get("date", "")):
            out.append(f"{label}: date is not YYYY-MM-DD")
        if row.get("class") not in CLASSES:
            out.append(f"{label}: class {row.get('class')!r} is not one of {', '.join(CLASSES)}")
        if row.get("timing") not in TIMINGS:
            out.append(f"{label}: timing {row.get('timing')!r} is not one of {', '.join(TIMINGS)}")
        if row.get("class") == "amendment" and row.get("timing") == "after results":
            out.append(f"{label}: a change after results is a deviation, not an amendment")
        if not row.get("trigger"):
            out.append(f"{label}: no trigger")
    return out


def problems(root: Path, name: str) -> list:
    """Every way the vision file `name` of the project at `root` falls short of the required structure."""
    path = root / name
    if not path.exists():
        return [f"{name}: missing"]
    text = path.read_text()
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    sections = {s: body for s in SECTIONS for title, body in zip(parts[1::2], parts[2::2], strict=True) if s in title}
    out = [f"{name}: no `{h}` line" for h in HEADER if not re.search(rf"^{h} \S", parts[0], re.M)]
    out += [f"{name}: no section {s}" for s in SECTIONS if s not in sections]
    notes = NOTE.findall(sections.get("Limit of current practice", ""))
    if "Limit of current practice" in sections and not notes:
        out.append(f"{name}: Limit of current practice links to no survey note")
    out += [f"{name}: survey note {n} does not exist" for n in notes if not (root / n).is_file()]
    out += [f"{name}: {p}" for p in _question_problems(root, _rows(sections.get("Research questions", "")))]
    return out + [f"{name}: {p}" for p in _change_problems(_rows(sections.get("Change log", "")))]

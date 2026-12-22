"""Derive the stage of every experiment from the files that prove it, and print a result as it must be quoted."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from harness import findings, mlsec, runner, trace, vision

STAGES = (("design", "/design"), ("code", "/write-code"), ("run", "/run-experiment"),
          ("verify", "/verify-results"), ("claim", "/write-paper"))


def _paths(root: Path) -> tuple:
    return root / "protocol/protocol.json", root / "results", root / "paper/claims.json"


def design_gate(root: Path, name: str) -> list:
    """What the design record of experiment `name` still lacks."""
    protocol = _paths(root)[0]
    proto = json.loads(protocol.read_text()) if protocol.exists() else {}
    out = trace._record_problems(root, name, set(proto.get("hypotheses", {})) | set(proto.get("gates", {})))
    return out + (mlsec._record_pitfalls(root, name) if runner.config(root).get("mlsec") else [])


def stages(root: Path) -> list:
    """One dict per experiment: `name`, `proof` (stages that hold), `next` (command) and `blocked` (why not further)."""
    protocol, results, claims = _paths(root)
    checks = runner.assess(protocol, results, claims, rerun=False)[0]
    listed = json.loads(claims.read_text())
    names = {p.stem for p in (root / "design").glob("*.md")} | {p.stem for p in results.glob("*.json")}
    names |= {p.stem for p in (root / "experiments").glob("[!_]*.py")}
    out = []
    for name in sorted(names):
        ids = {c["id"] for c in listed if c["result"] == name}
        about = [(label, detail) for label, _, detail in checks
                 if label.startswith("claim ") and label.split()[1].rstrip(":") in ids]
        unbacked = [f"{label.split(':')[0]} {detail}" for label, detail in about if detail != "backed"]
        missing = {
            "design": [p.split(": ", 1)[1] for p in design_gate(root, name)],
            "code": [] if (root / "experiments" / f"{name}.py").exists() else [f"no module experiments/{name}.py"],
            "run": [] if (results / f"{name}.json").exists() else ["no result file"],
            "verify": [label.split(": ", 1)[1] for label, ok, _ in checks if label.startswith(name + ":") and not ok],
            "claim": [] if len(unbacked) < len(about) else unbacked or ["no claim names this result"],
        }
        proof = []
        for stage, _ in STAGES:
            if missing[stage]:
                break
            proof.append(stage)
        following = STAGES[len(proof)] if len(proof) < len(STAGES) else ("", "-")
        out.append({"name": name, "proof": proof, "next": following[1], "blocked": missing.get(following[0], [])})
    return out


def _gates(root: Path, today: str) -> list:
    path = root / runner.config(root).get("vision", "VISION.md")
    text = path.read_text() if path.exists() else ""
    section = text.split("\n## Gates", 1)[1].split("\n## ", 1)[0] if "\n## Gates" in text else ""
    rows = [row for row in vision._rows(section) if vision.DATE.fullmatch(row.get("date", ""))]
    passed = [f"gate date passed: {row.get('gate')} {row['date']}" for row in rows if row["date"] < today]
    ahead = sorted((row["date"], row.get("gate")) for row in rows if row["date"] >= today)
    return passed + [f"next gate: {ahead[0][1]} {ahead[0][0]}"] if ahead else passed


def status(root: Path, today: str | None = None) -> str:
    """The stage of every experiment as text, after the gates that are due."""
    lines = ["Research flow, derived from the files (python -m harness status). VISION.md fixes the direction.",
             *_gates(root, today or date.today().isoformat()), *findings.unresolved(root)]
    for row in stages(root):
        more = len(row["blocked"]) - 4
        blocked = "; ".join(row["blocked"][:4]) + (f"; and {more} more" if more > 0 else "")
        lines.append(f"{row['name']}: proof for [{' '.join(row['proof']) or 'nothing'}], next {row['next']}"
                     + (f", blocked by: {blocked}" if blocked else ""))
    return "\n".join(lines) + "\n"


def _number(value) -> str:
    return "not tested" if value is None else str(value)


def _rule(proto: dict, ident: str, run_kind: str) -> str:
    try:
        op, threshold, min_n = runner.rule_of({**proto["hypotheses"], **proto["gates"]}.get(ident), run_kind)
    except ValueError as problem:
        return str(problem)
    return f"protocol rule: {op} {threshold} with n of at least {min_n}"


def power(proto: dict) -> str:
    """One line per protocol rule: what its `min_n` can resolve when the threshold is a proportion."""
    lines = []
    for ident, entry in sorted({**proto["hypotheses"], **proto["gates"]}.items()):
        try:
            op, threshold, min_n = runner.rule_of(entry, "confirmatory")
        except ValueError as problem:
            lines.append(f"{ident}: {problem}")
            continue
        width = runner.Z_95 * (threshold * (1 - threshold) / min_n) ** 0.5 if 0 < threshold < 1 else None
        lines.append(f"{ident}: {op} {threshold}, min_n {min_n}, 95% half-width at the threshold "
                     f"{'not a proportion' if width is None else round(width, 4)}")
    return "\n".join([*lines, *runner.rule_problems(proto)]) + "\n"


def report(root: Path, name: str) -> str:
    """The text to quote when result `name` is reported; every number in it comes from the result file."""
    protocol, results, claims = _paths(root)
    doc = json.loads((results / f"{name}.json").read_text())
    man, payload, proto = doc["manifest"], doc["payload"], json.loads(protocol.read_text())
    checks = runner.assess(protocol, results, claims, rerun=False)[0]
    held = {label.split(": ", 1)[1]: ok for label, ok, _ in checks if label.startswith(name + ":")}
    failed = [label for label, ok in held.items() if not ok]
    at = f"results/{name}.json#"
    lines = [f"Experiment: {name}, data: {man['data_kind']}, run: {man.get('run_kind')}, "
             f"verify (no rerun): {'fail: ' + '; '.join(failed) if failed else 'pass'} [{at}/manifest]"]
    for path, verdict in runner._leaves(payload["verdicts"]):
        leaf = runner._lookup(payload.get("evidence", {}), path)
        basis, where = "stated by the experiment, no evidence entry", "verdicts"
        if isinstance(leaf, dict) and "value" in leaf:
            where = "evidence"
            basis = f"{_number(leaf.get('value'))}, n={leaf.get('n')}; {_rule(proto, path[0], man.get('run_kind'))}"
        lines.append(f"Verdict {'/'.join(path)}: {verdict} ({basis}) [{at}/payload/{where}/{'/'.join(path)}]")
    for index, control in enumerate(payload.get("controls", [])):
        numbers = ", ".join(f"{k}={v}" for k, v in sorted(control.items()) if k not in ("name", "kind"))
        holds = "holds" if held.get("control " + control["name"]) else "FAILS"
        lines.append(f"Control {control['name']} ({control['kind']}): {numbers}, {holds} "
                     f"[{at}/payload/controls/{index}]")
    lines.append(f"Inputs: {len(man.get('inputs', {}))} listed, {len(man.get('inputs_read', []))} opened during the "
                 f"run; runs in the ledger: {len(runner.runs(results, name))} [{at}/manifest/inputs_read]")
    limits = [text for flag, text in ((man["data_kind"] == "synthetic", "synthetic data shows the machinery works"),
                                      (man.get("run_kind") == "pilot", "a pilot backs no claim")) if flag]
    return "\n".join(lines + (["Not evidence: " + "; ".join(limits)] if limits else [])) + "\n"

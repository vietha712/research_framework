"""Run experiments, verify stored results and export paper numbers. Result files are written only here."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import pkgutil
import subprocess
import sys
import tomllib
from importlib import metadata
from pathlib import Path

from harness import project

DECIMALS = 6
RUN_KINDS = ("pilot", "confirmatory")
MAX_COMMENT_SHARE = 0.30
NUMBERS = "generated/numbers.tex"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _table(directory: Path):
    path = directory / "pyproject.toml"
    return tomllib.loads(path.read_text()).get("tool", {}).get("harness") if path.exists() else None


def project_root() -> Path:
    """Nearest directory at or above the working directory whose `pyproject.toml` has a `[tool.harness]` table."""
    here = Path.cwd().resolve()
    for directory in (here, *here.parents):
        if _table(directory) is not None:
            return directory
    raise SystemExit("no pyproject.toml with a [tool.harness] table at or above " + str(here))


def config(root: Path) -> dict:
    """The `[tool.harness]` table of the project at `root`, with the default comment limit filled in."""
    return {"max_comment_share": MAX_COMMENT_SHARE, **_table(root)}


def registry() -> dict:
    """Every module of the project's `experiments` package, by name."""
    root = str(project_root())
    if root not in sys.path:
        sys.path.insert(0, root)
    package = importlib.import_module("experiments")
    return {m.name: importlib.import_module(f"experiments.{m.name}") for m in pkgutil.iter_modules(package.__path__)}


def _tree_sha(root: Path, directories) -> str:
    files = sorted(p for d in directories for p in (root / d).rglob("*.py"))
    return _sha(b"".join(str(p.relative_to(root)).encode() + p.read_bytes() for p in files))


def code_sha() -> str:
    root = project_root()
    return _tree_sha(root, config(root)["code"])


def environment_sha() -> str:
    """Hash of the Python minor version, the installed version of every pinned requirement and the harness source."""
    lines = (project_root() / "requirements.txt").read_text().split()
    pins = sorted(line.split("==")[0] for line in lines if "==" in line)
    python = f"python=={sys.version_info.major}.{sys.version_info.minor}"
    harness = f"harness=={_tree_sha(Path(__file__).parent, ['.'])}"
    return _sha(" ".join([python, harness, *(f"{p}=={metadata.version(p)}" for p in pins)]).encode())


def _clean(obj):
    """Plain JSON with floats rounded, so that a rerun compares exactly."""
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (bool, str)) or obj is None:
        return obj
    if hasattr(obj, "item"):
        obj = obj.item()
    if isinstance(obj, float):
        return round(obj, DECIMALS) if math.isfinite(obj) else None
    return obj


def _payload_sha(payload) -> str:
    return _sha(json.dumps(payload, sort_keys=True).encode())


def _git(*args) -> str:
    return subprocess.run(["git", *args], cwd=project_root(), capture_output=True, text=True).stdout.strip()


def run(name: str, protocol: Path, results: Path) -> Path:
    module, root = registry()[name], project_root()
    if module.RUN_KIND not in RUN_KINDS:
        raise ValueError(f"{name}: RUN_KIND must be one of {RUN_KINDS}")
    inputs = {str(path): _sha((root / path).read_bytes()) for path in getattr(module, "INPUTS", ())}
    payload = _clean(module.run(json.loads(protocol.read_text())))
    doc = {"manifest": {"experiment": name, "data_kind": module.DATA_KIND, "run_kind": module.RUN_KIND,
                        "inputs": inputs,
                        "protocol_sha256": _sha(protocol.read_bytes()), "code_sha256": code_sha(),
                        "environment_sha256": environment_sha(), "payload_sha256": _payload_sha(payload),
                        "git_commit": _git("rev-parse", "HEAD"), "git_dirty": bool(_git("status", "--porcelain"))},
           "payload": payload}
    results.mkdir(exist_ok=True)
    out = results / f"{name}.json"
    out.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    return out


def _control_ok(c: dict, limits: dict) -> bool:
    if c["kind"] == "binomial":
        p = c["expected"]
        return abs(c["hits"] - c["n"] * p) <= limits["z_max"] * math.sqrt(c["n"] * p * (1 - p))
    if c["kind"] == "min":
        return c["value"] >= limits["oracle_min"]
    if c["kind"] == "zero_mean":
        return abs(c["mean"]) <= limits["z_max"] * c["se"]
    return False


def _inputs_ok(inputs) -> bool:
    root = project_root()
    return inputs is not None and all(
        (root / path).is_file() and _sha((root / path).read_bytes()) == sha for path, sha in inputs.items())


def _lookup(tree, path):
    for key in path:
        tree = tree.get(key) if isinstance(tree, dict) else None
    return tree


def assess(protocol: Path, results: Path, claims: Path, rerun: bool = True) -> tuple:
    """Return (checks, numbers): checks are (label, passed, detail); numbers are those of backed claims."""
    proto_bytes = protocol.read_bytes()
    proto = json.loads(proto_bytes)
    experiments = registry()
    allowed = set(proto["hypotheses"]) | set(proto["gates"])
    checks, docs, numbers = [], {}, {}
    frozen = protocol.with_name("FROZEN.sha256")
    if frozen.exists():
        checks.append(("protocol matches frozen hash", frozen.read_text().split()[0] == _sha(proto_bytes), ""))
    for path in sorted(results.glob("*.json")):
        name = path.stem
        if name not in experiments:
            checks.append((f"{name}: produced by a registered experiment", False, "unknown file"))
            continue
        doc = json.loads(path.read_text())
        man, payload = doc["manifest"], doc["payload"]
        docs[name] = doc
        checks.append((f"{name}: payload untouched", man["payload_sha256"] == _payload_sha(payload), ""))
        checks.append((f"{name}: protocol unchanged since run", man["protocol_sha256"] == _sha(proto_bytes), ""))
        checks.append((f"{name}: code unchanged since run", man["code_sha256"] == code_sha(), ""))
        checks.append((f"{name}: environment unchanged since run",
                       man.get("environment_sha256") == environment_sha(), ""))
        checks.append((f"{name}: inputs unchanged since run", _inputs_ok(man.get("inputs")), ""))
        if rerun:
            checks.append((f"{name}: rerun reproduces payload", _clean(experiments[name].run(proto)) == payload, ""))
        checks.append((f"{name}: verdicts are protocol hypotheses or gates", set(payload["verdicts"]) <= allowed, ""))
        for c in payload.get("controls", []):
            checks.append((f"{name}: control {c['name']}", _control_ok(c, proto["controls"]), ""))
    fresh = {n for n in docs if all(ok for label, ok, _ in checks if label.startswith(n + ":"))}
    for claim in json.loads(claims.read_text()):
        doc = docs.get(claim["result"])
        verdict = _lookup(doc["payload"]["verdicts"], claim["verdict"]) if doc else None
        man = doc["manifest"] if doc else {}
        backed = (claim["result"] in fresh and verdict == "supported"
                  and man["data_kind"] == claim["needs_data"] and man.get("run_kind") == "confirmatory")
        detail = "backed" if backed else (f"unbacked (verdict={verdict}, data={man.get('data_kind')}, "
                                          f"run={man.get('run_kind')})")
        checks.append((f"claim {claim['id']}: not in paper unless backed", backed or not claim["in_paper"], detail))
        if backed:
            numbers.update({macro: _lookup(doc["payload"], path) for macro, path in claim.get("numbers", {}).items()})
    return checks, numbers


def render_numbers(numbers: dict) -> str:
    """One LaTeX macro per number; a number that is missing gets none, so a paper that uses it does not compile."""
    lines = ["% written by `python -m harness paper`\n"]
    for macro, value in sorted(numbers.items()):
        if not macro.isalpha():
            raise ValueError(f"macro name {macro!r} must be letters only")
        if value is not None:
            lines.append(f"\\newcommand{{\\{macro}}}{{{value}}}\n")
    return "".join(lines)


def verify(protocol: Path, results: Path, claims: Path, rerun: bool = True) -> list:
    """Return (check, passed, detail) triples; any False means the results cannot be cited."""
    checks, numbers = assess(protocol, results, claims, rerun)
    target = claims.parent / NUMBERS
    stored = target.read_text() if target.exists() else render_numbers({})
    return checks + [("paper numbers match backed claims", stored == render_numbers(numbers), "")]


def export(protocol: Path, results: Path, claims: Path) -> Path:
    """Write the macro file for the numbers of backed claims."""
    target = claims.parent / NUMBERS
    target.parent.mkdir(exist_ok=True)
    target.write_text(render_numbers(assess(protocol, results, claims)[1]))
    return target


def main(argv=None, root: Path | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m harness")
    ap.add_argument("command", choices=["init", "check", "run", "verify", "paper"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("--no-rerun", action="store_true")
    args = ap.parse_args(argv)
    if args.command == "init":
        for path in project.install(root or Path.cwd()):
            print("wrote", path)
        return 0
    root = root or project_root()
    if args.command == "check":
        problems = project.check(root)
        print("\n".join(problems) if problems else "no problems")
        return 1 if problems else 0
    protocol, results, claims = root / "protocol/protocol.json", root / "results", root / "paper/claims.json"
    if args.command == "run":
        if args.name and args.name not in registry():
            ap.error(f"unknown experiment {args.name!r}; choose from {sorted(registry())}")
        for name in [args.name] if args.name else sorted(registry()):
            print("wrote", run(name, protocol, results).relative_to(root))
        return 0
    if args.command == "paper":
        print("wrote", export(protocol, results, claims).relative_to(root))
        return 0
    checks = verify(protocol, results, claims, rerun=not args.no_rerun)
    for label, ok, detail in checks:
        print("PASS" if ok else "FAIL", label, f"[{detail}]" if detail else "")
    return 0 if all(ok for _, ok, _ in checks) else 1

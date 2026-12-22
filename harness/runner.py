"""Run experiments, verify stored results and export paper numbers. Result files are written only here."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import operator
import pkgutil
import re
import subprocess
import sys
import tomllib
from importlib import metadata
from pathlib import Path

from harness import mlsec, observe, project

DECIMALS = 6
RUN_KINDS = ("pilot", "confirmatory")
MAX_COMMENT_SHARE = 0.30
NUMBERS = "generated/numbers.tex"
DATA_KINDS = ("synthetic", "real")
VERDICTS = ("supported", "refuted", "not_tested")
CONTROL_KINDS = ("binomial", "min", "zero_mean")
OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
LEDGER = "ledger.jsonl"
TYPED = "typed.json"
NUMBER = re.compile(r"\\num\{\s*(-?\d+(?:\.\d+)?)\s*\}"
                    r"|(?<![\w.\\{/-])(\d+\.\d+)(?![\w}.]|\\[a-z])|(\d+(?:\.\d+)?)\s*\\%")
LEDGER_KEYS = ("experiment", "data_kind", "run_kind", "payload_sha256", "protocol_sha256", "code_sha256",
               "design_sha256", "module_sha256")
HISTORY = re.compile(
    r"\b\d{4}-\d{2}-\d{2}\b|\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b"
    r"|\b(results|design|experiments|protocol)/\w"
    r"|\b(change ?log|amend(ed|ment)|draft-\d|re-?ran|re-?run|previously|originally|initially|at first"
    r"|in an earlier (version|draft)|was (renamed|replaced|moved|dropped)|we (then |later )?decided"
    r"|after (the|a) review"
    r"|harness|ledger|manifest hash|pilot run|commit)\b", re.I)
EXEMPT_SECTIONS = re.compile(r"artifact|reproducib|deviation|availability", re.I)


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


def _design_sha(root: Path, name: str) -> str:
    record = root / "design" / f"{name}.md"
    if not record.exists():
        return ""
    plan, changes, later = record.read_text().partition("\n## Changes")
    _, heading, after = later.partition("\n## ")
    return _sha((plan + ("\n" if changes else "") + ("## " + after if heading else "")).encode())


def _module_sha(root: Path, name: str) -> str:
    module = root / "experiments" / f"{name}.py"
    return _sha(module.read_bytes()) if module.exists() else ""


def _ledger(results: Path) -> list:
    path = results / LEDGER
    return path.read_text().splitlines() if path.exists() else []


def runs(results: Path, name: str) -> list:
    """The ledger lines of experiment `name`, oldest first."""
    return [entry for entry in map(json.loads, _ledger(results)) if entry["experiment"] == name]


def ledger_problems(results: Path) -> list:
    """Every ledger line that does not carry the hash of the line before it."""
    lines = _ledger(results)
    return [f"ledger line {i + 1}: does not follow the line before it" for i, line in enumerate(lines)
            if json.loads(line).get("previous") != (_sha(lines[i - 1].encode()) if i else "")]


def plan_problems(root: Path, results: Path, name: str) -> list:
    """What the design record of `name` owes when it differs from the one its last run was made under."""
    last = runs(results, name)[-1:]
    record = root / "design" / f"{name}.md"
    return [problem for what, key, current in (("design", "design_sha256", _design_sha(root, name)),
                                               ("module", "module_sha256", _module_sha(root, name)))
            for problem in _owed(record, name, what, last[0].get(key, "") if last else "", current)]


def _owed(record: Path, name: str, what: str, earlier: str, current: str) -> list:
    if not earlier or earlier == current:
        return []
    section = (record.read_text() if record.exists() else "").partition("\n## Changes")[2].partition("\n## ")[0]
    entry = rf"^- \d{{4}}-\d{{2}}-\d{{2}} (amendment|deviation) {earlier[:12]}: \S"
    return [] if re.search(entry, section, re.M) else [
        f"{name}: {what} changed since its last run; add to `## Changes` in design/{name}.md a line "
        f"`- YYYY-MM-DD amendment|deviation {earlier[:12]}: rationale`"]


def _execute(name: str, module, proto: dict, root: Path, results: Path) -> tuple:
    """The cleaned payload of one execution and the listed inputs it opened; raises on a breach of HAR-17 or HAR-20."""
    cfg = config(root)
    listed = list(getattr(module, "INPUTS", ()))
    declared = {observe.relative(root, path): path for path in listed}
    splits = root / cfg["splits"] if cfg.get("splits") else None
    blocked = mlsec.test_items(splits) if splits and splits.is_file() and module.RUN_KIND == "pilot" else set()
    for item in blocked:
        if observe.relative(root, item) in declared:
            raise PermissionError(f"{name}: pilot INPUTS cannot include test item {item}")
    if module.DATA_KIND == "real" and not listed:
        raise PermissionError(f"{name}: real data needs INPUTS")
    with observe.watch(root, (results, root / "paper/generated")) as seen, mlsec.pilot_guard(root, blocked):
        payload = _clean(module.run(proto))
    allowed = set(declared) | {"protocol/protocol.json", cfg.get("splits")}
    inside = {kind: sorted(p for p in seen[kind] if not p.startswith("..")) for kind in seen}
    if set(inside["reads"]) - allowed:
        raise PermissionError(f"{name}: read files that are not in INPUTS: {sorted(set(inside['reads']) - allowed)}")
    if inside["writes"]:
        raise PermissionError(f"{name}: wrote files inside the project: {inside['writes']}")
    opened = sorted(path for key, path in declared.items() if key in seen["reads"])
    if module.DATA_KIND == "real" and not opened:
        raise PermissionError(f"{name}: real data, but none of its INPUTS was opened")
    return payload, opened


def run(name: str, protocol: Path, results: Path) -> Path:
    module, root = registry()[name], project_root()
    if module.RUN_KIND not in RUN_KINDS:
        raise ValueError(f"{name}: RUN_KIND must be one of {RUN_KINDS}")
    if module.DATA_KIND not in DATA_KINDS:
        raise ValueError(f"{name}: DATA_KIND must be one of {DATA_KINDS}")
    if plan_problems(root, results, name):
        raise PermissionError("; ".join(plan_problems(root, results, name)))
    splits = root / config(root)["splits"] if config(root).get("splits") else None
    inputs = {str(path): _sha((root / path).read_bytes()) for path in getattr(module, "INPUTS", ())}
    payload, opened = _execute(name, module, json.loads(protocol.read_text()), root, results)
    manifest = {"experiment": name, "data_kind": module.DATA_KIND, "run_kind": module.RUN_KIND,
                "inputs": inputs, "inputs_read": opened, "design_sha256": _design_sha(root, name),
                "module_sha256": _module_sha(root, name),
                "protocol_sha256": _sha(protocol.read_bytes()), "code_sha256": code_sha(),
                "environment_sha256": environment_sha(), "payload_sha256": _payload_sha(payload),
                "git_commit": _git("rev-parse", "HEAD"), "git_dirty": bool(_git("status", "--porcelain"))}
    if splits and splits.is_file():
        manifest["splits_sha256"] = _sha(splits.read_bytes())
    results.mkdir(exist_ok=True)
    lines = _ledger(results)
    entry = {**{key: manifest[key] for key in LEDGER_KEYS}, "previous": _sha(lines[-1].encode()) if lines else ""}
    with (results / LEDGER).open("a") as ledger:
        ledger.write(json.dumps(entry, sort_keys=True) + "\n")
    out = results / f"{name}.json"
    out.write_text(json.dumps({"manifest": manifest, "payload": payload}, indent=1, sort_keys=True) + "\n")
    return out


def _leaves(tree, path=()):
    """(path, leaf) for every leaf of a verdict or evidence tree; an evidence leaf is the dict that holds `op`."""
    if isinstance(tree, dict) and "op" not in tree:
        for key, value in tree.items():
            yield from _leaves(value, (*path, key))
    else:
        yield path, tree


def derive(leaf: dict, proto: dict) -> str:
    """The verdict that follows from an evidence leaf and the protocol threshold it names."""
    threshold = _lookup(proto, leaf.get("threshold", ()))
    if leaf.get("op") not in OPS:
        raise ValueError(f"operator {leaf.get('op')!r} is not one of {', '.join(OPS)}")
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise ValueError(f"protocol has no number at {'.'.join(map(str, leaf.get('threshold', ())))}")
    if isinstance(leaf.get("n"), bool) or not isinstance(leaf.get("n"), int) or leaf["n"] < 1:
        raise ValueError("evidence needs n, the number of units behind the value")
    if leaf.get("tested") is False or leaf.get("value") is None:
        return "not_tested"
    return "supported" if OPS[leaf["op"]](leaf["value"], threshold) else "refuted"


def shape_problems(manifest: dict, payload: dict) -> list:
    """What a payload lacks to be judged: known verdict values, the three control kinds, inputs for real data."""
    out = [f"verdict {'/'.join(path)} is {leaf!r}, not one of {', '.join(VERDICTS)}"
           for path, leaf in _leaves(payload.get("verdicts", {})) if leaf not in VERDICTS]
    kinds = {c.get("kind") for c in payload.get("controls", ())}
    out += [f"no {kind} control" for kind in CONTROL_KINDS if kind not in kinds]
    if manifest.get("data_kind") == "real" and not manifest.get("inputs"):
        out.append("real data without inputs")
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


def _result_checks(name: str, doc: dict, proto: dict, results: Path, current: dict) -> list:
    man, payload = doc["manifest"], doc["payload"]
    history = runs(results, name)
    checks = [("payload untouched", man["payload_sha256"] == _payload_sha(payload), ""),
              ("written by run (last ledger line)",
               bool(history) and history[-1]["payload_sha256"] == man["payload_sha256"], ""),
              ("protocol unchanged since run", man["protocol_sha256"] == current["protocol"], ""),
              ("code unchanged since run", man["code_sha256"] == current["code"], ""),
              ("environment unchanged since run", man.get("environment_sha256") == current["environment"], ""),
              ("design unchanged since run", man.get("design_sha256") == _design_sha(current["root"], name), ""),
              ("inputs unchanged since run", _inputs_ok(man.get("inputs")), "")]
    if current["splits"] is not None:
        checks.append(("splits unchanged since run", man.get("splits_sha256") == current["splits"], ""))
    if man.get("run_kind") == "confirmatory":
        relabelled = any(r["payload_sha256"] == man["payload_sha256"] and r["run_kind"] == "pilot" for r in history)
        checks.append(("not a relabelled pilot", not relabelled, ""))
    checks.append(("verdicts are protocol hypotheses or gates", set(payload["verdicts"]) <= current["allowed"], ""))
    checks += [(problem, False, "") for problem in shape_problems(man, payload)]
    for path, leaf in _leaves(payload.get("evidence", {})):
        try:
            ok, detail = derive(leaf, proto) == _lookup(payload["verdicts"], path), ""
        except ValueError as problem:
            ok, detail = False, str(problem)
        checks.append((f"verdict {'/'.join(path)} follows from its evidence", ok, detail))
    checks += [(f"control {c['name']}", _control_ok(c, proto["controls"]), "") for c in payload.get("controls", [])]
    if current["mlsec"]:
        checks += [(f"mlsec {problem}", False, "") for problem in mlsec.result_problems(man, payload)]
    return checks


def _rerun_check(name: str, module, proto: dict, root: Path, results: Path, payload: dict) -> tuple:
    try:
        return "rerun reproduces payload", _execute(name, module, proto, root, results)[0] == payload, ""
    except Exception as problem:  # noqa: BLE001
        return "rerun reproduces payload", False, str(problem)


def assess(protocol: Path, results: Path, claims: Path, rerun: bool = True) -> tuple:
    """Return (checks, numbers): checks are (label, passed, detail); numbers are those of backed claims."""
    proto_bytes = protocol.read_bytes()
    proto = json.loads(proto_bytes)
    root = project_root()
    cfg = config(root)
    splits = root / cfg["splits"] if cfg.get("splits") else None
    current = {"root": root, "protocol": _sha(proto_bytes), "code": code_sha(), "environment": environment_sha(),
               "splits": _sha(splits.read_bytes()) if splits and splits.is_file() else None,
               "allowed": set(proto["hypotheses"]) | set(proto["gates"]), "mlsec": cfg.get("mlsec")}
    experiments = registry()
    checks, docs, numbers = [], {}, {}
    frozen = protocol.with_name("FROZEN.sha256")
    if frozen.exists():
        checks.append(("protocol matches frozen hash", frozen.read_text().split()[0] == current["protocol"], ""))
    chain = ledger_problems(results)
    checks += [(problem, False, "") for problem in chain]
    for path in sorted(results.glob("*.json")):
        name = path.stem
        if name not in experiments:
            checks.append((f"{name}: produced by a registered experiment", False, "unknown file"))
            continue
        docs[name] = json.loads(path.read_text())
        found = _result_checks(name, docs[name], proto, results, current)
        if rerun:
            found.append(_rerun_check(name, experiments[name], proto, root, results, docs[name]["payload"]))
        checks += [(f"{name}: {label}", ok, detail) for label, ok, detail in found]
    fresh = {n for n in docs if not chain and all(ok for label, ok, _ in checks if label.startswith(n + ":"))}
    for claim in json.loads(claims.read_text()):
        doc = docs.get(claim["result"])
        verdict = _lookup(doc["payload"]["verdicts"], claim["verdict"]) if doc else None
        evidence = _lookup(doc["payload"].get("evidence", {}), claim["verdict"]) if doc else None
        derived = isinstance(evidence, dict) and "op" in evidence
        man = doc["manifest"] if doc else {}
        expects = claim.get("expects", "supported")
        backed = (claim["result"] in fresh and verdict == expects and expects in VERDICTS and derived
                  and man["data_kind"] == claim["needs_data"] and man.get("run_kind") == "confirmatory")
        detail = "backed" if backed else (f"unbacked (verdict={verdict}, evidence={'yes' if derived else 'no'}, "
                                          f"data={man.get('data_kind')}, run={man.get('run_kind')})")
        checks.append((f"claim {claim['id']}: not in paper unless backed", backed or not claim["in_paper"], detail))
        if backed:
            numbers.update({macro: _lookup(doc["payload"], path) for macro, path in claim.get("numbers", {}).items()})
    reported = [c for c in json.loads(claims.read_text()) if c["in_paper"]]
    for name in sorted({c["result"] for c in reported} & set(docs)):
        named = {tuple(c["verdict"]) for c in reported if c["result"] == name}
        left = ["/".join(path) for path, _ in _leaves(docs[name]["payload"]["verdicts"]) if path not in named]
        checks.append((f"paper reports every verdict of {name}", not left, ", ".join(left)))
    return checks, numbers


def _numbers(tree) -> set:
    if isinstance(tree, dict):
        tree = list(tree.values())
    if isinstance(tree, list):
        return set().union(*map(_numbers, tree))
    return {float(tree)} if isinstance(tree, (int, float)) and not isinstance(tree, bool) else set()


def typed_number_problems(paper: Path, proto: dict) -> list:
    """Numbers typed into the LaTeX sources that are neither protocol values nor declared in `typed.json`."""
    declared = json.loads((paper / TYPED).read_text()) if (paper / TYPED).exists() else {}
    allowed = _numbers(proto) | {float(key) for key in declared}
    out = []
    for path in sorted(paper.glob("*.tex")):
        text = re.sub(r"(?<!\\)%.*", "", path.read_text())
        found = {next(g for g in groups if g) for groups in NUMBER.findall(text)}
        out += [f"{path.name}: typed number {n} is neither a protocol value nor declared in {TYPED}"
                for n in sorted(found, key=float) if float(n) not in allowed]
    return out


def prose_problems(paper: Path) -> list:
    """`file:line` of paper text that tells the history of the project instead of stating a result."""
    out = []
    for path in sorted(paper.glob("*.tex")):
        exempt = False
        for number, line in enumerate(path.read_text().splitlines(), 1):
            heading = re.search(r"\\(?:sub)*section\*?\{([^}]*)\}", line)
            exempt = bool(EXEMPT_SECTIONS.search(heading[1])) if heading else exempt
            text = re.sub(r"\\(?:cite\w*|ref|label|input|includegraphics|url|href)(?:\[[^\]]*\])?\{[^}]*\}", "",
                          re.sub(r"(?<!\\)%.*", "", line))
            found = None if exempt else HISTORY.search(text)
            if found:
                out.append(f"{path.name}:{number}: reads as project history, not as a result: {found[0]!r}")
    return out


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
    typed = [(problem, False, "") for problem in typed_number_problems(claims.parent, json.loads(protocol.read_text()))]
    typed += [(problem, False, "") for problem in prose_problems(claims.parent)]
    return checks + [("paper numbers match backed claims", stored == render_numbers(numbers), ""), *typed]


def export(protocol: Path, results: Path, claims: Path) -> Path:
    """Write the macro file for the numbers of backed claims."""
    target = claims.parent / NUMBERS
    target.parent.mkdir(exist_ok=True)
    target.write_text(render_numbers(assess(protocol, results, claims)[1]))
    return target


def main(argv=None, root: Path | None = None) -> int:
    from harness import flow, hooks
    ap = argparse.ArgumentParser(prog="python -m harness")
    ap.add_argument("command", choices=["init", "check", "run", "verify", "paper", "status", "report", "hook"])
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
    if args.command == "hook":
        print(hooks.respond(json.load(sys.stdin), root), end="")
        return 0
    if args.command == "status":
        print(flow.status(root), end="")
        return 0
    if args.command == "report":
        names = [args.name] if args.name else sorted(p.stem for p in results.glob("*.json"))
        print("\n".join(flow.report(root, name) for name in names), end="")
        return 0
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

"""Install the managed files into a project and report what is wrong with a project."""
from __future__ import annotations

import json
import re
from pathlib import Path

from harness import findings, mlsec, refs, runner, trace, vision

TEMPLATES = Path(__file__).parent / "templates"
SEED = Path(__file__).parent / "seed"
BLOCK = re.compile(r"<!-- harness:begin -->.*?<!-- harness:end -->\n", re.S)
RULES, AGY_RULES, SETTINGS, AGY_HOOKS = "CLAUDE.md", "AGENTS.md", ".claude/settings.json", ".agents/hooks.json"
MIN_LINES = 20


def _target(template: Path) -> str:
    return str(template.relative_to(TEMPLATES)).replace("dot-", ".", 1)


def _rules(current: str) -> str:
    block = f"<!-- harness:begin -->\n{(TEMPLATES / RULES).read_text()}<!-- harness:end -->\n"
    return BLOCK.sub(lambda _: block, current) if BLOCK.search(current) else block + ("\n" + current if current else "")


def _settings(current: str) -> str:
    merged = json.loads(current or "{}")
    permissions = merged.setdefault("permissions", {})
    template = json.loads((TEMPLATES / "dot-claude/settings.json").read_text())
    for kind, rules in template["permissions"].items():
        permissions[kind] = permissions.get(kind, []) + [r for r in rules if r not in permissions.get(kind, [])]
    hooks = merged.setdefault("hooks", {})
    for event, groups in template["hooks"].items():
        hooks[event] = hooks.get(event, []) + [g for g in groups if g not in hooks.get(event, [])]
    return json.dumps(merged, indent=2) + "\n"


def _agy_hooks(current: str) -> str:
    merged = json.loads(current or "{}")
    template = json.loads((TEMPLATES / "dot-agents/hooks.json").read_text())
    for name, cfg in template.items():
        merged[name] = cfg
    return json.dumps(merged, indent=2) + "\n"


def _wanted(root: Path) -> dict:
    """Content `install` would write, by path relative to the project."""
    wanted = {}
    for template in sorted(p for p in TEMPLATES.rglob("*") if p.is_file()):
        target = _target(template)
        current = (root / target).read_text() if (root / target).exists() else ""
        merge = {RULES: _rules, SETTINGS: _settings, AGY_HOOKS: _agy_hooks}.get(target)
        wanted[target] = merge(current) if merge else template.read_text()
        if target.startswith(".claude/skills/"):
            wanted[".agents/" + target.removeprefix(".claude/")] = template.read_text()
    agy_current = (root / AGY_RULES).read_text() if (root / AGY_RULES).exists() else ""
    wanted[AGY_RULES] = _rules(agy_current)
    return dict(sorted(wanted.items()))


def stale(root: Path) -> list:
    """Managed files of the project that differ from what `install` would write."""
    return [f"{target}: differs from the installed harness, run `python -m harness init`"
            for target, text in _wanted(root).items()
            if not (root / target).exists() or (root / target).read_text() != text]


def install(root: Path) -> list:
    """Write every managed file that is missing or stale and return their paths."""
    written = []
    seeds = {str(p.relative_to(SEED)): p.read_text() for p in sorted(SEED.rglob("*")) if p.is_file()}
    for target, text in {**_wanted(root), **seeds}.items():
        path = root / target
        if not path.exists() or (target not in seeds and path.read_text() != text):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            written.append(target)
    return written


def check(root: Path) -> list:
    """Broken trace links, incomplete designs, files over the comment limit, stale managed files, vision problems."""
    cfg = runner.config(root)
    protocol = root / "protocol/protocol.json"
    proto = json.loads(protocol.read_text()) if protocol.exists() else {}
    out = trace.problems(root, cfg["spec"])
    out += trace.design_problems(root, set(proto.get("hypotheses", {})) | set(proto.get("gates", {})))
    for path in sorted(p for d in cfg["code"] for p in (root / d).rglob("*.py")):
        text = path.read_text()
        out += [f"{path.relative_to(root)}:{problem}" for problem in trace.comment_problems(text)]
        if len([line for line in text.splitlines() if line.strip()]) >= MIN_LINES:
            share = trace.comment_share(text)
            if share > cfg["max_comment_share"]:
                out.append(f"{path.relative_to(root)}: comment share {share:.2f} over {cfg['max_comment_share']}")
    out += trace.harness_imports(root, cfg["code"]) if root != runner.Path(__file__).parents[1] else []
    out += trace.protocol_links(root, proto) + refs.problems(root) + findings.problems(root)
    out += [problem for problem in runner.rule_problems(proto) if "cannot resolve" in problem]
    extra = vision.problems(root, cfg["vision"]) if "vision" in cfg else []
    if "splits" in cfg:
        extra += mlsec.split_problems(root, cfg["splits"])
    if cfg.get("mlsec"):
        extra += mlsec.pitfall_problems(root)
    return out + stale(root) + extra

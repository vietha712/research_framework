"""Answer Claude Code hook events: start a session from the project's status and refuse edits that skip a stage."""
from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

from harness import flow, observe, runner

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
GUARDED = r"(results/|paper/generated/|protocol/FROZEN\.sha256)"
WRITES = re.compile(
    rf">>?\s*[\"']?[^\s;|&>]*{GUARDED}"
    rf"|\b(rm|mv|tee|truncate|dd|touch|shred|unlink)\b.*{GUARDED}"
    rf"|\bsed\s+(-\w*i|--in-place).*{GUARDED}"
    rf"|\bgit\s+(checkout|restore|reset|clean|stash|rm)\b.*{GUARDED}"
    rf"|\b(cp|rsync|install|ln)\b.*\s[\"']?\S*{GUARDED}\S*\s*$"
    rf"|{GUARDED}.*\b(write_text|write_bytes|json\.dump|unlink|rmtree)\b"
    rf"|\b(write_text|write_bytes|json\.dump|unlink|rmtree)\b.*{GUARDED}", re.S)
SKILLS = (("experiments/", "run-experiment"), ("spec/", "write-code"), ("tests/", "write-code"),
          ("paper/", "write-paper"), ("design/", "design"), ("research_notes/", "survey"),
          ("VISION.md", "research-vision"), ("protocol/", "research-vision"))


ROUTES = (
    ("brainstorm", r"brainstorm|what if|could we|\bideas?\b|new direction|follow-up paper|work on next"),
    ("survey", r"survey|related work|prior work|novelty|literature|baselines?\b|datasets?\b|citation|been done"),
    ("design", r"\bdesign|hypothes[ie]s|threat model|analysis plan|pre-?regist|must be defined"),
    ("write-code", r"implement|refactor|\bbug|\bfix|function\b|\bclass\b|metric|\bspec\b|unit test|\bruff\b"),
    ("run-experiment", r"\bre-?run|\brun\b|experiment|\bpilot|confirmatory|ablation|try (it|this|something)"),
    ("verify-results", r"verif|results?\b|numbers?\b|reproduc|verdict|\bstale|\breport"),
    ("write-paper", r"\bpaper|abstract|introduction|latex|\.tex\b|\bclaims?\b|caption|submission|\bdraft"),
    ("research-vision", r"vision|\bscope|direction|research question|\brq\d|threshold|\bgates?\b|protocol|deadline"),
)


def route(prompt: str) -> list:
    """The skills whose pattern the prompt matches, in the order of the flow."""
    return [skill for skill, pattern in ROUTES if re.search(pattern, prompt, re.I)]


def _answer(**fields) -> str:
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **fields}}) + "\n"


def _deny(reason: str) -> str:
    return _answer(permissionDecision="deny", permissionDecisionReason=reason)


def _edit(event: dict, root: Path) -> str:
    target = event["tool_input"].get("file_path") or event["tool_input"].get("notebook_path") or ""
    path = observe.relative(root, target)
    if re.match(GUARDED, path):
        return _deny(f"{path} is written only by the harness (`python -m harness run` or `paper`), never by hand.")
    module = re.fullmatch(r"experiments/([^_/][^/]*)\.py", path)
    missing = flow.design_gate(root, module[1]) if module else []
    if missing:
        return _deny(f"Stage 3 has no proof yet: design/{module[1]}.md is incomplete ({'; '.join(missing)}). "
                     "Load the `design` skill and complete the record before writing the module.")
    packages = tuple((f"{p}/", "write-code") for p in runner.config(root)["spec"])
    skill = next((s for prefix, s in (*SKILLS, *packages) if path.startswith(prefix)), None)
    marker = Path(tempfile.gettempdir()) / f"harness-{event.get('session_id')}-{skill}"
    if skill is None or (event.get("session_id") and marker.exists()):
        return ""
    marker.touch()
    return _answer(additionalContext=f"{path} is governed by the `{skill}` skill. If it is not loaded in this "
                                     "session, load it with the Skill tool before the next edit and follow it.")


def _bash(event: dict) -> str:
    segments = re.split(r"&&|\|\||[;|\n]", event["tool_input"].get("command", ""))
    hit = next((s.strip() for s in segments if "-m harness" not in s and WRITES.search(s)), None)
    if hit is None:
        return ""
    return _deny(f"`{hit[:120]}` changes a file that only the harness writes (results/, paper/generated/, "
                 "protocol/FROZEN.sha256). Rerun the experiment with `python -m harness run <name>` or report "
                 "the failure; read results with `python -m harness report <name>`.")


def respond(event: dict, root: Path) -> str:
    """The text to print in answer to one hook event."""
    kind, tool = event.get("hook_event_name"), event.get("tool_name")
    if kind == "SessionStart":
        return flow.status(root)
    if kind == "UserPromptSubmit":
        skills = route(event.get("prompt", ""))
        return (f"Skill router (harness): this request matches {', '.join(f'`{s}`' for s in skills)}. Load each "
                "with the Skill tool before any other tool call and follow it. `python -m harness status` says "
                "which stage each experiment has proof for.\n") if skills else ""
    if kind == "PreToolUse" and tool in EDIT_TOOLS:
        return _edit(event, root)
    if kind == "PreToolUse" and tool == "Bash":
        return _bash(event)
    return ""

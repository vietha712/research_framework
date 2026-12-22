"""Answer Claude Code hook events: start a session from the project's status and refuse edits that skip a stage."""
from __future__ import annotations

import json
import re
import tempfile
import time
from pathlib import Path

from harness import flow, observe, project, runner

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


NOT_A_REQUEST = re.compile(r"<task-notification>|\[SYSTEM NOTIFICATION")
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
    if NOT_A_REQUEST.search(prompt):
        return []
    return [skill for skill, pattern in ROUTES if re.search(pattern, prompt, re.I)]


QUANTITY = re.compile(r"(?<![\w./-])(\d+\.\d+|\d+(?=\s?%))(?![\w.]*\d)(\s?%)?")
PATHS = re.compile(r"\S+\.[a-z]{2,5}(:\d+)?\b|#\S+")
REVIEWED = ("spec", "tests", "design")
COOLDOWN_SECONDS = 60
MAX_ROUTED = 3


def _located(token: str, percent: bool, known: set) -> bool:
    digits = len(token.partition(".")[2])
    return any(round(k, digits) == float(token) or (percent and round(k * 100, digits) == float(token)) for k in known)


def handover(message: str, root: Path) -> list:
    """What the last message of a turn, and the work behind it, still lack before they are handed over."""
    protocol, results, _ = flow._paths(root)
    proto = json.loads(protocol.read_text()) if protocol.exists() else {}
    stems = {p.stem for p in results.glob("*.json")} | {p.stem for p in (root / "design").glob("*.md")}
    names = stems | {s.split("_")[0] for s in stems} | set(proto.get("hypotheses", {})) | set(proto.get("gates", {}))
    subject = re.compile(r"\b(" + "|".join(map(re.escape, sorted(names))) + r")\b", re.I) if names else None
    claims = [line for line in message.splitlines() if subject and subject.search(line)
              and QUANTITY.search(PATHS.sub("", line))]
    known = runner._numbers(proto).union(*(runner._numbers(json.loads(p.read_text())) for p in results.glob("*.json")))
    out = [f"`{m[0]}{m[1].strip()}` in \"{line.strip()[:80]}\" is in no result file and not in the protocol"
           for line in claims for m in QUANTITY.findall(PATHS.sub("", line)) if not _located(m[0], bool(m[1]), known)]
    if claims and not re.search(r"results/\w+\.json", message):
        out.append("the message states results and names no `results/<name>.json`; quote `python -m harness report`")
    touched = runner._git("status", "--porcelain", "--", *runner.config(root)["code"], *REVIEWED)
    return out + (project.check(root) if touched else [])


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
    recent = Path(tempfile.gettempdir()) / f"harness-{event.get('session_id')}-stop"
    cooling = (bool(event.get("session_id")) and recent.exists()
               and time.time() - recent.stat().st_mtime < COOLDOWN_SECONDS)
    if kind == "Stop" and not event.get("stop_hook_active") and not cooling:
        lacking = handover(event.get("last_assistant_message", ""), root)
        if lacking:
            recent.touch()
        reason = ("Not ready to hand over. Fix each item or say plainly that it is open, with its location:\n- "
                  + "\n- ".join(lacking[:12]))
        return json.dumps({"decision": "block", "reason": reason}) + "\n" if lacking else ""
    if kind == "UserPromptSubmit":
        skills = route(event.get("prompt", ""))
        if len(skills) > MAX_ROUTED:
            return (f"Skill router (harness): this request touches {len(skills)} stages. Run `python -m harness "
                    "status`, name the stage the request is at, and load that stage's skill first.\n")
        return (f"Skill router (harness): this request matches {', '.join(f'`{s}`' for s in skills)}. Load each "
                "with the Skill tool before any other tool call and follow it. `python -m harness status` says "
                "which stage each experiment has proof for.\n") if skills else ""
    if kind == "PreToolUse" and tool in EDIT_TOOLS:
        return _edit(event, root)
    if kind == "PreToolUse" and tool == "Bash":
        return _bash(event)
    return ""

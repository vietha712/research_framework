"""Answer Claude Code hook events: start a session from the project's status and refuse edits that skip a stage."""
from __future__ import annotations

import json
import re
import tempfile
import time
from datetime import date
from pathlib import Path

from harness import findings, flow, observe, project, runner, style, trace

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
AGY_EDIT_TOOLS = ("edit_file", "write_file")
AGY_ASK = ("VISION.md", "protocol/", "tests/", "pyproject.toml", "provenance/", "paper/claims.json", "paper/typed.json")
SKILL_FILE = re.compile(r"(?:\.agents|\.claude)/skills/([^/]+)/SKILL\.md$")
GUARDED = (r"(results/|paper/generated/|protocol/FROZEN\.sha256|design/reviews/|design/audits/"
           r"|harness-[\w-]+-(?:skill|stop))")
REVIEWER = "design-reviewer"
AUDITOR = "escape-auditor"
AUDITS = "design/audits"
SAFE_SCOPE = re.compile(r"^[A-Za-z0-9_.-]+$")
FAULT = re.compile(r"\b(my mistake|a mistake of mine|I was wrong|false (positive|alarm)s?|misfire[ds]?|bypass(es|ed)?"
                   r"|regression|did not hold|should not have)\b", re.I)
BROAD_KILL = re.compile(r"\b(pkill|killall)\b|\bkill\s+(-\w+\s+)*-1\b")
HARNESS = re.compile(r"^(\S*/)?python[\d.]*(\s+-\w+)*\s+-m\s+harness\s+(\w+)")
SHELL_WRITES = re.compile(
    rf">>?\s*[\"']?[^\s;|&>]*{GUARDED}"
    rf"|\b(rm|mv|tee|truncate|dd|touch|shred|unlink)\b.*{GUARDED}"
    rf"|\bsed\s+(-\w*i|--in-place).*{GUARDED}"
    rf"|\bgit\s+(checkout|restore|reset|clean|stash|rm)\b.*{GUARDED}"
    rf"|\b(cp|rsync|install|ln)\b.*\s[\"']?\S*{GUARDED}\S*\s*$", re.S)
CODE_WRITES = re.compile(
    rf"{GUARDED}.*\b(write_text|write_bytes|json\.dump|unlink|rmtree|touch\(\))"
    rf"|\b(write_text|write_bytes|json\.dump|unlink|rmtree)\b.*{GUARDED}"
    rf"|open\([^)]*{GUARDED}[^)]*[\"'][wax+]", re.S)
HEREDOC = re.compile(r"<<-?\s*[\"']?(\w+)[\"']?.*?\n(.*?)\n\1\b", re.S)
SKILLS = (("experiments/", "run-experiment"), ("spec/", "write-code"), ("tests/", "write-code"),
          ("paper/", "write-paper"), ("design/", "design"), ("research_notes/", "survey"),
          ("VISION.md", "research-vision"), ("protocol/", "research-vision"), (findings.REGISTER, "improve"))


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
    ("improve", r"went wrong|mistake|false (positive|alarm)|misfire|bypass|never again|not happen again|regression"
                r"|lesson|self-improv|improve the (harness|framework|workflow)"),
)


def route(prompt: str) -> list:
    """The skills whose pattern the prompt matches, in the order of the flow."""
    if NOT_A_REQUEST.search(prompt):
        return []
    return [skill for skill, pattern in ROUTES if re.search(pattern, prompt, re.I)]


QUANTITY = re.compile(r"(?<![\w./-])(\d+\.\d+|\d+(?=\s?%))(?![\w.]*\d)(\s?%)?")
PATHS = re.compile(r"\S+\.[a-z]{2,5}(:\d+)?\b|#\S+")
REVIEWED = ("spec", "tests", "design")
PROSE = re.compile(r"(paper/.+\.tex|(design|research_notes|docs)/.+\.md|VISION\.md)")
COMMAND_SKILLS = {"run": "run-experiment", "paper": "write-paper"}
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
    fault = FAULT.search(message)
    if fault and not re.search(r"\bF-\d+\b", message):
        out.append(f"the message reports a fault (\"{fault[0]}\") and cites no finding; record it with "
                   f"`python -m harness finding \"<what went wrong>\"` and cite its id")
    out += findings.unresolved(root)
    touched = runner._git("status", "--porcelain", "--", *runner.config(root)["code"], *REVIEWED)
    return out + (project.check(root) if touched else [])


def _answer(event: dict, **fields) -> str:
    return json.dumps({"hookSpecificOutput": {"hookEventName": event["hook_event_name"], **fields}}) + "\n"


def _deny(event: dict, reason: str) -> str:
    return _answer(event, permissionDecision="deny", permissionDecisionReason=reason)


def _marker(event: dict, kind: str) -> Path:
    return Path(tempfile.gettempdir()) / f"harness-{event.get('session_id')}-{kind}"


def _unloaded(event: dict, skills) -> list:
    return [s for s in skills if not _marker(event, f"skill-{s}").exists()]


def _target(event: dict, root: Path) -> str:
    given = event["tool_input"]
    return observe.relative(root, given.get("file_path") or given.get("notebook_path") or "")


def governing(path: str, root: Path) -> list:
    """The skills that must have been invoked in a session before the file at `path` is edited."""
    cfg = runner.config(root)
    prefixes = (*SKILLS, *((f"{package}/", "write-code") for package in cfg["spec"]))
    skill = next((s for prefix, s in prefixes if path.startswith(prefix)), None)
    return [] if skill is None else [skill, *(cfg.get("paper_skills", []) if path.startswith("paper/") else [])]


def _edit(event: dict, root: Path) -> str:
    path = _target(event, root)
    if re.match(GUARDED, path):
        return _deny(event, f"{path} is written only by the harness (`python -m harness run` or `paper`).")
    module = re.fullmatch(r"experiments/([^_/][^/]*)\.py", path)
    missing = flow.design_gate(root, module[1]) if module else []
    if missing:
        return _deny(event, f"Stage 3 has no proof yet: design/{module[1]}.md is incomplete ({'; '.join(missing)}). "
                            "Load the `design` skill and complete the record before writing the module.")
    unloaded = _unloaded(event, governing(path, root))
    if unloaded:
        return _deny(event, f"{path} is governed by {', '.join(f'`{s}`' for s in unloaded)}. Invoke "
                            f"{'it' if len(unloaded) == 1 else 'each'} with the Skill tool, then repeat the edit.")
    ran = runner.runs(root / "results", module[1]) if module else []
    if ran and ran[-1].get("module_sha256"):
        return _answer(event, additionalContext=(
            f"{module[1]} has {len(ran)} run(s) in the ledger. A change to this module is a decision about how its "
            f"hypothesis is tested: before the next run, design/{module[1]}.md needs under `## Changes` the line "
            f"`- YYYY-MM-DD amendment|deviation {ran[-1]['module_sha256'][:12]}: rationale`."))
    return ""


def _bash(event: dict, root: Path) -> str:
    command = event["tool_input"].get("command", "")
    typed = HEREDOC.sub("", command)
    segments = [re.sub(r"^(env\s+|\w+=\S*\s+)+", "", s.strip()) for s in re.split(r"&&|\|\||[;|\n]", typed)]
    started = [HARNESS.match(s) for s in segments]
    hit = next((s for s, harness in zip(segments, started, strict=True)
                if SHELL_WRITES.search(s if harness is None else s.partition("#")[2]) or CODE_WRITES.search(s)), None)
    fed = next((line.strip() for body in HEREDOC.findall(command) for line in body[1].splitlines()
                if CODE_WRITES.search(line)), None)
    hit = hit or fed
    if hit is not None:
        return _deny(event, f"`{hit[:120]}` changes a file that only the harness writes (results/, "
                            "paper/generated/, protocol/FROZEN.sha256). Rerun the experiment with `python -m harness "
                            "run <name>` or report the failure; read results with `python -m harness report <name>`.")
    broad = next((s for s in segments if BROAD_KILL.search(s)), None)
    if broad:
        return _deny(event, f"`{broad[:80]}` stops processes by name or all at once. Stop only a process you "
                            "started, by its process id.")
    needed = [COMMAND_SKILLS[harness[3]] for harness in started if harness and harness[3] in COMMAND_SKILLS]
    if _unloaded(event, needed):
        return _deny(event, f"Invoke the `{_unloaded(event, needed)[0]}` skill with the Skill tool before this "
                            "command.")
    moved = re.match(r"cd\s+[\"']?([^\s\"';&|]+)", typed.strip())
    here = moved is None or Path(root, moved[1]).resolve().is_relative_to(root.resolve())
    problems = project.check(root) if here and re.search(r"\bgit\s+commit\b", command) else []
    if problems:
        return _deny(event, "`python -m harness check` fails; fix before committing:\n- " + "\n- ".join(problems[:20]))
    return ""


def _after(event: dict, root: Path) -> str:
    tool, found = event.get("tool_name"), []
    if tool == "Skill":
        _marker(event, f"skill-{event['tool_input'].get('skill', '').split(':')[-1]}").touch()
    if tool in EDIT_TOOLS:
        path = _target(event, root)
        inside = any(path.startswith(f"{d}/") for d in runner.config(root)["code"])
        if inside and path.endswith(".py") and (root / path).exists():
            found = [f"{path}:{p}" for p in trace.comment_problems((root / path).read_text())]
        if re.fullmatch(r"paper/[^/]+\.tex", path):
            protocol = json.loads((root / "protocol/protocol.json").read_text())
            every = runner.prose_problems(root / "paper") + runner.typed_number_problems(root / "paper", protocol)
            found = [p for p in every if p.startswith(Path(path).name)]
        if PROSE.fullmatch(path) and (root / path).exists():
            found += [f"{path}:{p}" for p in style.problems((root / path).read_text())]
    ran = re.search(r"-m harness run (\w+)", event["tool_input"].get("command", "")) if tool == "Bash" else None
    if ran and (root / "results" / f"{ran[1]}.json").exists():
        return _answer(event, additionalContext="Quote this, with its locations:\n" + flow.report(root, ran[1]))
    return _answer(event, additionalContext="Fix before going on:\n- " + "\n- ".join(found[:20])) if found else ""


def _record_review(message: str, root: Path) -> str:
    head = dict(re.findall(r"^(Experiment|Verdict): (\S+)\s*$", message, re.M))
    name, verdict = head.get("Experiment", ""), head.get("Verdict")
    if not (root / "design" / f"{name}.md").exists() or verdict not in ("accept", "revise"):
        reason = ("End the review with two lines, `Experiment: <name of an existing design record>` and "
                  "`Verdict: accept` or `Verdict: revise`.")
        return json.dumps({"decision": "block", "reason": reason}) + "\n"
    record = root / runner.REVIEWS / f"{name}.md"
    record.parent.mkdir(exist_ok=True)
    record.write_text(f"Reviewed: {runner._design_sha(root, name)}\nVerdict: {verdict}\n\n{message.strip()}\n")
    return ""


def record_audit(message: str, root: Path, today: str | None = None) -> str:
    """Validate an escape-auditor report, write `design/audits/<scope>.md`, and log escapes to `findings.md`."""
    head = dict(re.findall(r"^(Scope|Verdict): (\S+)\s*$", message, re.M))
    scope, verdict = head.get("Scope", ""), head.get("Verdict")
    escapes = [line.strip() for line in re.findall(r"^Escape:\s*(.+\S)\s*$", message, re.M)]
    valid = (bool(SAFE_SCOPE.fullmatch(scope)) and verdict in ("clean", "escape_detected")
             and (verdict == "clean" or bool(escapes)))
    if not valid:
        reason = ("End the audit with `Scope: <name>` and `Verdict: clean` or `Verdict: escape_detected` "
                  "(with at least one `Escape: <one-line finding>` line when `escape_detected`).")
        return json.dumps({"decision": "block", "reason": reason}) + "\n"
    opened = {entry["title"] for entry in findings.entries(root) if entry.get("Status") == "open"}
    day = today or date.today().isoformat()
    logged = []
    if verdict == "escape_detected":
        for title in escapes:
            if title not in opened:
                logged.append(findings.add(root, title, day))
                opened.add(title)
    record = root / AUDITS / f"{scope}.md"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(f"Scope: {scope}\nVerdict: {verdict}\nFindings: {', '.join(logged) or 'none'}\n\n"
                      f"{message.strip()}\n")
    return ""


def _agy_system(text: str) -> str:
    return json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]}) + "\n"


def _agy_decision(raw: str) -> str:
    if not raw:
        return json.dumps({"decision": "allow"}) + "\n"
    out = json.loads(raw).get("hookSpecificOutput", {})
    if out.get("permissionDecision") == "deny":
        return json.dumps({"decision": "deny", "reason": out.get("permissionDecisionReason", "")}) + "\n"
    return json.dumps({"decision": "allow"}) + "\n"


def respond_agy(event: dict, root: Path) -> str:
    """Strict protojson response for an Antigravity camelCase hook event."""
    kind = event.get("hookEventName")
    sid = event.get("conversationId", "")
    if kind == "SessionStart":
        return _agy_system(flow.status(root))
    if kind == "PreInvocation":
        if event.get("invocationNum", 0) != 0:
            return "{}\n"
        skills = route(event.get("lastUserInput", ""))
        if not skills:
            return "{}\n"
        if len(skills) > MAX_ROUTED:
            return _agy_system(f"Skill router (harness): this request touches {len(skills)} stages. Run `python -m "
                               "harness status`, name the stage, and read that stage's SKILL.md first.")
        return _agy_system(f"Skill router (harness): this request matches {', '.join(f'`{s}`' for s in skills)}. "
                           "Read each SKILL.md before editing governed files or running `harness run`/`paper`.")
    if kind == "PreToolUse":
        call = event.get("toolCall") or {}
        name, args = call.get("name", ""), call.get("args") or {}
        if name in AGY_EDIT_TOOLS:
            path = observe.relative(root, args.get("Path", ""))
            if re.match(GUARDED, path):
                return json.dumps({"decision": "deny",
                                   "reason": f"{path} is written only by the harness (`python -m harness run` or "
                                             "`paper`)."}) + "\n"
            if any(path == p or path.startswith(p) for p in AGY_ASK):
                return json.dumps({"decision": "ask",
                                   "reason": f"{path} is author-owned; confirm before editing."}) + "\n"
            mapped = {"hook_event_name": "PreToolUse", "session_id": sid,
                      "tool_input": {"file_path": args.get("Path", "")}}
            return _agy_decision(_edit(mapped, root))
        if name == "run_command":
            mapped = {"hook_event_name": "PreToolUse", "session_id": sid,
                      "tool_input": {"command": args.get("CommandLine", "")}}
            return _agy_decision(_bash(mapped, root))
        return json.dumps({"decision": "allow"}) + "\n"
    if kind == "PostToolUse":
        call = event.get("toolCall") or {}
        if call.get("name") == "read_file":
            path = observe.relative(root, (call.get("args") or {}).get("Path", ""))
            hit = SKILL_FILE.search(path)
            if hit:
                _marker({"session_id": sid}, f"skill-{hit[1]}").touch()
        return "{}\n"
    if (kind == "Stop" and not event.get("continuationActive")
            and event.get("terminationReason", "NO_TOOL_CALL") == "NO_TOOL_CALL"):
        recent = _marker({"session_id": sid}, "stop")
        cooling = bool(sid) and recent.exists() and time.time() - recent.stat().st_mtime < COOLDOWN_SECONDS
        if cooling:
            return "{}\n"
        lacking = findings.unresolved(root)
        touched = runner._git("status", "--porcelain", "--", *runner.config(root)["code"], *REVIEWED)
        lacking += project.check(root) if touched else []
        if lacking:
            recent.touch()
            return json.dumps({"decision": "continue", "reason": "Not ready to hand over:\n- "
                               + "\n- ".join(lacking[:12])}) + "\n"
        return "{}\n"
    return "{}\n"


def respond(event: dict, root: Path) -> str:
    """The text to print in answer to one hook event."""
    if "hookEventName" in event:
        return respond_agy(event, root)
    kind, tool = event.get("hook_event_name"), event.get("tool_name")
    if kind == "SessionStart":
        return flow.status(root)
    recent = _marker(event, "stop")
    cooling = (bool(event.get("session_id")) and recent.exists()
               and time.time() - recent.stat().st_mtime < COOLDOWN_SECONDS)
    if kind == "SubagentStop" and event.get("agent_type") == REVIEWER:
        return _record_review(event.get("last_assistant_message", ""), root)
    if kind == "SubagentStop" and event.get("agent_type") == AUDITOR:
        return record_audit(event.get("last_assistant_message", ""), root)
    if kind in ("Stop", "SubagentStop") and not event.get("stop_hook_active") and not cooling:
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
                    "status`, name the stage the request is at, and invoke that stage's skill first.\n")
        return (f"Skill router (harness): this request matches {', '.join(f'`{s}`' for s in skills)}. Invoke each "
                "with the Skill tool before any other tool call. Edits to the files a skill governs, and the "
                "`harness run` and `harness paper` commands, are refused until its skill was invoked in this "
                "session.\n") if skills else ""
    if kind == "PreToolUse" and tool in EDIT_TOOLS:
        return _edit(event, root)
    if kind == "PreToolUse" and tool == "Bash":
        return _bash(event, root)
    return _after(event, root) if kind == "PostToolUse" else ""

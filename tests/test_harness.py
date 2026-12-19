import json
import os
import sys
import types
from pathlib import Path

import pytest

from harness import project, runner, trace, vision

ROOT = Path(__file__).resolve().parents[1]
TOY = '''DATA_KIND = "synthetic"
RUN_KIND = "pilot"
INPUTS = ["data/capture.bin"]


def run(proto):
    values = [proto["seed"] + i * proto["toy"]["step"] for i in range(3)]
    return {"cells": [{"value": v} for v in values], "verdicts": {"H1": "supported"},
            "controls": [{"name": "oracle", "kind": "min", "value": 1.0}]}
'''
DESIGN = "".join(f"## {s}\nH1 text.\n\n" for s in trace.DESIGN_SECTIONS)
PROTOCOL = {"seed": 1, "toy": {"step": 0.5}, "hypotheses": {"H1": {"min": 0.2}}, "gates": {},
            "controls": {"z_max": 4, "oracle_min": 1.0}}


def _write(root, files):
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)


@pytest.fixture
def toy(tmp_path, monkeypatch):
    """A project with one experiment, `toy`, entered as the working directory."""
    _write(tmp_path, {"pyproject.toml": '[tool.harness]\ncode = ["experiments"]\nspec = []\n',
                      "requirements.txt": "pytest==9.2.0\n-e ../somewhere\n",
                      "experiments/__init__.py": "", "experiments/toy.py": TOY, "design/toy.md": DESIGN,
                      "data/capture.bin": "frames",
                      "protocol/protocol.json": json.dumps(PROTOCOL),
                      "paper/claims.json": json.dumps([{"id": "T", "text": "", "result": "toy", "verdict": ["H1"],
                                                        "needs_data": "real", "in_paper": False}])})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", list(sys.path))
    for name in [n for n in sys.modules if n.split(".")[0] == "experiments"]:
        monkeypatch.delitem(sys.modules, name)
    yield tmp_path
    for name in [n for n in sys.modules if n.split(".")[0] == "experiments"]:
        del sys.modules[name]


@pytest.fixture
def small_run(toy):
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    return protocol, results, claims, runner.run("toy", protocol, results)


def _failed(checks):
    return [label for label, ok, _ in checks if not ok]


@pytest.mark.spec("HAR-12")
def test_project_is_found_from_the_working_directory(toy, monkeypatch):
    (toy / "experiments/deep").mkdir()
    monkeypatch.chdir(toy / "experiments/deep")
    assert runner.project_root() == toy
    assert runner.config(toy) == {"code": ["experiments"], "spec": [], "max_comment_share": 0.30}
    (toy / "pyproject.toml").write_text('[tool.harness]\ncode = []\nspec = []\nmax_comment_share = 0.1\n')
    assert runner.config(toy)["max_comment_share"] == 0.1
    (toy / "pyproject.toml").write_text("[tool.other]\n")
    with pytest.raises(SystemExit):
        runner.project_root()


@pytest.mark.spec("HAR-1")
def test_run_writes_payload_and_manifest(small_run):
    doc = json.loads(small_run[3].read_text())
    assert doc["payload"]["cells"] == [{"value": 1}, {"value": 1.5}, {"value": 2.0}]
    assert doc["manifest"]["run_kind"] == "pilot"
    assert doc["manifest"]["inputs"] == {"data/capture.bin": runner._sha(b"frames")}
    assert set(doc["manifest"]) == {"experiment", "data_kind", "run_kind", "inputs", "protocol_sha256", "code_sha256",
                                    "environment_sha256", "payload_sha256", "git_commit", "git_dirty"}
    assert sorted(runner.registry()) == ["toy"]


@pytest.mark.spec("HAR-1")
def test_hashes_follow_project_code_and_harness_source(toy, monkeypatch):
    code, environment = runner.code_sha(), runner.environment_sha()
    (toy / "experiments/toy.py").write_text(TOY + "\n")
    assert runner.code_sha() != code and runner.environment_sha() == environment
    monkeypatch.setattr(runner, "_tree_sha", lambda root, directories: "other harness")
    assert runner.environment_sha() != environment


@pytest.mark.spec("HAR-1")
def test_verify_accepts_an_untouched_run(small_run):
    protocol, results, claims, _ = small_run
    assert _failed(runner.verify(protocol, results, claims)) == []


@pytest.mark.spec("HAR-2")
def test_verify_catches_edited_numbers(small_run):
    protocol, results, claims, path = small_run
    doc = json.loads(path.read_text())
    doc["payload"]["cells"][0]["value"] = 0.99
    path.write_text(json.dumps(doc))
    assert "toy: payload untouched" in _failed(runner.verify(protocol, results, claims, rerun=False))


@pytest.mark.spec("HAR-2")
def test_verify_catches_edited_numbers_with_forged_hash(small_run):
    protocol, results, claims, path = small_run
    doc = json.loads(path.read_text())
    doc["payload"]["cells"][0]["value"] = 0.99
    doc["manifest"]["payload_sha256"] = runner._payload_sha(doc["payload"])
    path.write_text(json.dumps(doc))
    assert "toy: rerun reproduces payload" in _failed(runner.verify(protocol, results, claims))


@pytest.mark.spec("HAR-3")
def test_verify_catches_protocol_change_after_run(small_run):
    protocol, results, claims, _ = small_run
    proto = json.loads(protocol.read_text())
    proto["hypotheses"]["H1"]["min"] = 0.1
    protocol.write_text(json.dumps(proto))
    assert "toy: protocol unchanged since run" in _failed(runner.verify(protocol, results, claims, rerun=False))


@pytest.mark.spec("HAR-6")
def test_verify_rejects_synthetic_evidence_for_a_paper_claim(small_run):
    protocol, results, claims, _ = small_run
    claim = json.loads(claims.read_text())
    claim[0]["in_paper"] = True
    claims.write_text(json.dumps(claim))
    assert "claim T: not in paper unless backed" in _failed(runner.verify(protocol, results, claims, rerun=False))


@pytest.mark.spec("HAR-2")
def test_verify_rejects_hand_written_result_files(small_run):
    protocol, results, claims, _ = small_run
    (results / "extra.json").write_text("{}")
    failed = _failed(runner.verify(protocol, results, claims, rerun=False))
    assert "extra: produced by a registered experiment" in failed


@pytest.mark.spec("HAR-3")
def test_verify_catches_code_environment_and_frozen_protocol_drift(small_run, monkeypatch):
    protocol, results, claims, _ = small_run
    protocol.with_name("FROZEN.sha256").write_text("0" * 64 + "  protocol.json\n")
    monkeypatch.setattr(runner, "code_sha", lambda: "other code")
    monkeypatch.setattr(runner, "environment_sha", lambda: "other environment")
    failed = _failed(runner.verify(protocol, results, claims, rerun=False))
    assert {"protocol matches frozen hash", "toy: code unchanged since run",
            "toy: environment unchanged since run"} <= set(failed)


@pytest.mark.spec("HAR-4")
def test_control_tolerances_hand_computed():
    limits = {"z_max": 4, "oracle_min": 1.0}
    # n p = 10, sd = sqrt(100 * 0.1 * 0.9) = 3, so the band is 10 +- 12
    assert runner._control_ok({"kind": "binomial", "hits": 22, "n": 100, "expected": 0.1}, limits)
    assert not runner._control_ok({"kind": "binomial", "hits": 23, "n": 100, "expected": 0.1}, limits)
    assert runner._control_ok({"kind": "min", "value": 1.0}, limits)
    assert not runner._control_ok({"kind": "min", "value": 0.99}, limits)
    assert runner._control_ok({"kind": "zero_mean", "mean": -0.4, "se": 0.1}, limits)
    assert not runner._control_ok({"kind": "zero_mean", "mean": 0.41, "se": 0.1}, limits)
    assert not runner._control_ok({"kind": "unknown"}, limits)


@pytest.fixture
def fake_run(toy, monkeypatch):
    """One instant experiment on real data whose only verdict is `supported`, with a claim that cites a number."""
    payload = {"verdicts": {"H1": "supported"}, "effect": {"size": 0.25, "missing": None}, "controls": []}
    monkeypatch.setattr(runner, "registry", lambda: {
        "toy": types.SimpleNamespace(DATA_KIND="real", RUN_KIND="confirmatory", run=lambda proto: payload)})
    protocol, claims = toy / "protocol/protocol.json", toy / "paper/claims.json"
    claims.write_text(json.dumps([{"id": "T", "text": "", "result": "toy", "verdict": ["H1"], "needs_data": "real",
                                   "in_paper": True, "numbers": {"effectSize": ["effect", "size"],
                                                                 "effectMissing": ["effect", "missing"]}}]))
    runner.run("toy", protocol, toy / "results")
    return protocol, toy / "results", claims


@pytest.mark.spec("HAR-5")
def test_verify_rejects_a_verdict_the_protocol_does_not_name(fake_run):
    protocol, results, claims = fake_run
    proto = json.loads(protocol.read_text())
    proto["hypotheses"] = {"H9": {}}
    protocol.write_text(json.dumps(proto))
    assert "toy: verdicts are protocol hypotheses or gates" in _failed(runner.verify(protocol, results, claims))


@pytest.mark.spec("HAR-7")
def test_paper_numbers_exist_only_for_backed_claims(fake_run):
    protocol, results, claims = fake_run
    assert _failed(runner.verify(protocol, results, claims)) == ["paper numbers match backed claims"]
    target = runner.export(protocol, results, claims)
    assert target == claims.parent / "generated/numbers.tex"
    assert target.read_text().splitlines()[1:] == ["\\newcommand{\\effectSize}{0.25}"]
    assert _failed(runner.verify(protocol, results, claims)) == []
    target.write_text(target.read_text().replace("0.25", "0.52"))
    assert _failed(runner.verify(protocol, results, claims)) == ["paper numbers match backed claims"]
    doc = json.loads((results / "toy.json").read_text())
    doc["payload"]["effect"]["size"] = 0.52
    (results / "toy.json").write_text(json.dumps(doc))
    assert runner.export(protocol, results, claims).read_text().count("newcommand") == 0
    with pytest.raises(ValueError):
        runner.render_numbers({"effect2": 1.0})


@pytest.mark.spec("HAR-8")
def test_command_line_runs_verifies_and_exports(fake_run, capsys):
    root = fake_run[0].parents[1]
    assert runner.main(["verify"]) == 1
    assert runner.main(["paper"]) == 0
    assert runner.main(["run"]) == 0
    assert runner.main(["verify", "--no-rerun"]) == 0
    assert "PASS claim T: not in paper unless backed [backed]" in capsys.readouterr().out
    assert runner.main(["check"]) == 1
    assert runner.main(["init"]) == 0
    assert "wrote CLAUDE.md" in capsys.readouterr().out
    assert runner.main(["check"], root) == 0
    with pytest.raises(SystemExit):
        runner.main(["run", "absent"])


SPEC = "## A-1 Title\nText.\n\nSource: a paper\nCode: `pkg.mod.f`\n"
CODE = "def f():\n    return 1\n\n\ndef _private():\n    return 2\n"
TEST = "import pytest\n\n\n@pytest.mark.spec('A-1')\ndef test_f():\n    pass\n"


@pytest.mark.spec("HAR-9")
@pytest.mark.parametrize("spec, code, test, expected", [
    (SPEC, CODE, TEST, []),
    (SPEC + SPEC, CODE, TEST, ["A-1: duplicate id"]),
    (SPEC.replace("Source: a paper\n", ""), CODE, TEST, ["A-1: no Source"]),
    (SPEC.replace("Code: `pkg.mod.f`\n", ""), CODE, TEST, ["A-1: no Code", "pkg.mod.f: in no spec item"]),
    (SPEC.replace("mod.f", "mod.g"), CODE, TEST,
     ["A-1: pkg.mod.g is not a public symbol", "pkg.mod.f: in no spec item"]),
    (SPEC, CODE + "\n\nclass Extra:\n    pass\n", TEST, ["pkg.mod.Extra: in no spec item"]),
    (SPEC, CODE, TEST.replace("@pytest.mark.spec('A-1')\n", ""), ["A-1: no test", "test_mod.py::test_f: no spec mark"]),
    (SPEC, CODE, TEST.replace("'A-1'", "'A-1', 'B-2'"), ["test_mod.py::test_f: unknown spec id B-2"]),
])
def test_trace_reports_each_broken_link(tmp_path, spec, code, test, expected):
    _write(tmp_path, {"spec/a.md": spec, "pkg/mod.py": code, "tests/test_mod.py": test})
    assert trace.problems(tmp_path, ["pkg"]) == expected


@pytest.mark.spec("HAR-9")
def test_spec_code_and_tests_are_linked():
    assert trace.problems(ROOT, runner.config(ROOT)["spec"]) == []


@pytest.mark.spec("HAR-11")
@pytest.mark.parametrize("design, expected", [
    (DESIGN, []),
    (None, [f"e1: design has no {s}" for s in trace.DESIGN_SECTIONS] + ["e1: Question names no protocol hypothesis"]),
    (DESIGN.replace("## Threats\nH1 text.", "## Threats\n"), ["e1: design has no Threats"]),
    (DESIGN.replace("## Question\nH1 text.", "## Question\nSomething else."),
     ["e1: Question names no protocol hypothesis"]),
])
def test_design_gate_reports_incomplete_records(tmp_path, design, expected):
    _write(tmp_path, {"experiments/__init__.py": "", "experiments/e1.py": ""})
    if design is not None:
        _write(tmp_path, {"design/e1.md": design})
    assert trace.design_problems(tmp_path, {"H1"}) == expected


@pytest.mark.spec("HAR-10")
def test_comment_share_hand_computed():
    assert trace.comment_share('"""Doc."""\nx = 1\n\n# note\ny = 2  # trailing\n') == pytest.approx(2 / 4)


CODE_FILES = sorted(p for d in runner.config(ROOT)["code"] for p in (ROOT / d).rglob("*.py"))


@pytest.mark.spec("HAR-10")
@pytest.mark.parametrize("path", CODE_FILES, ids=lambda p: os.path.relpath(p, ROOT))
def test_comment_share_stays_low(path):
    text = path.read_text()
    if len([line for line in text.splitlines() if line.strip()]) >= project.MIN_LINES:
        assert trace.comment_share(text) <= runner.MAX_COMMENT_SHARE


@pytest.mark.spec("HAR-13")
def test_install_writes_managed_files_and_keeps_project_text(tmp_path):
    _write(tmp_path, {"CLAUDE.md": "# Project rules\nKeep me.\n",
                      ".claude/settings.json": json.dumps({"permissions": {"deny": ["Edit(/data/**)"]}, "model": "x"})})
    written = project.install(tmp_path)
    assert {"CLAUDE.md", ".claude/settings.json", ".github/workflows/check.yml",
            ".claude/skills/design/SKILL.md"} <= set(written)
    rules = (tmp_path / "CLAUDE.md").read_text()
    assert rules.startswith("<!-- harness:begin -->\n# Working rules")
    assert rules.endswith("<!-- harness:end -->\n\n# Project rules\nKeep me.\n")
    settings = json.loads((tmp_path / ".claude/settings.json").read_text())
    assert settings["model"] == "x"
    assert settings["permissions"]["deny"] == ["Edit(/data/**)", "Edit(/results/**)", "Edit(/paper/generated/**)"]
    assert settings["permissions"]["ask"] == ["Edit(/VISION.md)", "Edit(/protocol/**)", "Edit(/tests/**)"]
    assert "VISION.md" in written and project.stale(tmp_path) == []
    (tmp_path / "VISION.md").write_text("the vision of the project\n")
    assert project.install(tmp_path) == [] and project.stale(tmp_path) == []
    assert (tmp_path / "VISION.md").read_text() == "the vision of the project\n"


@pytest.mark.spec("HAR-13")
def test_stale_names_each_managed_file_that_differs(tmp_path):
    project.install(tmp_path)
    rules = tmp_path / "CLAUDE.md"
    rules.write_text(rules.read_text().replace("# Working rules", "# Relaxed rules") + "\nProject text.\n")
    (tmp_path / ".claude/skills/survey/SKILL.md").unlink()
    (tmp_path / ".claude/settings.json").write_text("{}")
    assert [line.split(":")[0] for line in project.stale(tmp_path)] == [
        ".claude/settings.json", ".claude/skills/survey/SKILL.md", "CLAUDE.md"]
    assert project.install(tmp_path) == [".claude/settings.json", ".claude/skills/survey/SKILL.md", "CLAUDE.md"]
    assert rules.read_text().endswith("<!-- harness:end -->\n\nProject text.\n")


@pytest.mark.spec("HAR-14", "HAR-10")
def test_check_reports_every_kind_of_problem(toy):
    project.install(toy)
    assert project.check(toy) == []
    noisy = "".join(f"# note {i}\nx{i} = {i}\n" for i in range(10))
    _write(toy, {"pyproject.toml": '[tool.harness]\ncode = ["experiments", "lib"]\nspec = ["lib"]\n',
                 "lib/mod.py": "def f():\n    return 1\n", "lib/noisy.py": noisy, "experiments/second.py": TOY})
    (toy / ".github/workflows/check.yml").write_text("")
    assert project.check(toy) == [
        "lib.mod.f: in no spec item",
        *[f"second: design has no {s}" for s in trace.DESIGN_SECTIONS], "second: Question names no protocol hypothesis",
        "lib/noisy.py: comment share 0.50 over 0.3",
        ".github/workflows/check.yml: differs from the installed harness, run `python -m harness init`"]


@pytest.mark.spec("HAR-15")
def test_inputs_are_hashed_and_a_swapped_input_fails(small_run):
    protocol, results, claims, _ = small_run
    (protocol.parents[1] / "data/capture.bin").write_text("other frames")
    assert _failed(runner.verify(protocol, results, claims)) == ["toy: inputs unchanged since run"]
    (protocol.parents[1] / "data/capture.bin").unlink()
    assert "toy: inputs unchanged since run" in _failed(runner.verify(protocol, results, claims, rerun=False))


@pytest.mark.spec("HAR-15", "HAR-6")
@pytest.mark.parametrize("run_kind, backed", [("confirmatory", True), ("pilot", False)])
def test_only_a_confirmatory_run_backs_a_claim(toy, monkeypatch, run_kind, backed):
    payload = {"verdicts": {"H1": "supported"}, "controls": []}
    monkeypatch.setattr(runner, "registry", lambda: {
        "toy": types.SimpleNamespace(DATA_KIND="real", RUN_KIND=run_kind, run=lambda proto: payload)})
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    runner.run("toy", protocol, results)
    labels = {label: detail for label, _, detail in runner.verify(protocol, results, claims)}
    expected = "backed" if backed else "unbacked (verdict=supported, data=real, run=pilot)"
    assert labels["claim T: not in paper unless backed"] == expected


@pytest.mark.spec("HAR-15")
def test_run_refuses_an_unknown_run_kind(toy, monkeypatch):
    monkeypatch.setattr(runner, "registry", lambda: {
        "toy": types.SimpleNamespace(DATA_KIND="real", RUN_KIND="final", run=lambda proto: {})})
    with pytest.raises(ValueError):
        runner.run("toy", toy / "protocol/protocol.json", toy / "results")


VISION = """# Vision   v1.1 · 2026-12-19

Reviewed against: results as of 2026-12-19, survey notes as of 2026-12-01
Pending: none

## If you are lost
Text.

## 1. Objective
Text.

## 2. Problem and who cares
Text.

## 3. Limit of current practice
Nobody measured it ([confirmed 2026-12-01](research_notes/gap.md)).

## 4. Core commitments
Text.

## 5. Research questions
| id | question | status | evidence |
|---|---|---|---|
| RQ1 | Does it? | supported | `results/real.json` |
| RQ2 | How much? | open | |
| RQ3 | Old one | superseded by RQ2 | |

## 6. Working assumptions
Text.

## 7. Out of scope
Text.

## 8. Gates and kill criteria
Text.

## 9. Change log
| date | version | class | what changed | timing | trigger | approved by |
|---|---|---|---|---|---|---|
| 2026-12-19 | 1.1 | status | RQ1 supported | after results | results/real.json | author |
| 2026-12-01 | 1.0 | amendment | RQ2 narrowed | before results | research_notes/gap.md | author |
"""
NEEDS_EVIDENCE = "needs a real, confirmatory result file as evidence"


def _result(data_kind, run_kind):
    return json.dumps({"manifest": {"data_kind": data_kind, "run_kind": run_kind}, "payload": {}})


@pytest.mark.spec("HAR-16")
@pytest.mark.parametrize("old, new, expected", [
    ("", "", []),
    ("Pending: none\n", "", ["no `Pending:` line"]),
    ("## 7. Out of scope\nText.\n", "", ["no section Out of scope"]),
    (" ([confirmed 2026-12-01](research_notes/gap.md))", "", ["Limit of current practice links to no survey note"]),
    ("research_notes/gap.md))", "research_notes/absent.md))", ["survey note research_notes/absent.md does not exist"]),
    ("| RQ2 | How much? | open |", "| RQ1 | How much? | promising |",
     ["research question RQ1: repeated id", "research question RQ1: status 'promising' is not in the vocabulary"]),
    ("`results/real.json` |", "`results/pilot.json` |", [f"research question RQ1: supported {NEEDS_EVIDENCE}"]),
    ("`results/real.json` |", "`results/synthetic.json` |", [f"research question RQ1: supported {NEEDS_EVIDENCE}"]),
    ("| supported | `results/real.json` |", "| refuted | |", [f"research question RQ1: refuted {NEEDS_EVIDENCE}"]),
    ("| amendment | RQ2 narrowed | before results |", "| amendment | RQ2 narrowed | after results |",
     ["change log 2026-12-01: a change after results is a deviation, not an amendment"]),
    ("| 2026-12-01 | 1.0 | amendment | RQ2 narrowed | before results | research_notes/gap.md |",
     "| Dec 2026 | 1.0 | fix | RQ2 narrowed | unknown | |",
     ["change log Dec 2026: date is not YYYY-MM-DD",
      "change log Dec 2026: class 'fix' is not one of status, amendment, deviation, exploratory",
      "change log Dec 2026: timing 'unknown' is not one of before results, after results",
      "change log Dec 2026: no trigger"]),
])
def test_vision_reports_each_missing_part(tmp_path, old, new, expected):
    assert old in VISION
    _write(tmp_path, {"VISION.md": VISION.replace(old, new) if old else VISION, "research_notes/gap.md": "note",
                      "results/real.json": _result("real", "confirmatory"),
                      "results/pilot.json": _result("real", "pilot"),
                      "results/synthetic.json": _result("synthetic", "confirmatory")})
    assert vision.problems(tmp_path, "VISION.md") == [f"VISION.md: {e}" for e in expected]
    assert vision.problems(tmp_path, "ABSENT.md") == ["ABSENT.md: missing"]


@pytest.mark.spec("HAR-14", "HAR-16")
def test_check_reads_the_vision_only_when_the_project_names_it(toy):
    project.install(toy)
    assert project.check(toy) == []
    (toy / "pyproject.toml").write_text('[tool.harness]\ncode = ["experiments"]\nspec = []\nvision = "VISION.md"\n')
    seed_problems = project.check(toy)
    assert "VISION.md: survey note research_notes/topic.md does not exist" in seed_problems
    assert "VISION.md: change log YYYY-MM-DD: date is not YYYY-MM-DD" in seed_problems

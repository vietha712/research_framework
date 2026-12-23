import io
import json
import os
import subprocess
import sys
import types
import urllib.error
import uuid
from pathlib import Path

import pytest

from harness import findings, flow, hooks, mlsec, observe, project, refs, runner, style, trace, vision

ROOT = Path(__file__).resolve().parents[1]
TOY = '''DATA_KIND = "synthetic"
RUN_KIND = "pilot"
INPUTS = ["data/capture.bin"]


def run(proto):
    values = [proto["seed"] + i * proto["toy"]["step"] for i in range(3)]
    return {"cells": [{"value": v} for v in values], "verdicts": {"H1": "supported"},
            "controls": [{"name": "chance", "kind": "binomial", "hits": 10, "n": 100, "expected": 0.1},
                         {"name": "oracle", "kind": "min", "value": 1.0},
                         {"name": "placebo", "kind": "zero_mean", "mean": 0.0, "se": 0.1, "n": 30}]}
'''
CONTROLS = [{"name": "chance", "kind": "binomial", "hits": 10, "n": 100, "expected": 0.1},
            {"name": "oracle", "kind": "min", "value": 1.0},
            {"name": "placebo", "kind": "zero_mean", "mean": 0.0, "se": 0.1, "n": 30}]
EVIDENCE = {"H1": {"value": 0.25, "n": 40}}
DESIGN = "".join(f"## {s}\nH1 text.\n\n" for s in trace.DESIGN_SECTIONS)
ACCEPTED = f"Reviewed: {runner._sha(DESIGN.encode())}\nVerdict: accept\n"
RULE = {"op": ">=", "threshold": "min", "min_n": 30}
PROTOCOL = {"seed": 1, "toy": {"step": 0.5}, "hypotheses": {"H1": {"min": 0.2, "rule": RULE}}, "gates": {},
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
                      "design/reviews/toy.md": ACCEPTED,
                      "data/capture.bin": "frames",
                      "protocol/protocol.json": json.dumps(PROTOCOL),
                      "paper/claims.json": json.dumps([{"id": "T", "text": "", "result": "toy", "verdict": ["H1"],
                                                        "needs_data": "real", "in_paper": False,
                                                        "omitted": "not written yet"}])})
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


def _real(toy, run_kind="confirmatory", payload=None, inputs=("data/capture.bin",)):
    """A module on real data that opens its listed inputs and returns `payload`."""
    def run(proto):
        for path in inputs:
            (toy / path).read_bytes()
        return payload or {"verdicts": {"H1": "supported"}, "evidence": EVIDENCE,
                           "effect": {"size": 0.25, "missing": None}, "controls": CONTROLS}
    return types.SimpleNamespace(DATA_KIND="real", RUN_KIND=run_kind, INPUTS=list(inputs), run=run)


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
    assert doc["manifest"]["inputs_read"] == []
    assert doc["manifest"]["design_sha256"] == runner._sha(DESIGN.encode())
    assert doc["manifest"]["module_sha256"] == runner._sha(TOY.encode())
    assert set(doc["manifest"]) == {"experiment", "data_kind", "run_kind", "inputs", "inputs_read", "design_sha256",
                                    "module_sha256", "tools",
                                    "protocol_sha256", "code_sha256", "environment_sha256", "payload_sha256",
                                    "git_commit", "git_dirty"}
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
    assert runner._control_ok({"kind": "zero_mean", "mean": -0.4, "se": 0.1, "n": 9}, limits)
    assert not runner._control_ok({"kind": "zero_mean", "mean": 0.41, "se": 0.1, "n": 9}, limits)
    assert runner._control_ok({"kind": "zero_mean", "mean": 0.0, "se": 0.0, "n": 9}, limits)
    assert not runner._control_ok({"kind": "zero_mean", "mean": 0.001, "se": 0.0, "n": 9}, limits)
    assert not runner._control_ok({"kind": "zero_mean", "mean": 0.0, "se": -0.1, "n": 9}, limits)
    assert not runner._control_ok({"kind": "zero_mean", "mean": 0.0, "se": 0.1}, limits)
    assert not runner._control_ok({"kind": "binomial", "hits": 0, "n": 0, "expected": 0.1}, limits)
    assert not runner._control_ok({"kind": "binomial", "hits": 5, "n": 5, "expected": 1.0}, limits)
    assert not runner._control_ok({"kind": "binomial", "hits": 11, "n": 10, "expected": 0.9}, limits)
    assert not runner._control_ok({"kind": "min"}, limits)
    assert not runner._control_ok({"kind": "unknown"}, limits)


@pytest.fixture
def fake_run(toy, monkeypatch):
    """One instant experiment on real data whose only verdict is `supported`, with a claim that cites a number."""
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy)})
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
TEST = "import pytest\n\n\n@pytest.mark.spec('A-1')\ndef test_f():\n    assert True\n"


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
    assert settings["permissions"]["deny"] == [
        "Edit(/data/**)", "Edit(/results/**)", "Edit(/paper/generated/**)", "Edit(/protocol/FROZEN.sha256)",
        "Edit(/design/reviews/**)"]
    assert settings["permissions"]["ask"] == [
        "Edit(/VISION.md)", "Edit(/protocol/**)", "Edit(/tests/**)", "Edit(/pyproject.toml)", "Edit(/provenance/**)",
        "Edit(/paper/claims.json)", "Edit(/paper/typed.json)"]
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
        *[f"lib/noisy.py:{2 * i + 1}: comment explains the code: # note {i}" for i in range(10)],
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
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy, run_kind)})
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    runner.run("toy", protocol, results)
    labels = {label: detail for label, _, detail in runner.verify(protocol, results, claims)}
    expected = "backed" if backed else "unbacked (verdict=supported, evidence=yes, data=real, run=pilot)"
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
| id | question | status | evidence | hypothesis |
|---|---|---|---|---|
| RQ1 | Does it? | supported | `results/real.json` | H1 |
| RQ2 | How much? | open | | H2 |
| RQ3 | Old one | superseded by RQ2 | | |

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
    return json.dumps({"manifest": {"data_kind": data_kind, "run_kind": run_kind},
                       "payload": {"verdicts": {"H1": {"arm": "supported"}, "H2": "refuted"}}})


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
    ("| supported | `results/real.json` |", "| refuted | `results/real.json` |",
     ["research question RQ1: refuted is not a verdict of its hypothesis in results/real.json"]),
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


SPLITS = {"train": ["data/train1.bin"], "val": ["data/val1.bin"], "test": ["data/test1.bin"],
          "timestamps": {"data/train1.bin": 100, "data/val1.bin": 200, "data/test1.bin": 300}}
PITFALLS = "## Pitfalls\n" + "".join(f"- P{i}: handled.\n" for i in range(1, 11))
MLSEC_PAYLOAD = {
    "verdicts": {"H1": "supported"},
    "controls": [{"name": "oracle", "kind": "min", "value": 1.0},
                 {"name": "placebo", "kind": "zero_mean", "mean": 0.0, "se": 0.1, "n": 30}],
    "calibration_split": "val",
    "dataset_sources": ["vehicle_a"],
    "exclusions": {"total": 10, "excluded": 1, "reasons": ["unaligned window"]},
    "simple_baseline": "raw_residual",
    "base_rate": {"n_units": 100, "prevalence": 0.05, "false_alarm_rate": 0.01},
    "pr_auc": 0.85,
    "validity": {"passed": True},
    "threat_model": "single compromised endpoint, valid frames",
}


@pytest.mark.spec("HAR-17")
def test_split_problems_catches_overlap_and_temporal_snooping(tmp_path):
    assert mlsec.split_problems(tmp_path, "protocol/splits.json") == ["protocol/splits.json: missing"]
    _write(tmp_path, {"protocol/splits.json": json.dumps(SPLITS)})
    assert mlsec.split_problems(tmp_path, "protocol/splits.json") == []
    assert mlsec.test_items(tmp_path / "protocol/splits.json") == {"data/test1.bin"}
    bad_overlap = {**SPLITS, "val": ["data/val1.bin", "data/test1.bin"]}
    _write(tmp_path, {"protocol/splits.json": json.dumps(bad_overlap)})
    assert any("overlap" in p for p in mlsec.split_problems(tmp_path, "protocol/splits.json"))
    bad_time = {**SPLITS, "timestamps": {"data/train1.bin": 100, "data/val1.bin": 400, "data/test1.bin": 300}}
    _write(tmp_path, {"protocol/splits.json": json.dumps(bad_time)})
    assert any("temporal" in p for p in mlsec.split_problems(tmp_path, "protocol/splits.json"))


@pytest.mark.spec("HAR-17")
def test_pilot_firewall_blocks_test_inputs_and_runtime_opens(toy, monkeypatch):
    toml = '[tool.harness]\ncode = ["experiments"]\nspec = []\nsplits = "protocol/splits.json"\n'
    _write(toy, {"pyproject.toml": toml,
                 "protocol/splits.json": json.dumps(SPLITS),
                 "data/train1.bin": "tr", "data/val1.bin": "va", "data/test1.bin": "te"})
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    monkeypatch.setattr(runner, "registry", lambda: {
        "toy": types.SimpleNamespace(DATA_KIND="real", RUN_KIND="pilot", INPUTS=["data/test1.bin"],
                                     run=lambda proto: {"verdicts": {"H1": "supported"}, "controls": CONTROLS})})
    with pytest.raises(PermissionError):
        runner.run("toy", protocol, results)

    def snooping_run(proto):
        (toy / "data/test1.bin").read_text()
        return {"verdicts": {"H1": "supported"}, "controls": CONTROLS}

    monkeypatch.setattr(runner, "registry", lambda: {
        "toy": types.SimpleNamespace(DATA_KIND="real", RUN_KIND="pilot", INPUTS=["data/train1.bin"], run=snooping_run)})
    with pytest.raises(PermissionError):
        runner.run("toy", protocol, results)

    def confirmatory_run(proto):
        assert (toy / "data/test1.bin").read_text() == "te"
        return {"verdicts": {"H1": "supported"}, "controls": CONTROLS}

    monkeypatch.setattr(runner, "registry", lambda: {
        "toy": types.SimpleNamespace(DATA_KIND="real", RUN_KIND="confirmatory", INPUTS=["data/test1.bin"],
                                     run=confirmatory_run)})
    out = runner.run("toy", protocol, results)
    assert json.loads(out.read_text())["manifest"]["splits_sha256"] == runner._sha(
        (toy / "protocol/splits.json").read_bytes())
    assert _failed(runner.verify(protocol, results, claims)) == []
    (toy / "protocol/splits.json").write_text(json.dumps({**SPLITS, "train": ["data/train2.bin"]}))
    assert "toy: splits unchanged since run" in _failed(runner.verify(protocol, results, claims, rerun=False))


@pytest.mark.spec("HAR-18")
def test_mlsec_result_problems_enforces_arp_pitfalls(toy, monkeypatch):
    man = {"data_kind": "real", "run_kind": "confirmatory", "splits_sha256": "abc"}
    assert mlsec.result_problems(man, MLSEC_PAYLOAD) == []
    assert mlsec.result_problems({**man, "run_kind": "pilot"}, {}) == []
    bad_cases = [
        ({**man, "splits_sha256": None}, MLSEC_PAYLOAD, "splits_sha256"),
        (man, {**MLSEC_PAYLOAD, "calibration_split": "test"}, "calibration_split"),
        (man, {**MLSEC_PAYLOAD, "dataset_sources": []}, "dataset_sources"),
        (man, {**MLSEC_PAYLOAD, "exclusions": {"total": 5, "excluded": 1, "reasons": []}}, "exclusions"),
        (man, {**MLSEC_PAYLOAD, "controls": [{"name": "oracle", "kind": "min", "value": 1.0}]}, "controls"),
        (man, {**MLSEC_PAYLOAD, "simple_baseline": ""}, "simple_baseline"),
        (man, {**MLSEC_PAYLOAD, "base_rate": {"n_units": 0}}, "base_rate"),
        (man, {k: v for k, v in MLSEC_PAYLOAD.items() if k != "pr_auc"}, "imbalance"),
        (man, {**MLSEC_PAYLOAD, "validity": {"passed": False}}, "validity"),
        (man, {**MLSEC_PAYLOAD, "threat_model": ""}, "threat_model"),
    ]
    for m, payload, token in bad_cases:
        assert any(token in p for p in mlsec.result_problems(m, payload)), f"expected {token}"

    _write(toy, {"pyproject.toml": '[tool.harness]\ncode = ["experiments"]\nspec = []\n'
                                   'splits = "protocol/splits.json"\nmlsec = true\n',
                 "protocol/splits.json": json.dumps(SPLITS), "data/test1.bin": "te"})
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    monkeypatch.setattr(runner, "registry", lambda: {
        "toy": _real(toy, payload={**MLSEC_PAYLOAD, "calibration_split": "test"}, inputs=("data/test1.bin",))})
    runner.run("toy", protocol, results)
    assert any("calibration_split" in f for f in _failed(runner.verify(protocol, results, claims, rerun=False)))


@pytest.mark.spec("HAR-19", "HAR-14")
def test_pitfall_audit_requires_p1_through_p10_when_mlsec_enabled(toy):
    project.install(toy)
    _write(toy, {"pyproject.toml": '[tool.harness]\ncode = ["experiments"]\nspec = []\n'
                                   'splits = "protocol/splits.json"\nmlsec = true\n',
                 "protocol/splits.json": json.dumps(SPLITS)})
    assert any("Pitfalls" in p for p in project.check(toy))
    (toy / "design/toy.md").write_text(DESIGN + PITFALLS.replace("- P4: handled.\n", ""))
    assert mlsec.pitfall_problems(toy) == ["toy: Pitfalls section misses P4"]
    (toy / "design/toy.md").write_text(DESIGN + PITFALLS)
    assert mlsec.pitfall_problems(toy) == []
    assert project.check(toy) == []


@pytest.mark.spec("HAR-20")
def test_watch_records_opens_of_forked_workers_too_and_refuses_forbidden(tmp_path):
    _write(tmp_path, {"a.txt": "a", "c.txt": "c", "lib/mod.py": "x = 1\n", "guarded/x.json": "{}"})
    with observe.watch(tmp_path, ("guarded",)) as seen:
        (tmp_path / "a.txt").read_text()
        (tmp_path / "lib/mod.py").read_text()
        (tmp_path / "out.txt").write_text("o")
        child = os.fork()
        if child == 0:
            (tmp_path / "c.txt").read_text()
            os._exit(0)
        os.waitpid(child, 0)
        with pytest.raises(PermissionError):
            (tmp_path / "guarded/x.json").read_text()
    (tmp_path / "later.txt").write_text("not watched")
    assert seen == {"reads": {"a.txt", "c.txt"}, "writes": {"out.txt"}}
    assert observe.relative(tmp_path, "lib/../a.txt") == "a.txt"
    assert observe.relative(tmp_path, tmp_path.parent / "b.txt") == "../b.txt"


def _module(toy, body, data_kind="real", inputs=("data/capture.bin",)):
    return types.SimpleNamespace(DATA_KIND=data_kind, RUN_KIND="confirmatory", INPUTS=list(inputs),
                                 run=lambda proto: body() or {"verdicts": {"H1": "supported"}, "controls": CONTROLS})


@pytest.mark.spec("HAR-20")
def test_run_refuses_what_it_did_not_see_the_experiment_read(toy, monkeypatch):
    protocol, results = toy / "protocol/protocol.json", toy / "results"
    _write(toy, {"data/other.txt": "0.97", "results/toy.json": json.dumps({"payload": {"verdicts": {}}})})
    capture, other = toy / "data/capture.bin", toy / "data/other.txt"
    cases = [
        (_module(toy, lambda: (capture.read_text(), other.read_text()) and None), "not in INPUTS: ['data/other.txt']"),
        (_module(toy, lambda: (capture.read_text(), (toy / "cache.bin").write_text("c")) and None), "wrote files"),
        (_module(toy, lambda: None, inputs=()), "real data needs INPUTS"),
        (_module(toy, lambda: None), "1 of its 1 INPUTS were never opened: ['data/capture.bin']"),
        (_module(toy, lambda: json.loads((results / "toy.json").read_text())["payload"]),
         "may not touch results/toy.json"),
    ]
    for module, message in cases:
        monkeypatch.setattr(runner, "registry", lambda module=module: {"toy": module})
        with pytest.raises(PermissionError) as refusal:
            runner.run("toy", protocol, results)
        assert message in str(refusal.value)
        (toy / "cache.bin").unlink(missing_ok=True)
    assert not (results / "ledger.jsonl").exists()
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _module(toy, lambda: None, data_kind="measured")})
    with pytest.raises(ValueError):
        runner.run("toy", protocol, results)
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy)})
    out = runner.run("toy", protocol, results)
    assert json.loads(out.read_text())["manifest"]["inputs_read"] == ["data/capture.bin"]


@pytest.mark.spec("HAR-20", "HAR-2")
def test_a_rerun_that_breaks_the_rules_fails_its_check(fake_run, monkeypatch):
    protocol, results, claims = fake_run
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _module(protocol.parents[1], lambda: None)})
    found = {label: detail for label, ok, detail in runner.verify(protocol, results, claims) if not ok}
    assert found["toy: rerun reproduces payload"] == (
        "toy: real data, but 1 of its 1 INPUTS were never opened: ['data/capture.bin']")


@pytest.mark.spec("HAR-21")
def test_shape_problems_hand_cases():
    good = {"verdicts": {"H1": {"arm": "supported"}, "H2": "not_tested"}, "controls": CONTROLS}
    assert runner.shape_problems({"data_kind": "real", "inputs": {"a": "1"}}, good) == []
    bad = {"verdicts": {"H1": {"arm": "strongly supported"}}, "controls": CONTROLS[1:2]}
    assert runner.shape_problems({"data_kind": "real", "inputs": {}}, bad) == [
        "verdict H1/arm is 'strongly supported', not one of supported, refuted, not_tested",
        "no binomial control", "no zero_mean control", "real data without inputs"]
    assert runner.shape_problems({"data_kind": "synthetic", "inputs": {}}, {"verdicts": {}}) == [
        "no binomial control", "no min control", "no zero_mean control"]


@pytest.mark.spec("HAR-21")
def test_verify_fails_a_result_without_the_three_controls(toy, monkeypatch):
    payload = {"verdicts": {"H1": "supported"}, "controls": []}
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy, payload=payload)})
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    runner.run("toy", protocol, results)
    assert _failed(runner.verify(protocol, results, claims)) == [
        "toy: no binomial control", "toy: no min control", "toy: no zero_mean control"]


@pytest.mark.spec("HAR-22")
def test_derive_hand_cases():
    entry = {"min": 0.2, "rule": {"op": ">=", "threshold": "min", "min_n": 30}}
    assert runner.rule_of(entry, "pilot") == (">=", 0.2, 30)
    assert runner.rule_of({"rule": {"op": "<", "threshold": 5, "min_n": 1}}, "pilot") == ("<", 5, 1)
    assert runner.derive({"value": 0.2, "n": 30}, entry, "confirmatory") == "supported"
    assert runner.derive({"value": 0.19, "n": 30}, entry, "confirmatory") == "refuted"
    assert runner.derive({"value": 0.9, "n": 29}, entry, "confirmatory") == "not_tested"
    assert runner.derive({"value": 0.9, "n": 40, "tested": False}, entry, "confirmatory") == "not_tested"
    assert runner.derive({"value": None, "n": 40}, entry, "confirmatory") == "not_tested"
    assert runner.derive({"value": None, "n": 0}, entry, "confirmatory") == "not_tested"
    assert runner.derive({"value": 0.9, "n": 0, "tested": False}, entry, "confirmatory") == "not_tested"
    below = {"max": 0.9, "rule": {"op": "<", "threshold": "max", "min_n": 2}}
    assert runner.derive({"value": 0.9, "n": 2}, below, "confirmatory") == "refuted"
    assert runner.derive({"value": 0.89, "n": 2}, below, "confirmatory") == "supported"
    for broken in ({"min": 0.2}, None, {"rule": {"op": "==", "threshold": 1, "min_n": 1}},
                   {"rule": {"op": ">=", "threshold": "absent", "min_n": 1}},
                   {"rule": {"op": ">=", "threshold": 1}}, {"rule": {"op": ">=", "threshold": True, "min_n": 1}}):
        with pytest.raises(ValueError):
            runner.derive({"value": 0.9, "n": 40}, broken, "confirmatory")
    for leaf in ({"value": 0.9}, {"value": 0.9, "n": 0}, {"value": None, "n": -1},
                 {"value": 0.9, "n": True}, {"value": "high", "n": 40}):
        with pytest.raises(ValueError):
            runner.derive(leaf, entry, "confirmatory")
    kinds = {"min": 0.2, "rule": {"op": ">=", "threshold": "min", "min_n": {"pilot": 7, "confirmatory": 20}}}
    assert runner.rule_of(kinds, "pilot") == (">=", 0.2, 7) and runner.rule_of(kinds, "confirmatory") == (">=", 0.2, 20)
    assert runner.derive({"value": 0.5, "n": 10}, kinds, "pilot") == "supported"
    assert runner.derive({"value": 0.5, "n": 10}, kinds, "confirmatory") == "not_tested"
    with pytest.raises(ValueError):
        runner.rule_of({"rule": {"op": ">=", "threshold": 1, "min_n": {"pilot": 7}}}, "confirmatory")
    margin = {"margin": 0.05, "rule": {"op": "<", "threshold": "margin", "min_n": 50,
                                       "refuted": {"op": ">", "threshold": "margin"}}}
    # shortfall interval [lower, upper]: below the margin, above it, or across it
    assert runner.derive({"value": 0.04, "refuted_value": -0.01, "n": 50}, margin, "pilot") == "supported"
    assert runner.derive({"value": 0.12, "refuted_value": 0.06, "n": 50}, margin, "pilot") == "refuted"
    assert runner.derive({"value": 0.08, "refuted_value": 0.01, "n": 50}, margin, "pilot") == "not_tested"
    assert runner.derive({"value": 0.08, "refuted_value": None, "n": 50}, margin, "pilot") == "not_tested"
    with pytest.raises(ValueError):
        malformed = {**margin, "rule": {**margin["rule"], "refuted": {"op": "!="}}}
        runner.derive({"value": 0.08, "n": 50}, malformed, "pilot")


@pytest.mark.spec("HAR-22", "HAR-6")
@pytest.mark.parametrize("payload, failed, claim", [
    ({"verdicts": {"H1": "supported"}, "controls": CONTROLS}, [],
     "unbacked (verdict=supported, evidence=no, data=real, run=confirmatory)"),
    ({"verdicts": {"H1": "supported"}, "controls": CONTROLS,
      "evidence": {"H1": {"value": 0.1, "n": 40}}},
     ["toy: verdict H1 follows from its evidence"],
     "unbacked (verdict=supported, evidence=yes, data=real, run=confirmatory)"),
    ({"verdicts": {"H1": "supported"}, "controls": CONTROLS,
      "evidence": {"H1": {"value": 0.9, "n": 29}}},
     ["toy: verdict H1 follows from its evidence"],
     "unbacked (verdict=supported, evidence=yes, data=real, run=confirmatory)"),
    ({"verdicts": {"H1": "supported"}, "controls": CONTROLS, "evidence": EVIDENCE}, [], "backed"),
])
def test_a_stated_verdict_backs_nothing_without_evidence_that_derives_it(toy, monkeypatch, payload, failed, claim):
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy, payload=payload)})
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    runner.run("toy", protocol, results)
    checks = runner.verify(protocol, results, claims)
    assert _failed(checks) == failed
    assert {label: detail for label, _, detail in checks}["claim T: not in paper unless backed"] == claim


@pytest.mark.spec("HAR-23")
def test_ledger_chains_runs_and_a_file_run_did_not_write_fails(small_run):
    protocol, results, claims, path = small_run
    runner.run("toy", protocol, results)
    lines = (results / "ledger.jsonl").read_text().splitlines()
    first, second = map(json.loads, lines)
    assert first["previous"] == "" and second["previous"] == runner._sha(lines[0].encode())
    assert first["payload_sha256"] == json.loads(path.read_text())["manifest"]["payload_sha256"]
    assert set(first) == {*runner.LEDGER_KEYS, "previous"}
    assert runner.runs(results, "toy") == [first, second] and runner.runs(results, "other") == []
    assert runner.ledger_problems(results) == []
    doc = json.loads(path.read_text())
    doc["payload"]["cells"][0]["value"] = 0.99
    doc["manifest"]["payload_sha256"] = runner._payload_sha(doc["payload"])
    path.write_text(json.dumps(doc))
    assert _failed(runner.verify(protocol, results, claims, rerun=False)) == ["toy: written by run (last ledger line)"]
    (results / "ledger.jsonl").write_text(lines[1] + "\n")
    assert runner.ledger_problems(results) == ["ledger line 1: does not follow the line before it"]
    assert "ledger line 1: does not follow the line before it" in _failed(
        runner.verify(protocol, results, claims, rerun=False))


@pytest.mark.spec("HAR-23")
def test_design_changed_after_the_run_and_a_relabelled_pilot_fail(toy, monkeypatch):
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy, "pilot")})
    runner.run("toy", protocol, results)
    assert _failed(runner.verify(protocol, results, claims)) == []
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy, "confirmatory")})
    runner.run("toy", protocol, results)
    checks = runner.verify(protocol, results, claims)
    assert _failed(checks) == ["toy: not a relabelled pilot"]
    assert {label: detail for label, _, detail in checks}["claim T: not in paper unless backed"].startswith("unbacked")
    (toy / "design/toy.md").write_text(DESIGN.replace("## Prediction\nH1 text.", "## Prediction\nH1, as seen."))
    assert "toy: design unchanged since run" in _failed(runner.verify(protocol, results, claims, rerun=False))


GATES = ("# Vision\n\n## Gates\n| Gate | Date | Passes if |\n|---|---|---|\n"
         "| G0 | 2027-01-10 | a |\n| G1 | 2027-02-07 | b |\n")


@pytest.mark.spec("HAR-24")
def test_stages_follow_the_proof_on_disk(toy, monkeypatch):
    _write(toy, {"design/idea.md": "## Question\nH1 text.\n", "VISION.md": GATES})
    rows = {row["name"]: row for row in flow.stages(toy)}
    assert rows["toy"] == {"name": "toy", "proof": ["design", "code"], "next": "/run-experiment",
                           "blocked": ["no result file"]}
    assert rows["idea"]["proof"] == [] and rows["idea"]["next"] == "/design"
    assert rows["idea"]["blocked"] == [f"design has no {s}" for s in trace.DESIGN_SECTIONS[1:]]
    assert flow.design_gate(toy, "toy") == []
    assert flow.design_gate(toy, "absent")[-1] == "absent: Question names no protocol hypothesis"
    (toy / "design/idea.md").write_text(DESIGN)
    assert {r["name"]: r for r in flow.stages(toy)}["idea"] == {
        "name": "idea", "proof": ["design"], "next": "/write-code", "blocked": ["no module experiments/idea.py"]}
    runner.run("toy", toy / "protocol/protocol.json", toy / "results")
    row = flow.stages(toy)[1]
    assert row["proof"] == ["design", "code", "run", "verify"] and row["next"] == "/write-paper"
    assert row["blocked"] == ["claim T unbacked (verdict=supported, evidence=no, data=synthetic, run=pilot)"]
    (toy / "protocol/protocol.json").write_text(json.dumps({**PROTOCOL, "seed": 2}))
    row = flow.stages(toy)[1]
    assert row["proof"] == ["design", "code", "run"] and row["next"] == "/verify-results"
    assert row["blocked"] == ["protocol unchanged since run"]
    assert flow.status(toy, "2027-01-11") == (
        "Research flow, derived from the files (python -m harness status). VISION.md fixes the direction.\n"
        "gate date passed: G0 2027-01-10\nnext gate: G1 2027-02-07\n"
        "idea: proof for [design], next /write-code, blocked by: no module experiments/idea.py\n"
        "toy: proof for [design code run], next /verify-results, blocked by: protocol unchanged since run\n")
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy)})
    runner.run("toy", toy / "protocol/protocol.json", toy / "results")
    assert flow.stages(toy)[1] == {"name": "toy", "proof": ["design", "code", "run", "verify", "claim"],
                                   "next": "-", "blocked": []}


def _decision(text):
    return json.loads(text)["hookSpecificOutput"].get("permissionDecision") if text else None


@pytest.mark.spec("HAR-25")
def test_hooks_refuse_edits_until_the_stage_and_the_skill_have_proof(toy):
    session = uuid.uuid4().hex

    def event(kind, tool, **tool_input):
        return {"hook_event_name": kind, "tool_name": tool, "session_id": session, "tool_input": tool_input}

    def edit(path, tool="Edit"):
        return hooks.respond(event("PreToolUse", tool, file_path=str(toy / path)), toy)

    def invoke(skill):
        assert hooks.respond(event("PostToolUse", "Skill", skill=skill), toy) == ""

    assert hooks.respond({"hook_event_name": "SessionStart", "source": "compact"}, toy) == flow.status(toy)
    assert hooks.respond({"hook_event_name": "Notification"}, toy) == ""
    for path in ("results/toy.json", "results/ledger.jsonl", "paper/generated/numbers.tex", "protocol/FROZEN.sha256"):
        assert _decision(edit(path, "Write")) == "deny"
    refusal = json.loads(edit("experiments/new.py", "Write"))["hookSpecificOutput"]
    assert refusal["permissionDecision"] == "deny"
    assert "design/new.md is incomplete" in refusal["permissionDecisionReason"]
    (toy / "pyproject.toml").write_text('[tool.harness]\ncode = ["experiments", "lib"]\nspec = ["lib"]\n'
                                        'paper_skills = ["prose"]\n')
    governed = {"experiments/toy.py": ["run-experiment"], "lib/mod.py": ["write-code"], "spec/a.md": ["write-code"],
                "tests/test_a.py": ["write-code"], "paper/main.tex": ["write-paper", "prose"],
                "design/new.md": ["design"], "research_notes/gap.md": ["survey"], "VISION.md": ["research-vision"],
                "protocol/protocol.json": ["research-vision"], "README.md": [], "docs/x.md": []}
    for path, skills in governed.items():
        assert hooks.governing(path, toy) == skills
        answer = edit(path)
        assert (_decision(answer) == "deny") is bool(skills)
        assert all(f"`{skill}`" in answer for skill in skills)
    invoke("write-paper")
    assert "`prose`" in edit("paper/main.tex") and "`write-paper`" not in edit("paper/main.tex")
    invoke("plugin:prose")
    assert edit("paper/main.tex") == ""
    invoke("design")
    (toy / "design/new.md").write_text(DESIGN)
    assert _decision(edit("experiments/new.py", "Write")) == "deny"
    invoke("run-experiment")
    assert edit("experiments/new.py", "Write") == "" and edit("experiments/toy.py") == ""
    runner.run("toy", toy / "protocol/protocol.json", toy / "results")
    note = json.loads(edit("experiments/toy.py"))["hookSpecificOutput"]
    assert "permissionDecision" not in note
    assert f"amendment|deviation {runner._module_sha(toy, 'toy')[:12]}: rationale" in note["additionalContext"]


@pytest.mark.spec("HAR-25")
def test_commands_wait_for_their_skill_and_a_commit_for_a_clean_check(toy):
    session = uuid.uuid4().hex

    def bash(command):
        return hooks.respond({"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": session,
                              "tool_input": {"command": command}}, toy)

    assert "`run-experiment`" in bash("cd x && .venv/bin/python -m harness run toy")
    assert "`write-paper`" in bash("python -m harness paper")
    assert bash("python -m harness verify") == "" and bash("python -m harness status") == ""
    assert bash("grep -rn 'python -m harness run' docs") == ""
    for skill in ("run-experiment", "write-paper"):
        hooks.respond({"hook_event_name": "PostToolUse", "tool_name": "Skill", "session_id": session,
                       "tool_input": {"skill": skill}}, toy)
    assert bash(".venv/bin/python -m harness run toy") == "" and bash("python -m harness paper") == ""
    refused = json.loads(bash("git add -A && git commit -m x"))["hookSpecificOutput"]
    assert refused["permissionDecision"] == "deny"
    assert ".claude/settings.json: differs" in refused["permissionDecisionReason"]
    project.install(toy)
    assert bash("git add -A && git commit -m x") == "" and bash("git status") == ""


@pytest.mark.spec("HAR-25")
def test_after_an_edit_or_a_run_the_hook_says_what_it_found(fake_run, toy):
    def after(tool, **tool_input):
        answer = hooks.respond({"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": tool_input}, toy)
        return json.loads(answer)["hookSpecificOutput"]["additionalContext"] if answer else ""

    assert after("Edit", file_path=str(toy / "experiments/toy.py")) == ""
    (toy / "experiments/toy.py").write_text(TOY + "LIMIT = 3  # three, because of the grid\n")
    line = len(TOY.splitlines()) + 1
    assert after("Edit", file_path=str(toy / "experiments/toy.py")) == (
        f"Fix before going on:\n- experiments/toy.py:{line}: comment explains the code: # three, because of the grid")
    assert after("Write", file_path=str(toy / "README.md")) == ""
    (toy / "paper/main.tex").write_text("We originally used 0.83 as the margin.\n")
    assert after("Write", file_path=str(toy / "paper/main.tex")) == (
        "Fix before going on:\n- main.tex:1: reads as project history, not as a result: 'originally'\n"
        "- main.tex: typed number 0.83 is not declared in typed.json")
    assert after("Bash", command=".venv/bin/python -m harness run toy") == (
        "Quote this, with its locations:\n" + flow.report(toy, "toy"))
    assert after("Bash", command="python -m harness run absent") == "" and after("Bash", command="ls") == ""


@pytest.mark.spec("HAR-25")
@pytest.mark.parametrize("command, denied", [
    ("echo '{}' > results/toy.json", True),
    ("python make.py >> ./results/ledger.jsonl", True),
    ("rm -f results/toy.json", True),
    ("mv /tmp/new.json results/toy.json", True),
    ("sed -i 's/refuted/supported/' results/toy.json", True),
    ("cp /tmp/x.json results/toy.json", True),
    ("echo 1 | tee paper/generated/numbers.tex", True),
    ("git checkout HEAD~1 -- results/", True),
    ("sha256sum protocol/protocol.json > protocol/FROZEN.sha256", True),
    ("python -c \"import pathlib; pathlib.Path('results/toy.json').write_text('{}')\"", True),
    ("ls results && rm results/toy.json", True),
    ("cat results/toy.json", False),
    ("ls -la results/ paper/generated/", False),
    ("cp results/toy.json /tmp/x.json", False),
    ("grep -c supported results/toy.json > /tmp/n", False),
    ("git add results/ && git status", False),
    ("sed -n 1,5p results/toy.json", False),
    (".venv/bin/python -m harness verify", False),
    (".venv/bin/python -m harness report toy > /tmp/r.txt", False),
    ("rm -rf build/", False),
])
def test_bash_hook_is_a_tripwire_on_the_guarded_locations(toy, command, denied):
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}}
    answer = hooks.respond(event, toy)
    assert (_decision(answer) == "deny") is denied


@pytest.mark.spec("HAR-25", "HAR-13")
def test_install_merges_hooks_and_keeps_the_projects_own(tmp_path):
    own = {"matcher": "Bash", "hooks": [{"type": "command", "command": "true"}]}
    _write(tmp_path, {".claude/settings.json": json.dumps({"hooks": {"PreToolUse": [own], "Stop": [own]}})})
    project.install(tmp_path)
    merged = json.loads((tmp_path / ".claude/settings.json").read_text())["hooks"]
    template = json.loads((project.TEMPLATES / "dot-claude/settings.json").read_text())["hooks"]
    assert merged["PreToolUse"] == [own, *template["PreToolUse"]] and merged["Stop"] == [own, *template["Stop"]]
    assert merged["SessionStart"] == template["SessionStart"]
    assert [group["matcher"] for group in template["PreToolUse"]] == ["Edit,Write,MultiEdit,NotebookEdit", "Bash"]
    assert set(template) == {"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop", "SubagentStop"}
    assert template["PostToolUse"][0]["matcher"] == "Skill,Edit,Write,MultiEdit,NotebookEdit,Bash"
    assert all("-m harness hook" in group["hooks"][0]["command"] for groups in template.values() for group in groups)
    assert project.install(tmp_path) == [] and project.stale(tmp_path) == []


@pytest.mark.spec("HAR-26")
def test_report_quotes_the_result_file(fake_run, toy, monkeypatch):
    assert flow.report(toy, "toy") == (
        "Experiment: toy, data: real, run: confirmatory, verify (no rerun): pass [results/toy.json#/manifest]\n"
        "Verdict H1: supported (0.25, n=40; protocol rule: >= 0.2 with n of at least 30) "
        "[results/toy.json#/payload/evidence/H1]\n"
        "Control chance (binomial): expected=0.1, hits=10, n=100, holds [results/toy.json#/payload/controls/0]\n"
        "Control oracle (min): value=1.0, holds [results/toy.json#/payload/controls/1]\n"
        "Control placebo (zero_mean): mean=0.0, n=30, se=0.1, holds [results/toy.json#/payload/controls/2]\n"
        "Inputs: 1 listed, 1 opened during the run; runs in the ledger: 1 [results/toy.json#/manifest/inputs_read]\n")
    payload = {"verdicts": {"H1": {"arm": "refuted"}}, "controls": [{**CONTROLS[1], "value": 0.5}]}
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy, "pilot", payload)})
    runner.run("toy", toy / "protocol/protocol.json", toy / "results")
    assert flow.report(toy, "toy") == (
        "Experiment: toy, data: real, run: pilot, verify (no rerun): fail: no binomial control; "
        "no zero_mean control; control oracle [results/toy.json#/manifest]\n"
        "Verdict H1/arm: refuted (stated by the experiment, no evidence entry) "
        "[results/toy.json#/payload/verdicts/H1/arm]\n"
        "Control oracle (min): value=0.5, FAILS [results/toy.json#/payload/controls/0]\n"
        "Inputs: 1 listed, 1 opened during the run; runs in the ledger: 2 [results/toy.json#/manifest/inputs_read]\n"
        "Not evidence: a pilot backs no claim\n")


@pytest.mark.spec("HAR-8")
def test_command_line_prints_status_report_and_hook_answers(fake_run, toy, monkeypatch, capsys):
    assert runner.main(["status"]) == 0
    assert capsys.readouterr().out == flow.status(toy)
    assert runner.main(["report"]) == 0 and runner.main(["report", "toy"]) == 0
    assert capsys.readouterr().out == flow.report(toy, "toy") * 2
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "rm results/toy.json"}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    assert runner.main(["hook"]) == 0
    assert _decision(capsys.readouterr().out) == "deny"


@pytest.mark.spec("HAR-25")
@pytest.mark.parametrize("prompt, skills", [
    ("what if the detector is the problem? could we test that", ["brainstorm"]),
    ("check the novelty against related work", ["survey"]),
    ("write the hypotheses and the threat model", ["design"]),
    ("implement the Kendall tau metric", ["write-code"]),
    ("rerun e3 as a pilot", ["run-experiment"]),
    ("is that verdict reproducible?", ["verify-results"]),
    ("tighten the abstract", ["write-paper"]),
    ("should we move the G1 threshold", ["research-vision"]),
    ("design the experiment, then run it and report the results", ["design", "run-experiment", "verify-results"]),
    ("thanks, commit that", []),
    ("<task-notification> the experiment run finished, results and paper numbers </task-notification>", []),
])
def test_router_names_the_skills_a_prompt_matches(toy, prompt, skills):
    assert hooks.route(prompt) == skills
    answer = hooks.respond({"hook_event_name": "UserPromptSubmit", "prompt": prompt}, toy)
    assert all(f"`{skill}`" in answer for skill in skills) and bool(answer) is bool(skills)


@pytest.mark.spec("HAR-27")
def test_a_refuted_verdict_is_a_claim_and_the_paper_cannot_leave_one_out(toy, monkeypatch):
    low = {"value": 0.1, "op": ">=", "threshold": ["hypotheses", "H1", "min"], "n": 40}
    payload = {"verdicts": {"H1": {"a": "supported", "b": "refuted", "c": "not_tested"}}, "effect": 0.1,
               "evidence": {"H1": {"a": EVIDENCE["H1"], "b": low, "c": {**low, "tested": False}}}, "controls": CONTROLS}
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy, payload=payload)})
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    runner.run("toy", protocol, results)

    def claim(arm, expects, in_paper=True):
        return {"id": arm.upper(), "text": "", "result": "toy", "verdict": ["H1", arm], "needs_data": "real",
                "in_paper": in_paper, "expects": expects, "numbers": {f"effect{arm.upper()}": ["effect"]}}

    claims.write_text(json.dumps([claim("a", "supported"), claim("b", "refuted", False)]))
    checks, numbers = runner.assess(protocol, results, claims)
    assert _failed(checks) == ["paper reports every verdict of toy"]
    assert {label: detail for label, _, detail in checks}["paper reports every verdict of toy"] == "H1/b, H1/c"
    assert numbers == {"effectA": 0.1, "effectB": 0.1}
    claims.write_text(json.dumps([claim("a", "supported"), claim("b", "refuted"), claim("c", "not_tested")]))
    checks, numbers = runner.assess(protocol, results, claims)
    assert _failed(checks) == [] and set(numbers) == {"effectA", "effectB", "effectC"}
    claims.write_text(json.dumps([claim("a", "supported"), claim("b", "supported"), claim("c", "pending")]))
    assert _failed(runner.assess(protocol, results, claims)[0]) == [
        "claim B: not in paper unless backed", "claim C: not in paper unless backed"]


@pytest.mark.spec("HAR-28")
def test_typed_numbers_are_declared_and_protocol_reasons_are_checked(fake_run, toy):
    protocol, results, claims = fake_run
    runner.export(protocol, results, claims)
    tex = ("We shift by \\num{0.5} spreads and by \\num{7} features. % 0.99 in a comment\n"
           "HR is \\num{\\effectSize}, that is 0.83 or 61\\%, on 3 captures.\n"
           "\\includegraphics[width=0.48\\textwidth]{f} \\vspace{-0.5em} v1.2.3; \\input{sections/method}\n")
    _write(toy, {"paper/main.tex": tex, "paper/sections/method.tex": "The margin is \\num{0.2}.\n"})
    proto = json.loads(protocol.read_text())

    def undeclared(*found):
        return [f"{name}: typed number {n} is not declared in typed.json" for name, n in found]

    assert runner.typed_number_problems(toy / "paper", proto) == undeclared(
        ("main.tex", "0.5"), ("main.tex", "0.83"), ("main.tex", "7"), ("main.tex", "61"),
        ("sections/method.tex", "0.2"))
    (toy / "paper/typed.json").write_text(json.dumps({
        "0.5": "protocol:toy.step", "0.2": "protocol:hypotheses.H1.min", "7": "features shifted, from the design",
        "0.83": "protocol:seed", "61": " "}))
    assert runner.typed_number_problems(toy / "paper", proto) == [
        "typed.json: 0.83 is declared as protocol:seed but the protocol holds 1 there",
        *undeclared(("main.tex", "61"))]
    assert "main.tex: typed number 61 is not declared in typed.json" in _failed(
        runner.verify(protocol, results, claims, rerun=False))


@pytest.mark.spec("HAR-10")
def test_comment_problems_keep_pins_and_directives_only():
    code = ('"""One line."""\n'
            "x = 1  # [SWS_IdsM_00503] [MET-7]\n"
            "y = 2  # noqa: E501\n"
            "# the next line doubles x\n"
            "z = x * 2  # doubled\n"
            'def f():\n    """First line.\n\n    More.\n    """\n'
            's = "# not a comment"\n')
    assert trace.comment_problems(code) == [
        "4: comment explains the code: # the next line doubles x", "5: comment explains the code: # doubled",
        "7: docstring longer than one line"]


@pytest.mark.spec("HAR-10", "HAR-14")
def test_check_points_at_the_line_of_an_explanatory_comment(toy):
    project.install(toy)
    (toy / "experiments/toy.py").write_text(TOY + "LIMIT = 3  # three, because of the grid\n")
    line = len(TOY.splitlines()) + 1
    assert project.check(toy) == [f"experiments/toy.py:{line}: comment explains the code: # three, because of the grid"]


@pytest.mark.spec("HAR-25")
def test_handover_blocks_numbers_without_a_location_and_unchecked_work(fake_run, toy, monkeypatch):
    def stop(message, active=False):
        return hooks.respond({"hook_event_name": "Stop", "stop_hook_active": active,
                              "last_assistant_message": message}, toy)

    located = "toy: H1 supported, effect 0.25 (25%) against 0.2, from results/toy.json"
    assert hooks.handover(located, toy) == [] and stop(located) == ""
    assert hooks.handover("Refactored the loader in 0.4 s; ruff 0.17.7 is clean.", toy) == []
    assert hooks.handover("see experiments/toy.py:12 and design/toy.md for H1", toy) == []
    invented = "H1 is supported with an effect of 0.31, about 31% over chance.\nNothing else changed."
    assert hooks.handover(invented, toy) == [
        '`0.31` in "H1 is supported with an effect of 0.31, about 31% over chance." '
        "is in no result file and not in the protocol",
        '`31%` in "H1 is supported with an effect of 0.31, about 31% over chance." '
        "is in no result file and not in the protocol",
        "the message states results and names no `results/<name>.json`; quote `python -m harness report`"]
    answer = json.loads(stop(invented))
    assert answer["decision"] == "block" and "`0.31`" in answer["reason"]
    assert stop(invented, active=True) == ""
    cooled = {"hook_event_name": "Stop", "session_id": uuid.uuid4().hex, "last_assistant_message": invented}
    assert hooks.respond(cooled, toy) != "" and hooks.respond(cooled, toy) == ""
    monkeypatch.setattr(hooks, "COOLDOWN_SECONDS", 0)
    assert hooks.respond(cooled, toy) != ""
    project.install(toy)
    (toy / "experiments/toy.py").write_text(TOY + "LIMIT = 3  # three, because of the grid\n")
    assert hooks.handover("done", toy) == []
    monkeypatch.setattr(runner, "_git", lambda *args: " M experiments/toy.py")
    assert [p.split(":")[0] for p in hooks.handover("done", toy)] == ["experiments/toy.py"]


@pytest.mark.spec("HAR-29")
def test_a_changed_plan_needs_its_rationale_before_the_next_run(small_run):
    protocol, results, _, path = small_run
    toy = protocol.parents[1]
    earlier = json.loads(path.read_text())["manifest"]["design_sha256"]
    assert runner.plan_problems(toy, results, "toy") == [] and runner.plan_problems(toy, results, "absent") == []
    record = toy / "design/toy.md"
    record.write_text(DESIGN.replace("## Prediction\nH1 text.", "## Prediction\nH1, on the other grid."))
    owed = (f"toy: design changed since its last run; add to `## Changes` in design/toy.md a line "
            f"`- YYYY-MM-DD amendment|deviation {earlier[:12]}: rationale`")
    assert runner.plan_problems(toy, results, "toy") == [owed]
    with pytest.raises(PermissionError) as refusal:
        runner.run("toy", protocol, results)
    assert str(refusal.value) == owed
    for line in (f"- 2026-12-22 amendment {earlier[:12]}:", f"- 2026-12-22 pivot {earlier[:12]}: better grid",
                 "- 2026-12-22 amendment 000000000000: better grid", f"- amendment {earlier[:12]}: better grid"):
        record.write_text(record.read_text().split("## Changes")[0] + f"## Changes\n{line}\n")
        assert runner.plan_problems(toy, results, "toy") == [owed]
    text = record.read_text().split("## Changes")[0]
    record.write_text(text + f"## Changes\n- 2026-12-22 amendment {earlier[:12]}: the grid missed the regime\n")
    assert runner.plan_problems(toy, results, "toy") == []
    assert len(runner.runs(results, "toy")) == 1
    runner.run("toy", protocol, results)
    assert len(runner.runs(results, "toy")) == 2 and runner.plan_problems(toy, results, "toy") == []


@pytest.mark.spec("HAR-25")
def test_router_asks_for_the_stage_when_a_prompt_touches_many(toy):
    prompt = "brainstorm an idea, survey it, design, implement, run, verify and write the paper"
    assert len(hooks.route(prompt)) > hooks.MAX_ROUTED
    answer = hooks.respond({"hook_event_name": "UserPromptSubmit", "prompt": prompt}, toy)
    assert "python -m harness status" in answer and "`survey`" not in answer


@pytest.mark.spec("HAR-13")
def test_skills_stay_short():
    for skill in sorted((project.TEMPLATES / "dot-claude/skills").glob("*/SKILL.md")):
        assert len(skill.read_text().splitlines()) <= 60, skill.parent.name


@pytest.mark.spec("HAR-29")
def test_a_changed_module_needs_its_decision_and_recording_it_is_no_change_of_plan(small_run):
    protocol, results, _, path = small_run
    toy = protocol.parents[1]
    manifest = json.loads(path.read_text())["manifest"]
    (toy / "experiments/toy.py").write_text(TOY.replace("range(3)", "range(4)"))
    owed = ("toy: module changed since its last run; add to `## Changes` in design/toy.md a line "
            f"`- YYYY-MM-DD amendment|deviation {manifest['module_sha256'][:12]}: rationale`")
    assert runner.plan_problems(toy, results, "toy") == [owed]
    with pytest.raises(PermissionError):
        runner.run("toy", protocol, results)
    decision = f"- 2026-12-22 deviation {manifest['module_sha256'][:12]}: the grid needs a fourth cell to reach H1\n"
    (toy / "design/toy.md").write_text(DESIGN + "## Changes\n" + decision)
    assert runner._design_sha(toy, "toy") == manifest["design_sha256"]
    assert runner.plan_problems(toy, results, "toy") == []
    (toy / "design/toy.md").write_text(DESIGN.replace("## Design\nH1 text.", "## Design\nFour cells.")
                                       + "## Changes\n" + decision)
    assert runner.plan_problems(toy, results, "toy") == [
        owed.replace("module", "design").replace(manifest["module_sha256"][:12], manifest["design_sha256"][:12])]


@pytest.mark.spec("HAR-30")
def test_prose_problems_flag_history_and_spare_results_and_the_artifact_section(fake_run, toy):
    tex = ("\\section{Results}\n"
           "Top-3 localisation is \\num{\\effectSize} against a chance level of \\num{0.2}.\n"
           "We originally planned five detectors; the protocol was amended on 2026-12-19.\n"
           "After the review we decided to rerun E3 (commit f3a9155, see results/e3_grid.json).\n"
           "The decoder is from prior work~\\cite{amended2026} and Figure~\\ref{fig:results/grid}. % rerun later\n"
           "The harness checks every number.\n"
           "\\section{Artifact availability}\n"
           "The run ledger and results/ are released; the pilot run of 2026-12-20 is included.\n"
           "\\subsection{Deviations from the plan}\n"
           "D was 97 and was replaced by 82 before any result.\n"
           "\\section{Discussion}\n"
           "Initially surprising, the gap persists.\n")
    (toy / "paper/main.tex").write_text(tex)
    assert runner.prose_problems(toy / "paper") == [
        "main.tex:3: reads as project history, not as a result: 'originally'",
        "main.tex:4: reads as project history, not as a result: 'After the review'",
        "main.tex:6: reads as project history, not as a result: 'harness'",
        "main.tex:12: reads as project history, not as a result: 'Initially'"]
    protocol, results, claims = fake_run
    assert "main.tex:6: reads as project history, not as a result: 'harness'" in _failed(
        runner.verify(protocol, results, claims, rerun=False))


@pytest.mark.spec("HAR-31")
def test_style_counts_words_and_names_contractions_and_informal_words():
    long_sentence = ("The first method ranks every feature by the size of its residual, and the second method ranks\n"
                     "every feature by the tail probability that the benign calibration set gives to it.\n")
    assert len(long_sentence.split()) == 31
    text = ("# Heading with a lot of words\n"
            "The detector reads 82 features. It doesn't use the payload.\n"
            "This result is very clear.\n"
            + long_sentence +
            "| a lot | really |\n"
            "```\nx = \"it's really code\"\n```\n"
            "The margin is $0.05$ for \\hrk{3}; the threshold is fixed.\n")
    assert style.problems(text) == ['2: contraction "doesn\'t"', "3: informal wording 'very'",
                                    "4: sentence of 31 words, the limit is 25"]
    exactly = " ".join(["word"] * 25) + ". " + " ".join(["word"] * 26) + "."
    assert style.problems(exactly) == ["1: sentence of 26 words, the limit is 25"]
    assert style.problems("") == []


@pytest.mark.spec("HAR-31", "HAR-25")
def test_the_hook_reports_style_after_an_edit_to_prose(toy):
    (toy / "design/toy.md").write_text(DESIGN + "This is really the plan.\n")
    line = len(DESIGN.splitlines()) + 1
    answer = hooks.respond({"hook_event_name": "PostToolUse", "tool_name": "Edit",
                            "tool_input": {"file_path": str(toy / "design/toy.md")}}, toy)
    assert json.loads(answer)["hookSpecificOutput"]["additionalContext"] == (
        f"Fix before going on:\n- design/toy.md:{line}: informal wording 'really'")
    (toy / "notes.md").write_text("This is really a note.\n")
    assert hooks.respond({"hook_event_name": "PostToolUse", "tool_name": "Edit",
                          "tool_input": {"file_path": str(toy / "notes.md")}}, toy) == ""


def _watched(tmp_path, body, tools=()):
    with observe.watch(tmp_path, ("guarded",), tools) as seen:
        body()
    return seen


@pytest.mark.spec("HAR-20")
def test_watch_sees_deletes_renames_python_writes_and_programs(tmp_path):
    _write(tmp_path, {"a.txt": "a", "b.txt": "b", "lib/mod.py": "x = 1\n", "guarded/x.json": "{}", "in.bin": "i"})
    seen = _watched(tmp_path, lambda: ((tmp_path / "lib/mod.py").write_text("x = 2\n"),
                                       os.rename(tmp_path / "a.txt", tmp_path / "c.txt"),
                                       os.remove(tmp_path / "b.txt")))
    assert seen["writes"] == {"lib/mod.py", "a.txt", "c.txt", "b.txt"}
    for body in (lambda: os.remove(tmp_path / "guarded/x.json"),
                 lambda: os.rename(tmp_path / "in.bin", tmp_path / "guarded/y.json"),
                 lambda: os.system("true"),
                 lambda: subprocess.run(["cat", str(tmp_path / "in.bin")], check=True)):
        with pytest.raises(PermissionError):
            _watched(tmp_path, body)
    listed = _watched(tmp_path, lambda: subprocess.run(["cat", "in.bin"], cwd=tmp_path, check=True), tools=("cat",))
    assert listed["reads"] == {"in.bin"}
    with pytest.raises(PermissionError):
        _watched(tmp_path, lambda: subprocess.run(["cat", "guarded/x.json"], cwd=tmp_path), ("cat",))
    with pytest.raises(PermissionError) as removed:
        _watched(tmp_path, observe._ACTIVE.clear)
    assert "watch on file access was removed" in str(removed.value)


@pytest.mark.spec("HAR-20")
def test_run_wants_every_input_opened_and_no_undeclared_file_anywhere(toy, monkeypatch, tmp_path_factory):
    protocol, results = toy / "protocol/protocol.json", toy / "results"
    _write(toy, {"data/second.bin": "more"})
    outside = tmp_path_factory.mktemp("elsewhere") / "cache.json"
    outside.write_text("0.97")
    both = ("data/capture.bin", "data/second.bin")

    def reads_all_and(extra):
        return _module(toy, lambda: [(toy / p).read_bytes() for p in both] and extra(), inputs=both)

    cases = [(_module(toy, lambda: (toy / both[0]).read_bytes() and None, inputs=both),
              "1 of its 2 INPUTS were never opened: ['data/second.bin']"),
             (reads_all_and(lambda: outside.read_text() and None), "not in INPUTS"),
             (reads_all_and(lambda: subprocess.run(["true"]) and None), "may not start true"),
             (reads_all_and(lambda: {"verdicts": {"H1": "supported"}, "controls": CONTROLS, "effect": float("nan")}),
              "the payload holds nan")]
    for module, message in cases:
        monkeypatch.setattr(runner, "registry", lambda module=module: {"toy": module})
        with pytest.raises((PermissionError, ValueError)) as refusal:
            runner.run("toy", protocol, results)
        assert message in str(refusal.value)
    scratch = outside.with_name("made-by-the-run.txt")
    module = reads_all_and(lambda: (scratch.write_text("x"), scratch.read_text()) and None)
    module.TOOLS = ["true"]
    monkeypatch.setattr(runner, "registry", lambda: {"toy": module})
    manifest = json.loads(runner.run("toy", protocol, results).read_text())["manifest"]
    assert manifest["inputs_read"] == list(both)
    assert manifest["tools"] == runner.tool_versions(["true"]) and len(manifest["tools"]["true"]) == 64
    monkeypatch.setattr(runner, "tool_versions", lambda tools: {tool: "another build" for tool in tools})
    assert "toy: tools unchanged since run" in _failed(
        runner.verify(protocol, results, toy / "paper/claims.json", rerun=False))


@pytest.mark.spec("HAR-1")
def test_code_hash_covers_every_file_and_the_environment_every_distribution(toy, monkeypatch):
    code, environment = runner.code_sha(), runner.environment_sha()
    (toy / "experiments/grid.yaml").write_text("k: [1, 2]\n")
    assert runner.code_sha() != code
    monkeypatch.setenv("PYTHONHASHSEED", "7")
    assert runner.environment_sha() != environment
    monkeypatch.undo()
    monkeypatch.setattr(runner.metadata, "distributions", lambda: [])
    assert runner.environment_sha() != environment


@pytest.mark.spec("HAR-23")
def test_a_confirmatory_run_needs_a_committed_tree_and_one_outcome(toy, monkeypatch):
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    first = {"verdicts": {"H1": "supported"}, "evidence": EVIDENCE, "controls": CONTROLS, "effect": 0.25}
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy, payload=first)})
    monkeypatch.setattr(runner, "_git", lambda *args: " M experiments/toy.py" if args[0] == "status" else "")
    runner.run("toy", protocol, results)
    assert _failed(runner.verify(protocol, results, claims)) == ["toy: run from a committed tree"]
    monkeypatch.setattr(runner, "_git", lambda *args: "")
    runner.run("toy", protocol, results)
    assert _failed(runner.verify(protocol, results, claims)) == []
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy, payload={**first, "effect": 0.3})})
    runner.run("toy", protocol, results)
    earlier = runner.runs(results, "toy")[0]["payload_sha256"][:12]
    label = "toy: one confirmatory outcome, or each other one explained as a deviation"
    failing = {name: detail for name, ok, detail in runner.verify(protocol, results, claims) if not ok}
    assert failing == {label: earlier}
    explained = f"## Changes\n- 2026-12-22 deviation {earlier}: a cell was mislabelled\n"
    (toy / "design/toy.md").write_text(DESIGN + explained)
    assert _failed(runner.verify(protocol, results, claims, rerun=False)) == []
    committed = (results / "ledger.jsonl").read_text()
    monkeypatch.setattr(runner, "_git", lambda *args: committed if args[0] == "show" else "")
    assert runner.ledger_problems(results) == []
    lines = committed.splitlines()
    (results / "ledger.jsonl").write_text("\n".join(lines[1:]) + "\n")
    assert runner.ledger_problems(results)[0] == "ledger: lines that were committed have been changed or removed"


@pytest.mark.spec("HAR-6")
def test_synthetic_data_backs_no_claim_whatever_the_claim_asks_for(toy, monkeypatch):
    module = types.SimpleNamespace(DATA_KIND="synthetic", RUN_KIND="confirmatory", run=lambda proto: {
        "verdicts": {"H1": "supported"}, "evidence": EVIDENCE, "controls": CONTROLS})
    monkeypatch.setattr(runner, "registry", lambda: {"toy": module})
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    claims.write_text(json.dumps([{"id": "T", "text": "", "result": "toy", "verdict": ["H1"],
                                   "needs_data": "synthetic", "in_paper": True}]))
    runner.run("toy", protocol, results)
    found = {label: detail for label, ok, detail in runner.verify(protocol, results, claims) if not ok}
    assert found == {"claim T: not in paper unless backed":
                     "unbacked (verdict=supported, evidence=yes, data=synthetic, run=confirmatory)"}


@pytest.mark.spec("HAR-27")
def test_a_confirmatory_result_cannot_be_left_out_of_the_claims(toy, monkeypatch):
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy)})
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    runner.run("toy", protocol, results)
    label = "paper reports every verdict of toy"
    for listed, failed in (([], [label]), ([{"id": "T", "text": "", "result": "toy", "verdict": ["H1"],
                                              "needs_data": "real", "in_paper": False, "omitted": "  "}], [label]),
                           ([{"id": "T", "text": "", "result": "toy", "verdict": ["H1"], "needs_data": "real",
                              "in_paper": False, "omitted": "superseded by the Tier 2 run"}], [])):
        claims.write_text(json.dumps(listed))
        assert _failed(runner.verify(protocol, results, claims, rerun=False)) == failed


@pytest.mark.spec("HAR-16")
def test_vision_evidence_must_pass_verify(fake_run, toy):
    protocol, results, claims = fake_run
    runner.export(protocol, results, claims)
    vision_text = VISION.replace("`results/real.json`", "`results/toy.json`")
    _write(toy, {"VISION.md": vision_text, "research_notes/gap.md": "note",
                 "pyproject.toml": '[tool.harness]\ncode = ["experiments"]\nspec = []\nvision = "VISION.md"\n'})
    assert vision._cited(toy, "VISION.md") == [("RQ1", "results/toy.json")]
    assert _failed(runner.verify(protocol, results, claims, rerun=False)) == []
    (toy / "data/capture.bin").write_text("other frames")
    assert "vision RQ1: its evidence passes verify" in _failed(runner.verify(protocol, results, claims, rerun=False))


@pytest.mark.spec("HAR-9")
def test_a_test_that_asserts_nothing_is_a_broken_link(tmp_path):
    hollow = ("import pytest\n\n\n@pytest.mark.spec('A-1')\ndef test_f():\n    f()\n\n\n"
              "@pytest.mark.spec('A-1')\ndef test_g():\n    with pytest.raises(ValueError):\n        f()\n\n\n"
              "def helper():\n    pass\n")
    _write(tmp_path, {"spec/a.md": SPEC, "pkg/mod.py": CODE, "tests/test_a.py": hollow})
    assert trace.hollow_tests(tmp_path / "tests") == ["test_a.py::test_f: asserts nothing"]
    assert trace.problems(tmp_path, ["pkg"]) == ["test_a.py::test_f: asserts nothing"]


@pytest.mark.spec("HAR-14")
def test_project_code_may_not_import_the_harness(toy):
    project.install(toy)
    disarm = "\n\ndef disarm():\n    from harness import observe\n    return observe\n"
    (toy / "experiments/toy.py").write_text(TOY + disarm)
    line = len(TOY.splitlines()) + 4
    assert project.check(toy) == [f"experiments/toy.py:{line}: project code imports the harness"]
    assert trace.harness_imports(toy, ["experiments"]) == project.check(toy)


GUARD_CASES = [
    ("rm results/toy.json # -m harness", True),
    ("python -m harness verify; rm results/toy.json", True),
    ("touch /tmp/harness-abc123-skill-write-paper", True),
    ("python -u -m harness run toy", True),
    ("env OMP_NUM_THREADS=1 python3.12 -m harness paper", True),
    ("python - <<'EOF'\nfrom pathlib import Path\nPath('results/toy.json').write_text('{}')\nEOF", True),
    ("python - <<'EOF'\nopen('results/toy.json', 'w').write('{}')\nEOF", True),
    ("python - <<'EOF'\nprint('rm results/toy.json is what the guard refuses')\nEOF", False),
    ("TZ=UTC .venv/bin/python -m harness verify", False),
    ("echo python -m harness run toy", False),
]


@pytest.mark.spec("HAR-25")
@pytest.mark.parametrize("command, denied", GUARD_CASES)
def test_bash_guard_reads_the_command_not_a_substring(toy, command, denied):
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": uuid.uuid4().hex,
             "tool_input": {"command": command}}
    assert (_decision(hooks.respond(event, toy)) == "deny") is denied


BIB = """@inproceedings{arp2022,
  title = {Dos and Don'ts of Machine Learning in Computer Security},
  author = {Arp, Daniel and others},
  doi = {10.5555/arp2022},
  year = 2022,
}

@article{memory2026,
  title = "A paper somebody remembered",
  year = {2026},
}

@misc{shap2017,
  title = {A Unified Approach to Interpreting Model Predictions},
  eprint = {1705.07874},
}
"""


@pytest.mark.spec("HAR-32")
def test_references_need_an_identifier_that_resolves_to_the_cited_title(tmp_path):
    _write(tmp_path, {"paper/refs.bib": BIB,
                      "research_notes/gap.md": "See https://doi.org/10.5555/gone. and arXiv:1705.07874.\n"})
    found = refs.entries(BIB)
    assert sorted(found) == ["arp2022", "memory2026", "shap2017"]
    assert found["arp2022"]["doi"] == "10.5555/arp2022" and found["memory2026"]["title"].startswith("A paper")
    assert refs.problems(tmp_path) == ["paper/refs.bib: memory2026 has no doi, eprint or url"]
    # 4 shared words of 4 + 4 - 4 + 2 = 6 distinct ones
    assert refs.overlap("Dos and Don'ts of ML", "dos, and of ML security") == pytest.approx(4 / 7)
    assert refs.overlap("", "") == 0.0
    handle = "https://doi.org/api/handles/"
    registry = {handle + "10.5555/arp2022": '{"responseCode": 1}', handle + "10.5555/other": '{"responseCode": 1}',
                "https://api.crossref.org/works/10.5555/arp2022":
                json.dumps({"message": {"title": ["A Study"], "subtitle": ["of something else entirely"]}}),
                "https://export.arxiv.org/api/query?max_results=200&id_list=1705.07874,2599.99999":
                "<feed><title>query</title><entry><id>http://arxiv.org/abs/1705.07874v2</id>"
                "<title>A Unified Approach to\n Interpreting Model Predictions</title></entry></feed>"}

    def fetch(url):
        if url not in registry:
            raise urllib.error.HTTPError(url, 404, "not found", {}, None)
        return registry[url]

    def unreachable(url):
        raise urllib.error.HTTPError(url, 429, "too many requests", {}, None)

    assert refs.doi_title("10.5555/arp2022", fetch) == "A Study of something else entirely"
    assert refs.doi_title("10.5555/other/text", fetch) == "" and refs.doi_title("10.5555/gone", fetch) is None
    assert refs.arxiv_titles({"1705.07874", "2599.99999"}, fetch) == {
        "1705.07874": "A Unified Approach to Interpreting Model Predictions"}
    assert refs.arxiv_titles(set(), unreachable) == {}
    _write(tmp_path, {"research_notes/gap.md": "https://doi.org/10.5555/gone. arXiv:1705.07874, arXiv:2599.99999\n"})
    assert refs.online_problems(tmp_path, fetch) == [
        'paper/refs.bib: arp2022: 10.5555/arp2022 is registered as "A Study of something else entirely", '
        "not as the cited title",
        "research_notes/gap.md: 10.5555/gone does not resolve",
        "research_notes/gap.md: arXiv:2599.99999 does not resolve"]
    silent = refs.online_problems(tmp_path, unreachable)
    assert silent[0] == "arXiv could not be asked (HTTP Error 429: too many requests); 2 identifiers are unchecked"
    assert all("could not be checked" in line for line in silent[1:]) and len(silent) == 3


@pytest.mark.spec("HAR-33")
def test_rule_problems_and_power_hand_computed():
    proto = {"hypotheses": {"H1": {"min": 0.2, "rule": {"op": ">=", "threshold": "min", "min_n": 30,
                                                        "min_effect": 0.1}},
                            "H2": {"max": 0.5, "rule": {"op": "<", "threshold": "max", "min_n": 100,
                                                        "min_effect": 0.1}},
                            "H3": {"count": 3}},
             "gates": {"G1": {"rule": {"op": ">=", "threshold": 5, "min_n": 1, "min_effect": 0.1}}}}
    # 1.96^2 * 0.2 * 0.8 / 0.01 = 61.47 -> 62; 1.96^2 * 0.25 / 0.01 = 96.04 -> 97 <= 100
    assert runner.rule_problems(proto) == [
        "protocol: H1: min_n 30 cannot resolve an effect of 0.1 at threshold 0.2; at least 62 units are needed",
        "protocol: H3: the protocol states no rule for it"]
    # 1.96 * sqrt(0.16 / 30) = 0.1431; 1.96 * sqrt(0.25 / 100) = 0.098
    assert flow.power(proto).splitlines()[:4] == [
        "G1: >= 5, min_n 1, 95% half-width at the threshold not a proportion",
        "H1: >= 0.2, min_n 30, 95% half-width at the threshold 0.1431",
        "H2: < 0.5, min_n 100, 95% half-width at the threshold 0.098",
        "H3: the protocol states no rule for it"]


@pytest.mark.spec("HAR-34")
def test_the_hook_records_the_reviewers_verdict_and_a_confirmatory_run_needs_it(toy, monkeypatch):
    def reviewed(message):
        return hooks.respond({"hook_event_name": "SubagentStop", "agent_type": "design-reviewer",
                              "last_assistant_message": message}, toy)

    record = toy / "design/reviews/toy.md"
    record.unlink()
    assert runner.review_problems(toy, "toy") == [
        "toy: no independent review of its design; start the design-reviewer agent on it"]
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy)})
    with pytest.raises(PermissionError):
        runner.run("toy", toy / "protocol/protocol.json", toy / "results")
    for incomplete in ("Looks fine.", "Experiment: absent\nVerdict: accept", "Experiment: toy\nVerdict: maybe"):
        assert json.loads(reviewed(incomplete))["decision"] == "block" and not record.exists()
    assert reviewed("design/toy.md:4 restates the rule.\n\nExperiment: toy\nVerdict: revise") == ""
    assert record.read_text().splitlines()[:2] == [f"Reviewed: {runner._sha(DESIGN.encode())}", "Verdict: revise"]
    assert runner.review_problems(toy, "toy") == ["toy: the review of its design says revise"]
    assert reviewed("No finding.\n\nExperiment: toy\nVerdict: accept") == ""
    assert runner.review_problems(toy, "toy") == []
    runner.run("toy", toy / "protocol/protocol.json", toy / "results")
    _write(toy, {"design/toy.md": DESIGN.replace("## Design\nH1 text.", "## Design\nAnother design.")})
    assert runner.review_problems(toy, "toy") == ["toy: its design changed after the review; have it reviewed again"]
    edit = hooks.respond({"hook_event_name": "PreToolUse", "tool_name": "Write", "session_id": "s",
                          "tool_input": {"file_path": str(record)}}, toy)
    assert _decision(edit) == "deny"
    agent = (project.TEMPLATES / "dot-claude/agents/design-reviewer.md").read_text()
    assert "name: design-reviewer\n" in agent and "tools: Read, Grep, Glob\n" in agent


@pytest.mark.spec("HAR-35", "HAR-14")
def test_protocol_keys_named_in_the_plan_must_exist(toy):
    project.install(toy)
    _write(toy, {"VISION.md": "# Vision\nH1 holds below `H1.min`; the grid is `toy.step` and `toy.width`.\n"
                              "`faithbench.metrics` and `H9.max` name nothing the protocol scopes.\n",
                 "design/toy.md": DESIGN + "Threshold `hypotheses.H1.max`, seed `seed`, control `controls.z_max`.\n"})
    assert trace.protocol_links(toy, PROTOCOL) == [
        "VISION.md:2: `toy.width` is not in the protocol",
        "design/toy.md:25: `hypotheses.H1.max` is not in the protocol"]
    assert project.check(toy) == trace.protocol_links(toy, PROTOCOL)


@pytest.mark.spec("HAR-36", "HAR-8")
def test_freeze_writes_the_plan_once_and_verify_holds_every_file_to_it(toy, monkeypatch, capsys):
    project.install(toy)
    protocol, results, claims = toy / "protocol/protocol.json", toy / "results", toy / "paper/claims.json"
    monkeypatch.setattr(runner, "registry", lambda: {"toy": _real(toy)})
    record = toy / "design/reviews/toy.md"
    kept = record.read_text()
    record.unlink()
    protocol.write_text(json.dumps({**PROTOCOL, "hypotheses": {"H1": {"min": 0.2}}}))
    assert runner.freeze_problems(toy) == [
        "protocol: H1: the protocol states no rule for it",
        "toy: no independent review of its design; start the design-reviewer agent on it"]
    with pytest.raises(PermissionError):
        runner.freeze(toy)
    protocol.write_text(json.dumps(PROTOCOL))
    _write(toy, {"design/reviews/toy.md": kept})
    assert runner.main(["freeze"]) == 0 and "wrote protocol/FROZEN.sha256" in capsys.readouterr().out
    lines = (toy / "protocol/FROZEN.sha256").read_text().splitlines()
    assert lines == [f"{runner._sha(protocol.read_bytes())}  protocol/protocol.json",
                     f"{runner._sha((toy / 'VISION.md').read_bytes())}  VISION.md",
                     f"{runner._sha(DESIGN.encode())}  design/toy.md"]
    assert runner.frozen_files(toy) == {path: sha for sha, path in (line.split("  ") for line in lines)}
    assert runner.freeze_problems(toy) == ["protocol: already frozen"]
    runner.run("toy", protocol, results)
    assert _failed(runner.verify(protocol, results, claims)) == []
    _write(toy, {"VISION.md": "# Vision, as it turned out\n"})
    assert _failed(runner.verify(protocol, results, claims, rerun=False)) == ["frozen: VISION.md unchanged"]
    assert runner.main(["power"]) == 0
    assert capsys.readouterr().out == flow.power(PROTOCOL)
    monkeypatch.setattr(refs, "online_problems", lambda root: ["paper/refs.bib: x: 10.1/y does not resolve"])
    assert runner.main(["refs"]) == 1 and "does not resolve" in capsys.readouterr().out


REGISTER = """# Findings

## F-1 A guard was missing
Found: 2026-12-22, in session
Cause: the rule was prose
Guard: A-1
Test: test_f
Status: closed

## F-2 A known limit
Found: 2026-12-22, review
Cause: no program can see it
Status: accepted: only code review catches it
"""


@pytest.mark.spec("HAR-37", "HAR-14", "HAR-8")
def test_findings_are_held_to_their_guard_and_test(toy, capsys):
    project.install(toy)
    _write(toy, {"findings.md": REGISTER, "tests/test_a.py": TEST})
    assert [(e["id"], e["Status"]) for e in findings.entries(toy)] == [
        ("F-1", "closed"), ("F-2", "accepted: only code review catches it")]
    assert findings.problems(toy) == []
    assert runner.main(["finding", "The guard misfired on quoted text"]) == 0
    assert "F-3 recorded as open" in capsys.readouterr().out
    assert findings.entries(toy)[2] == {"id": "F-3", "title": "The guard misfired on quoted text",
                                        "Found": runner.date.today().isoformat(), "Status": "open"}
    assert findings.problems(toy) == []
    assert findings.unresolved(toy) == ["findings.md: F-3 is open: The guard misfired on quoted text"]
    still_open = findings.unresolved(toy)[0]
    assert still_open in flow.status(toy) and still_open in runner.freeze_problems(toy)
    assert hooks.handover("done", toy) == findings.unresolved(toy)
    broken = (REGISTER.replace("Test: test_f", "Test: test_gone, harness:test_elsewhere")
              .replace("Status: accepted: only code review catches it", "Status: done")
              + "\n## F-2 Again\nFound: today\nCause: c\nGuard:\nTest:\nStatus: closed\n")
    _write(toy, {"findings.md": broken})
    assert findings.problems(toy) == [
        "findings.md: F-2 appears twice",
        "findings.md: F-1 names the test test_gone, which does not exist",
        "findings.md: F-2: status 'done' is not open, closed or accepted: <reason>",
        "findings.md: F-2 is closed without a Guard", "findings.md: F-2 is closed without a Test"]
    (toy / "findings.md").unlink()
    assert findings.problems(toy) == [] and findings.add(toy, "First", "2026-12-22") == "F-1"


@pytest.mark.spec("HAR-37")
def test_the_register_of_this_repository_is_complete():
    assert findings.problems(ROOT) == [] and findings.unresolved(ROOT) == []
    assert len(findings.entries(ROOT)) >= 21


@pytest.mark.spec("HAR-25", "HAR-37")
def test_the_handover_asks_for_a_finding_when_a_reply_admits_a_fault(toy):
    asked = hooks.handover("The guard misfired on my own command, so I narrowed it.", toy)
    assert asked == ['the message reports a fault ("misfired") and cites no finding; record it with '
                     '`python -m harness finding "<what went wrong>"` and cite its id']
    assert hooks.handover("The guard misfired on my own command; recorded as F-11 and closed.", toy) == []
    assert hooks.handover("Both suites pass.", toy) == []
    assert hooks.route("that should not happen again, improve the harness") == ["improve"]
    assert hooks.governing("findings.md", toy) == ["improve"]


@pytest.mark.spec("HAR-25")
@pytest.mark.parametrize("command, denied", [
    ("pkill -f 'harness run'", True), ("killall python", True), ("kill -9 -1", True),
    ("kill 3265759", False), ("kill -TERM 3265759", False), ("pgrep -af harness", False),
])
def test_the_shell_guard_refuses_a_kill_by_name(toy, command, denied):
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}}
    assert (_decision(hooks.respond(event, toy)) == "deny") is denied


@pytest.mark.spec("HAR-25")
def test_the_commit_gate_judges_commits_in_this_project_only(toy, tmp_path_factory):
    elsewhere = tmp_path_factory.mktemp("other-repository")

    def bash(command):
        return _decision(hooks.respond({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                        "tool_input": {"command": command}}, toy))

    assert project.check(toy) != []
    assert bash("git commit -m x") == "deny" and bash(f"cd {toy} && git commit -m x") == "deny"
    assert bash(f"cd {toy}/experiments && git add -A && git commit -m x") == "deny"
    assert bash(f"cd {elsewhere} && git add -A && git commit -m x") is None


@pytest.mark.spec("HAR-38", "HAR-13")
def test_antigravity_managed_files_and_hooks(toy):
    written = project.install(toy)
    assert {"AGENTS.md", ".agents/hooks.json", ".agents/skills/design/SKILL.md"} <= set(written)
    assert (toy / "AGENTS.md").read_text() == (toy / "CLAUDE.md").read_text()
    assert (toy / ".agents/skills/write-code/SKILL.md").read_text() == (
        toy / ".claude/skills/write-code/SKILL.md").read_text()
    cfg = json.loads((toy / ".agents/hooks.json").read_text())
    assert "research-harness" in cfg and {"SessionStart", "PreInvocation", "PreToolUse", "PostToolUse", "Stop"} <= set(
        cfg["research-harness"])
    sid = uuid.uuid4().hex
    start = json.loads(hooks.respond({"hookEventName": "SessionStart", "conversationId": sid}, toy))
    assert "Research flow" in start["injectSteps"][0]["systemMessage"]["systemMessage"]
    routed = json.loads(hooks.respond({"hookEventName": "PreInvocation", "conversationId": sid, "invocationNum": 0,
                                       "lastUserInput": "fix a bug in metric"}, toy))
    assert "`write-code`" in routed["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert json.loads(hooks.respond({"hookEventName": "PreInvocation", "conversationId": sid, "invocationNum": 1,
                                     "lastUserInput": "fix a bug in metric"}, toy)) == {}
    guarded = json.loads(hooks.respond({"hookEventName": "PreToolUse", "conversationId": sid,
                                        "toolCall": {"name": "write_file",
                                                     "args": {"Path": str(toy / "results/a.json")}}}, toy))
    assert guarded["decision"] == "deny"
    asked = json.loads(hooks.respond({"hookEventName": "PreToolUse", "conversationId": sid,
                                      "toolCall": {"name": "edit_file",
                                                   "args": {"Path": str(toy / "VISION.md")}}}, toy))
    assert asked["decision"] == "ask"
    locked = json.loads(hooks.respond({"hookEventName": "PreToolUse", "conversationId": sid,
                                       "toolCall": {"name": "edit_file", "args": {"Path": str(toy / "design/toy.md")}}},
                                      toy))
    assert locked["decision"] == "deny"
    assert json.loads(hooks.respond({"hookEventName": "PostToolUse", "conversationId": sid,
                                     "toolCall": {"name": "read_file",
                                                  "args": {"Path": str(toy / ".agents/skills/design/SKILL.md")}}},
                                    toy)) == {}
    unlocked = json.loads(hooks.respond({"hookEventName": "PreToolUse", "conversationId": sid,
                                         "toolCall": {"name": "edit_file",
                                                      "args": {"Path": str(toy / "design/toy.md")}}}, toy))
    assert unlocked["decision"] == "allow"
    shell_deny = json.loads(hooks.respond({"hookEventName": "PreToolUse", "conversationId": sid,
                                           "toolCall": {"name": "run_command",
                                                        "args": {"CommandLine": "rm results/toy.json"}}}, toy))
    assert shell_deny["decision"] == "deny"
    _write(toy, {"findings.md": "# Findings\n\n## F-1 Open\nFound: 2026-12-23\nStatus: open\n"})
    stopped = json.loads(hooks.respond({"hookEventName": "Stop", "conversationId": sid,
                                        "terminationReason": "NO_TOOL_CALL", "continuationActive": False}, toy))
    assert stopped["decision"] == "continue" and "F-1" in stopped["reason"]
    assert json.loads(hooks.respond({"hookEventName": "Stop", "conversationId": sid,
                                     "terminationReason": "NO_TOOL_CALL", "continuationActive": True}, toy)) == {}


@pytest.mark.spec("HAR-39", "HAR-37", "HAR-13")
def test_escape_auditor_records_audit_and_opens_findings_on_escape(toy):
    written = project.install(toy)
    assert ".claude/agents/escape-auditor.md" in written
    denied = _decision(hooks.respond({"hook_event_name": "PreToolUse", "tool_name": "Write",
                                      "tool_input": {"file_path": str(toy / "design/audits/toy.md")}}, toy))
    assert denied == "deny"
    bad = json.loads(hooks.respond({"hook_event_name": "SubagentStop", "agent_type": "escape-auditor",
                                    "last_assistant_message": "Scope: toy\nVerdict: escape_detected\n"}, toy))
    assert bad["decision"] == "block"
    clean = hooks.respond({"hook_event_name": "SubagentStop", "agent_type": "escape-auditor",
                           "last_assistant_message": "No escapes found.\nScope: toy\nVerdict: clean\n"}, toy)
    assert clean == "" and "Verdict: clean" in (toy / "design/audits/toy.md").read_text()
    assert findings.unresolved(toy) == []
    report = ("Escape: experiments/toy.py:5 hardcodes placebo control\n"
              "Escape: tests/test_a.py:4 has vacuous pass body\n"
              "Scope: toy\nVerdict: escape_detected\n")
    assert hooks.respond({"hook_event_name": "SubagentStop", "agent_type": "escape-auditor",
                          "last_assistant_message": report}, toy) == ""
    assert len(findings.unresolved(toy)) == 2
    assert "Findings: F-1, F-2" in (toy / "design/audits/toy.md").read_text()
    assert hooks.record_audit(report, toy) == ""
    assert len(findings.unresolved(toy)) == 2
    assert all(u in flow.status(toy) and u in runner.freeze_problems(toy) for u in findings.unresolved(toy))


@pytest.mark.spec("HAR-40", "HAR-4", "HAR-18")
def test_upper_bound_control_enforces_clopper_pearson_and_satisfies_mlsec_placebo():
    import math
    limits = {"z_max": 4, "oracle_min": 1.0}
    assert math.isclose(runner.clopper_pearson_upper(0, 1), 0.95, rel_tol=1e-9)
    assert math.isclose(runner.clopper_pearson_upper(0, 59), 1.0 - 0.05 ** (1 / 59), rel_tol=1e-9)
    assert runner.clopper_pearson_upper(0, 59) < 0.05
    assert runner.clopper_pearson_upper(1, 59) > 0.05
    assert runner.clopper_pearson_upper(5, 5) == 1.0
    assert not runner._control_ok({"kind": "upper_bound", "hits": 0, "n": 1, "max_upper": 0.05}, limits)
    assert not runner._control_ok({"kind": "upper_bound", "hits": 0, "n": 58, "max_upper": 0.05}, limits)
    assert runner._control_ok({"kind": "upper_bound", "hits": 0, "n": 59, "max_upper": 0.05}, limits)
    assert not runner._control_ok({"kind": "upper_bound", "hits": 1, "n": 59, "max_upper": 0.05}, limits)
    assert runner._control_ok({"kind": "upper_bound", "hits": 1, "n": 100, "max_upper": 0.05}, limits)
    manifest = {"data_kind": "real", "run_kind": "confirmatory", "splits_sha256": "abc"}
    payload = {"calibration_split": "val", "dataset_sources": ["src"], "exclusions": {"total": 10, "excluded": 0},
               "controls": [{"kind": "min", "value": 1.0},
                            {"kind": "upper_bound", "hits": 0, "n": 60, "max_upper": 0.05}],
               "simple_baseline": "boxplot", "base_rate": {"n_units": 60, "false_alarm_rate": 0.01},
               "pr_auc": 0.9, "validity": {"passed": True}, "threat_model": "spoofing"}
    assert mlsec.result_problems(manifest, payload) == []


@pytest.mark.spec("HAR-41", "HAR-17")
def test_pilot_guard_blocks_subprocess_access_to_test_split(tmp_path):
    test_file = tmp_path / "data/test_capture.pcap"
    test_file.parent.mkdir(parents=True)
    test_file.write_bytes(b"secret")
    with mlsec.pilot_guard(tmp_path, {"data/test_capture.pcap"}):
        with pytest.raises(PermissionError):
            subprocess.run(["cat", str(test_file)], check=False)
        with pytest.raises(PermissionError):
            subprocess.run(["cat", "data/test_capture.pcap"], cwd=tmp_path, check=False)
        with pytest.raises(PermissionError):
            os.system(f"cat {test_file}")


@pytest.mark.spec("HAR-42", "HAR-34")
def test_record_review_cli_validates_and_writes_review(toy, monkeypatch, capsys):
    import io
    monkeypatch.setattr(sys, "stdin", io.StringIO("Bad output\n"))
    assert runner.main(["record-review"], root=toy) == 1
    assert "Experiment:" in capsys.readouterr().out
    review = "All checks passed.\n\nExperiment: toy\nVerdict: accept\n"
    monkeypatch.setattr(sys, "stdin", io.StringIO(review))
    assert runner.main(["record-review"], root=toy) == 0
    written = (toy / "design/reviews/toy.md").read_text()
    assert f"Reviewed: {runner._design_sha(toy, 'toy')}" in written and "Verdict: accept" in written
    assert runner.review_problems(toy, "toy") == []

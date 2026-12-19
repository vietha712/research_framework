---
name: verify-results
description: Check stored results and report them without overstating. Use before stating any number, verdict or finding from this repo in a reply, a commit message, the paper or `paper/claims.json`; after any change to code or the protocol; when asked whether a result is real, current or reproducible; and before a gate decision.
---

# Verify and report results

## Check

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m harness check
.venv/bin/python -m harness verify
```

`verify` fails when a result file was edited, was produced by other code or another
protocol than the current ones, does not reproduce on a rerun, breaks a control, is not
written by an experiment, reports a verdict the protocol does not name, when a claim marked
`in_paper` is not backed, or when `paper/generated/numbers.tex` is out of date.

If a check fails, the fix is to rerun the experiment or report the failure. It is never
to edit the result, loosen a tolerance or remove the check. A control that fails means
the metric or the data path is wrong; find that before reading any other number.

## Report

Read numbers from the result file, not from memory or an earlier message. Use this shape:

```
Experiment: <id>, data: <synthetic|real>, verify: <pass|fail: which checks>
Verdicts: <hypothesis>: <supported|refuted|not_tested> (<the number and its threshold>)
Controls: <each control and its value>
Not shown by this run: <what the data kind or design cannot support>
```

* Lead with refuted and not-tested verdicts; they are the ones a summary tends to lose.
* Synthetic runs show that the machinery works. Say that, and nothing about the
  real system.
* Give chance levels with rates and the number of units behind each figure.

## After a pass on real data

A real, confirmatory result that passes `verify` is a trigger for the vision: propose the
status and evidence cells of the research questions it speaks to, with the change-log
line (`research-vision`). A pilot or synthetic result changes no status. If a check fails,
report it to the author; do not retry with changes until it passes.

## Claims in the paper

See the `write-paper` skill.

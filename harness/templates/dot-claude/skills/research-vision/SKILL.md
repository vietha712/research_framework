---
name: research-vision
description: Keep work on this paper inside the fixed research direction. Use at the start of any research task in this repo (new experiment, new metric, new detector or explainer, literature note, paper section), whenever a task might widen or shift the research questions, and whenever someone proposes changing a hypothesis, threshold, grid, gate or deadline, even if they do not mention the vision.
---

# Research vision

`VISION.md` is the single statement of direction: the problem, the research questions,
where each question stands and how the statement changed. It is where an agent or a
person goes when lost. Its job is to stop a long project from drifting one
reasonable-looking step at a time, so treat it as a contract, not as notes. It is kept
current by small, recorded updates, never by rewriting.

## Before starting work

1. Read `VISION.md`.
2. Name the RQ, hypothesis and experiment ID the task serves. If none fits, the task is
   out of scope: say so and ask before doing it. Do not stretch an RQ to cover it.
3. Check the gate table against today's date. If a gate date has passed without a
   recorded outcome, raise that first; later work depends on it.

## When the vision is updated

The vision changes only on one of these events. Each update adds one line to the change
log with its class, its timing relative to the results it affects, and the note or result
file that triggered it.

| Trigger | Change allowed | Class | Who |
|---|---|---|---|
| A `/survey` note ends with a gap record | add or re-date the link in Limit of current practice | `status` | agent proposes, author accepts |
| The note shows closer prior work that touches a question | narrow or drop the question, before its results exist | `amendment` | author |
| `harness verify` passes on a real, confirmatory result | the status and evidence cells of the rows it speaks to; wording stays | `status` | agent drafts, author approves the edit |
| A gate date is reached | execute the gate's pre-written "otherwise" branch | `status` | author |
| A result prompts a new or reworded question | a new row; the original row keeps its wording and status | `exploratory` | author only |
| The plan in force was not followed, or must change after its results exist | record what was planned, what was done and why | `deviation` | author |
| Any of the above with nothing to change | the `Reviewed against:` line only | none | agent proposes |

Ask three questions at each trigger: is the question still relevant, is there anything
new, would incorporating it change a status or a wording. If something new is seen but not
yet incorporated, name it on the `Pending:` line.

## When a change of direction comes up

A change is anything that alters a research question, a hypothesis, a threshold, the
grid, a metric definition, a gate or the scope list.

* Write the proposal in the reply: what changes, why, which stored results it
  invalidates, and whether any result it affects has been seen. Then wait for the
  author's decision.
* Before the affected results exist the change is an `amendment`: edit `VISION.md` and
  `protocol/protocol.json` together, raise the version, add the change-log line, and rerun
  every affected experiment.
* After they exist it is a `deviation` or an `exploratory` question, never an amendment.
  The original wording stays readable, the planned analysis is reported beside the
  changed one, and the paper says so.
* Rows are never deleted and ids never reused; a replaced question is `superseded by <id>`,
  an abandoned one is `dropped`.
* The reason for a larger change goes in the change-log line and in the design record of
  the experiment it affects, not in a new document.

## Keeping the repository small

Direction lives in `VISION.md`, numbers in `results/`, claims in `paper/claims.json`,
background in `docs/`. Do not create status, plan or summary files; they go stale and
the next reader cannot tell which one is current. Superseded material moves to `archive/`.

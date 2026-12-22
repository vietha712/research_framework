---
name: research-vision
description: Keep work on this paper inside the fixed research direction. Use at the start of any research task in this repo (new experiment, new metric, new detector or explainer, literature note, paper section), whenever a task might widen or shift the research questions, and whenever someone proposes changing a hypothesis, threshold, grid, gate or deadline, even if they do not mention the vision.
---

# Research vision

`VISION.md` is the contract on direction. It changes by small recorded updates, never by
rewriting, and only the author decides.

**Before work:** read it; name the question, hypothesis and experiment the task serves
(none fits: out of scope, ask first); `python -m harness status` lists gates whose date
has passed, which come first.

**It is updated only when**

| Trigger | Change | Class |
|---|---|---|
| a `/survey` note ends with a gap record | the link in Limit of current practice | `status` |
| closer prior work touches a question, before its results | narrow or drop it | `amendment` |
| `verify` passes on a real, confirmatory result | status and evidence cells | `status` |
| a gate date is reached | its pre-written "otherwise" branch | `status` |
| a result prompts a new question | a new row; the old row stays | `exploratory` |
| the plan was not followed, or must change after results | planned, done, why | `deviation` |

Each update is one change-log line with class, timing and trigger.

**A change of direction** (question, hypothesis, threshold, grid, metric, gate, scope):
propose it in the reply with what changes, why, which results it invalidates and whether
any was seen, then wait. Before the affected results exist it is an amendment to
`VISION.md` and the protocol together, followed by reruns. After, a deviation or an
exploratory question: the original stays readable and is reported beside the change.

Rows are never deleted, ids never reused. No status, plan or summary files.

`python -m harness freeze` fixes the protocol, this file, the splits and every design
record by hash once every hypothesis has a rule and every confirmatory design an accepted
review. After that, `verify` fails on any change to them.

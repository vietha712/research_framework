---
name: improve
description: Turn anything that went wrong into a guard that stops it from happening again. Use whenever a check misfired or was bypassed, a result or a claim was wrong, a rule or a skill was skipped, a tool failed in a way that cost work, a reviewer or the user corrected the work, or the same problem appears a second time; and whenever the user asks to improve the harness, the skills or the workflow.
---

# Improve

A fault that is only fixed returns. A fault is closed when a program refuses it.

1. **Record.** `python -m harness finding "<what went wrong, in one line>"` adds an open
   entry to `findings.md`. Do this before the fix, so the fault is on record even if the
   fix fails.
2. **Cause.** Fill `Cause:` with the mechanism, not the symptom: which rule was prose,
   which check read the wrong thing, which input was trusted.
3. **Guard.** Choose the strongest place that can refuse the fault, in this order: a
   harness check or a hook; a spec item with a test; a line in a skill. A check or a hook
   is a change to the framework repository (spec item, test, code, `harness init`). A
   skill line is the last resort: prose is what failed.
4. **Test.** Write the test that reproduces the fault and fails without the guard. Name
   it in `Test:` (a framework test as `harness:<test name>`), and the spec item in `Guard:`.
5. **Close.** Set `Status: closed`. An open entry is listed by `status` and at the end of
   every turn, and stops `freeze`; `check` fails a closed entry whose test no longer exists.

* A fault that cannot be guarded is `Status: accepted: <reason>`, a known limit that is
  stated to the author, never silently dropped.
* If the fix needs a new skill, a new command or a new stage, propose it with the finding
  that shows the need; a tool without a finding behind it is not added.
* Report the finding by its id in the reply. The hand-over hook asks for it when a reply
  admits a fault.

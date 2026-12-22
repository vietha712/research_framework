---
name: write-code
description: Write or change library and harness code in this repo so that it stays anchored to `spec/`. Use whenever adding, changing, renaming or deleting a function or class in a spec'd package, adding a metric, method, fit or control, fixing a bug in them, or when the trace test or ruff fails, even for a one-line change.
---

# Write spec-anchored code

1. **Spec.** Add or edit the item in `spec/<area>.md`:

   ```
   ## MET-7 Short title
   What the code must do, exactly enough that a test can be computed by hand.

   Source: the paper, clause or plan section
   Code: `package.module.symbol`
   ```
2. **Test** from the spec text, expected values from arithmetic shown in the test, marked
   `@pytest.mark.spec("MET-7")`. It fails before step 3.
3. **Code**: the least that satisfies the item.
4. `ruff check . && python -m pytest -q && python -m harness check`. Stored results are
   now stale: rerun before reporting a number.

* If code and spec disagree, find out which is wrong; never bend a test expectation to the output.
* The code is the document. The only comments are pins (`# [MET-7]`, a clause id) and tool
  directives; docstrings are one line. A reason goes in the name, the spec item or the
  design record, where something checks it. `harness check` lists each offender by line.
* No dead code, no option without a caller.
* A helper outside the contract starts with `_`. Ids are never reused.
* The trace proves a link, not an adequate test: test more than one operating point.
* The harness is changed in the framework repository, not here.

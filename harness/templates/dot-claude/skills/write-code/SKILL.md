---
name: write-code
description: Write or change library and harness code in this repo so that it stays anchored to `spec/`. Use whenever adding, changing, renaming or deleting a function or class in a spec'd package, adding a metric, method, fit or control, fixing a bug in them, or when the trace test or ruff fails, even for a one-line change.
---

# Write spec-anchored code

Every public function and class in a package listed under `[tool.harness] spec` in
`pyproject.toml` is named by an item in `spec/`, and every item is checked by at least one test. The spec is the lasting
statement of what the code must do; the code carries no prose that repeats it.
`python -m harness check` enforces the links. The harness itself is not project code: it
is changed in the framework repository.

## Order of work

1. **Spec.** Add or edit the item in `spec/<area>.md`:

   ```
   ## MET-7 Short title
   What the code must do, exactly enough that a test can be computed by hand from it.

   Source: the paper, standard clause or plan section this comes from
   Code: `package.module.symbol`, `package.module.other`
   ```

   Ids are a prefix and a number and are never reused. A value that also lives in
   `protocol/protocol.json` is named in the spec, not repeated.
2. **Test.** Write the test from the spec text, with expected values from arithmetic shown
   in the test, and mark it `@pytest.mark.spec("MET-7")`. It should fail before step 3.
3. **Code.** Write the least code that satisfies the item.
4. **Check.** `.venv/bin/ruff check . && .venv/bin/python -m pytest -q &&
   .venv/bin/python -m harness check`. Code changes make
   stored results stale: rerun them (`run-experiment`) before reporting any number.

A behaviour change starts at step 1, not step 3. If the code and the spec disagree, find
out which is wrong before editing either; do not bend the spec to the code or a test
expectation to the output.

## Style

* Names carry the meaning. A module, class or function has at most a one-line docstring.
* Comment only what neither the code nor the spec can say: a non-obvious reason, or a
  clause id next to the line it pins (`# [clause 5.3.2]`). Layouts, formulas and
  rationale go in the spec item.
* No dead code, no commented-out code, no parameter or branch without a caller.
* A helper that is not part of the contract starts with `_` and needs no spec item.

## What the tracer does not check

It proves a link exists, not that the test is adequate. A marked test that asserts
nothing about the item is worse than a missing one, because it hides the gap. Test more
than one operating point, and the error cases the item lists.

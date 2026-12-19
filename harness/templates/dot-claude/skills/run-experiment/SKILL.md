---
name: run-experiment
description: Add, change or run an experiment in this repo so that its output can be checked by someone who does not trust the author. Use whenever the task is to implement or run an experiment, add a method, metric or control, produce a table or figure number, or "try something" on the data, even for a quick pilot.
---

# Run an experiment

Results here are only useful if a sceptical reader can confirm them without reading the
code that produced them. Every rule below exists to keep that true.

## Steps

1. Use `research-vision` to tie the work to an RQ, a hypothesis and an experiment ID.
   `design/<experiment>.md` must be complete first (`/design`); `harness check` fails without it.
2. Put every tunable value (grid, seeds, thresholds, tolerances) in
   `protocol/protocol.json` before the first run. The experiment reads them; it defines none.
3. Write the experiment as `experiments/<id>_<name>.py` with:
   * `DATA_KIND = "synthetic"` or `"real"`, stating honestly what the data is;
   * `RUN_KIND = "pilot"` or `"confirmatory"`: a pilot may shape a hypothesis and backs no
     claim; a confirmatory run is the one planned in the design record;
   * `INPUTS`, the data files it reads, relative to the project root, so that their
     hashes are in the manifest;
   * `run(proto) -> dict`, deterministic given the protocol seed;
   * a `verdicts` entry per hypothesis, computed from protocol thresholds, with the values
     `supported`, `refuted`, `not_tested`;
   * a `controls` list: at least one control at chance, one oracle and one placebo, each
     with a value known in advance, in the forms `harness verify` checks (`binomial`,
     `min`, `zero_mean`).
   Every module in `experiments/` is an experiment; there is nothing to register. The keys of
   `verdicts` must be hypotheses or gates named in the protocol. An existing module in
   `experiments/` is the model.
4. New library code (metric, fit, method, control) follows the `write-code` skill: spec item
   first, then a hand-computed test marked with its id.
5. Run `.venv/bin/python -m harness run <name>`, then `verify`, then `check` and the tests.
6. Report with the `verify-results` skill.

## What not to do, and why

* Do not edit a file in `results/` or copy numbers into prose by hand. The manifest hash
  and the rerun check exist to catch that, and a caught edit discredits everything else.
* Do not change a threshold, the grid, a seed or a tolerance after seeing a result. If
  the design looks wrong, propose the change through `research-vision`.
* Do not drop a failing arm, cell or family from the output. Report it.
* Do not relabel a pilot as confirmatory after seeing its result, and do not rerun a
  confirmatory experiment with other inputs to get a better one.
* Do not report a rate without its chance level.
* If a planned input is missing, stop and say which one; a synthetic stand-in must be
  labelled synthetic.

## Code style

See the `write-code` skill.

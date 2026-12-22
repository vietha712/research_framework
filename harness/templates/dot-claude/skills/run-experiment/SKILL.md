---
name: run-experiment
description: Add, change or run an experiment in this repo so that its output can be checked by someone who does not trust the author. Use whenever the task is to implement or run an experiment, add a method, metric or control, produce a table or figure number, or "try something" on the data, even for a quick pilot.
---

# Run an experiment

1. `python -m harness status` names the stage. The design record comes first (`/design`).
2. Every tunable value is in `protocol/protocol.json` before the first run.
3. `experiments/<id>_<name>.py` holds `DATA_KIND` (`synthetic` or `real`), `RUN_KIND`
   (`pilot` or `confirmatory`), `INPUTS` (every file it reads) and `run(proto) -> dict`,
   deterministic, returning:
   * `verdicts`: per protocol hypothesis, `supported`, `refuted` or `not_tested`;
   * `evidence`: per verdict `{"value", "op", "threshold": [protocol path], "n"}`; the
     harness derives the verdict from it, and a claim needs it;
   * `controls`: one `binomial` (chance), one `min` (oracle), one `zero_mean` (placebo).
4. `python -m harness run <name>`, then `verify`. Report with `/verify-results`.

The run refuses a file read that is not in `INPUTS`, a write inside the project, real
data whose inputs were never opened, and any access to `results/`. Every run is a line in
`results/ledger.jsonl`. So:

* A refused or failing run is fixed in the module or reported, never worked around.
* No threshold, grid, seed or tolerance changes after a result is seen (`research-vision`).
* No arm, cell or family is dropped from the output.
* A missing planned input is named; a stand-in is labelled synthetic.

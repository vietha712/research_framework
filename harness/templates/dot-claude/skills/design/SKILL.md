---
name: design
description: Stage 3 of the research flow and the gate before any code. Define a paper or an experiment completely enough that the result cannot be reinterpreted afterwards. Use when starting a new paper or experiment, when the user asks what must be defined, to plan or design a study, to write hypotheses, a threat model or an analysis plan, to audit whether the current design is complete, and before `/write-code` or `/run-experiment` whenever `design/<experiment>.md` does not exist.
---

# Design

`design/<experiment>.md` must be complete before the module exists: the edit hook refuses
the module otherwise, and the record's hash is stored with every result, so a record
changed after its run fails `verify`.

| Section | Content |
|---|---|
| Question | the research question and the protocol hypothesis or gate ids it tests |
| Prediction | what is expected, why, and the observation that would refute it |
| Design | variables and levels, measures, what is held fixed |
| Data | source, synthetic or real, pilot or confirmatory, unit, splits, exclusions; for a confirmatory run the input files and who has read them before |
| Controls | chance, oracle and placebo, each with the value it must produce |
| Analysis | per hypothesis: the statistic, the comparison and the protocol key of its threshold, the unit count `n`, the seeds |
| Threats | what could mislead, the mitigation, the residual risk |
| Outcomes | what supported, refuted and not tested each change in the paper |

With `mlsec`, also `## Pitfalls` with P1 to P10 (Arp et al.).

1. `research-vision`: the experiment serves an existing question, or it is a change of
   direction for the author.
2. A `/survey` note covers the baselines, metrics and pitfalls.
3. Write the record. New thresholds, grids and seeds are proposed for the protocol; the
   author owns `VISION.md` and the protocol.
4. Could a refuted result be explained away afterwards? Then tighten Prediction or Outcomes.
5. `python -m harness check` and `python -m harness power`: the protocol rule of each
   hypothesis (`op`, `threshold`, `min_n`, `min_effect`) must be able to resolve its effect.
6. Start the `design-reviewer` agent with the experiment name. It has no part in the
   writing; a hook records its verdict. A confirmatory run needs `accept` for the plan
   as it stands.
7. Then `/write-code`. Before the first confirmatory run, the author runs
   `python -m harness freeze`.

* The same data cannot form a hypothesis and test it: pilots never read confirmatory inputs.
* A record changed after its experiment ran needs, under `## Changes`, the line the next
  run asks for: date, `amendment` (before the affected results were seen) or `deviation`
  (after), the hash of the earlier record, and the rationale. A deviation is also logged
  in `VISION.md`. The run is refused without it.
* A missing planned input is written as planned versus current.

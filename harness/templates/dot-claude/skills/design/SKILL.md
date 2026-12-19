---
name: design
description: Stage 3 of the research flow and the gate before any code. Define a paper or an experiment completely enough that the result cannot be reinterpreted afterwards. Use when starting a new paper or experiment, when the user asks what must be defined, to plan or design a study, to write hypotheses, a threat model or an analysis plan, to audit whether the current design is complete, and before `/write-code` or `/run-experiment` whenever `design/<experiment>.md` does not exist.
---

# Design

Two records. The paper design is `VISION.md` with `protocol/protocol.json`; the author
owns both, so this skill proposes text and waits. The experiment design is
`design/<experiment>.md`, which must exist and be complete before the experiment module
is written; `harness check` fails otherwise.

## Paper design: what must be defined

Audit the paper against this list and report each item as defined (where), partial, or
missing. Draft the missing ones as a proposal.

| # | Item | Defined when |
|---|---|---|
| 1 | Problem and stakes | one paragraph a non-specialist reviewer accepts: who has the problem and what it costs |
| 2 | Gap | the three to five closest works and the exact thing none of them does, from a `/survey` note |
| 3 | Thesis | two or three sentences that could turn out false |
| 4 | Paper type | measurement, method, system, attack, SoK or replication; it fixes what counts as evidence |
| 5 | Contributions | three or four, each one checkable against a table, figure or artifact |
| 6 | Research questions | each answerable by data, each mapped to hypotheses and experiments |
| 7 | Hypotheses | each with a prediction, a success criterion and a kill criterion that reframes the paper |
| 8 | Threat model and assumptions | attacker and defender capabilities, what is trusted, deployment setting |
| 9 | Data and ground truth | sources, how labels arise and are validated, splits, leakage, licence, what can be released |
| 10 | Measures | primary metric per question, its chance level, why it matches the use case |
| 11 | Baselines and controls | strongest simple baseline, prior state of the art, random, oracle, placebo |
| 12 | Analysis plan | unit of analysis, primary contrasts, tests, effect sizes, the family of hypotheses corrected together, and the replicate plan: the list of seeds, which factors each replicate varies (data split as well as model seed), the smallest effect of interest, and the rule that an under-powered null is `not_tested` |
| 13 | Threats to validity | each with a mitigation and the residual risk that will be disclosed |
| 14 | Scope | what the paper will not claim or do |
| 15 | Ethics and artifact | disclosure, data handling, what is released and which badges are targeted |
| 16 | Venue and gates | venue, page limit, dates, a pass condition and a fallback per gate |
| 17 | Reviewer pre-mortem | the five strongest objections and what in the design answers each |

Items 6, 7, 14 and 16 live in `VISION.md`; every number in 7 and 12 lives in the protocol.

## Experiment design: `design/<experiment>.md`

Eight sections, all required, written before the module exists:

| Section | Content |
|---|---|
| Question | the research question and the protocol hypothesis or gate ids it tests |
| Prediction | what is expected and why, and the observation that would refute it |
| Design | independent variables and levels, dependent measures, what is held fixed |
| Data | source, synthetic or real, pilot or confirmatory, unit of analysis, splits, exclusion rules; for a confirmatory run, the input files and a statement of whether any of them has been read before, by whom and for what |
| Controls | each control and the value it must produce |
| Analysis | the statistic or model per hypothesis; thresholds named from the protocol, not repeated |
| Threats | what could make the result misleading, and the mitigation |
| Outcomes | what each verdict (supported, refuted, not tested) changes in the paper |

An existing record in `design/` is the model.

## Steps

1. Run `research-vision`: the experiment must serve an existing research question. If it
   does not, that is a change of direction for the author.
2. Check that a `/survey` note covers the baselines, metrics and pitfalls. If not, do that
   first.
3. Write the record. Put every new threshold, grid and seed in the protocol as a proposal
   to the author; the record names them.
4. Ask of the record: could a refuted result be explained away afterwards? If yes, the
   Prediction or Outcomes section is too loose.
5. Run `.venv/bin/python -m harness check`. Then, and only then, `/write-code` and
   `/run-experiment`.

## Rules

* A design changed before its results exist is an amendment, recorded with the reason.
  After they exist the plan stays as written and the change is a deviation: record it in
  the change log of `VISION.md` with its timing, report the planned analysis beside the
  changed one, and say so in the paper.
* The same data cannot form a hypothesis and test it. Pilots run on data the confirmatory
  run will not read; the confirmatory inputs are fixed, and listed in `INPUTS`, before the
  first pilot.
* A planned input that is missing is written in Data as
  planned versus current, never hidden.
* Analyses that are not in the record are exploratory and are labelled so wherever they
  are reported.

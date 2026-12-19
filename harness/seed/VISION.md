# Vision   v0.1 · YYYY-MM-DD

Reviewed against: results as of YYYY-MM-DD, survey notes as of YYYY-MM-DD
Pending: none
Next gate: G1, YYYY-MM-DD

## If you are lost

What we are trying to find out, in one sentence. Where the project stands, in one
sentence. Thresholds are in `protocol/protocol.json`, experiment designs in `design/`,
numbers in `results/`, literature in `research_notes/`, paper claims in `paper/claims.json`.

## 1. Objective

Two sentences, no jargon: what will be known or possible at the end that is not now.

## 2. Problem and who cares

Who has the problem, what it costs them, and what they would do differently with the answer.

## 3. Limit of current practice

Three to five lines. Each gap links to the dated survey note that confirms it:
[gap, confirmed YYYY-MM-DD](research_notes/topic.md).

## 4. Core commitments

Fixed. Changing one starts a new major version: paper type, thesis, what counts as evidence.

## 5. Research questions

| id | question | hypothesis | refuting result | threshold (protocol key) | experiments | status | evidence |
|---|---|---|---|---|---|---|---|
| RQ1 | | | | | | open | |

Status is `open`, `supported`, `refuted`, `not tested`, `dropped` or `superseded by <id>`.
Evidence is the path of a result file, never a number. Ids are never reused and rows are
never deleted. A synthetic or pilot run leaves the status `open`.

## 6. Working assumptions

Revisable. Each with the observation that would retire it.

## 7. Out of scope

What this work will not claim or do.

## 8. Gates and kill criteria

| gate | date | pass condition | otherwise |
|---|---|---|---|

## 9. Change log

Newest first, one line per change.

| date | version | class | what changed | timing | trigger | approved by |
|---|---|---|---|---|---|---|
| YYYY-MM-DD | 0.1 | amendment | first version | before results | project start | author |

Class is `status` (a result or a pre-written branch sets a status), `amendment` (the plan
changes before the results it affects exist), `deviation` (the plan in force was not
followed, or changes after those results exist) or `exploratory` (a question prompted by a
result; the original row stays). Timing is `before results` or `after results`, relative
to the results the change affects. Trigger is the survey note or result file behind the change.

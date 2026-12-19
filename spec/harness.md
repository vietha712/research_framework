# Spec: harness

What the runner, the verifier and the tracer guarantee. An item is `## ID title`, a
statement, a `Source:` line and a `Code:` line naming the public symbols it governs.
`tests/` marks each test with the items it checks; `harness.trace.problems` fails on any
broken link.

## HAR-1 Result files
A result file is written only by `run`. It holds the experiment's payload, with floats
rounded to six decimals, and a manifest: experiment name, data kind, run kind and input
hashes (HAR-15), the SHA-256 of the
payload, of the protocol file, of the project's code directories (`code` in HAR-12) and of
the environment (Python minor version, the installed version of each requirement pinned
with `==` in the project's `requirements.txt`, and the source of the harness itself), the
git commit and whether the tree was dirty. Experiments are the modules of the project's
`experiments` package; there is no separate registration.

Source: VISION.md, "What counts as evidence" 1; Sacred's run record (source hashes, commit, dirty flag, package versions)
Code: `harness.runner.run`, `harness.runner.registry`, `harness.runner.code_sha`, `harness.runner.environment_sha`

## HAR-2 Tampering
`assess` fails a result whose payload does not match its manifest hash, whose payload a
rerun does not reproduce exactly, or whose file name is not an experiment. The rerun is
what catches an edit made together with a forged hash.

Source: VISION.md, "What counts as evidence" 1; DataLad `rerun` compares only the exit code, which is too weak
Code: `harness.runner.assess`

## HAR-3 Staleness
`assess` fails a result when the protocol, the code or the environment differs from the
one recorded in its manifest, and fails every result when `protocol/FROZEN.sha256` exists
and does not match the protocol.

Source: VISION.md, "Changing this file or the protocol"; DVC `dvc.lock` and Snakemake rerun triggers (code, params, input, software-env)
Code: `harness.runner.assess`

## HAR-4 Controls
Each control in a payload is checked against the protocol tolerances: `binomial` within
`z_max` standard deviations of `n * expected`, `min` at least `oracle_min`, `zero_mean`
within `z_max` standard errors of zero. An unknown kind fails.

Source: VISION.md, "What counts as evidence" 4
Code: `harness.runner.assess`

## HAR-5 Verdicts come from the protocol
Every key of a payload's `verdicts` is a hypothesis or a gate of the protocol, so an
experiment cannot report on a hypothesis that was not specified in advance.

Source: VISION.md, "What counts as evidence" 2; OSF registration (analysis fixed before the data)
Code: `harness.runner.assess`

## HAR-6 Claims
A claim is backed when its result passes every check above, its verdict is `supported`,
the result's data kind is the one the claim needs and its run kind is `confirmatory`. `verify` fails when a claim marked
`in_paper` is not backed.

Source: VISION.md, "What counts as evidence" 3 and 5; ACSAC artifact guide (list of key claims and where each is reproduced)
Code: `harness.runner.verify`

## HAR-7 Paper numbers
A claim may name numbers as `macro: path into the payload`. `export` writes one
`\newcommand` per number of a backed claim to `paper/generated/numbers.tex`. A number of an
unbacked claim, or one that is null, gets no macro, so a paper that uses it does not
compile. `verify` fails when the stored file differs from what `export` would write.
Macro names are letters only.

Source: showyourwork `\variable` (a number in the paper is a build dependency, never typed)
Code: `harness.runner.render_numbers`, `harness.runner.export`, `harness.runner.verify`

## HAR-8 Command line
`python -m harness run [name]` writes results, `verify [--no-rerun]` prints every check
and exits non-zero if any fails, `paper` writes the macro file, `init` installs the managed
files (HAR-13) into the current directory, and `check` prints every problem of HAR-14 and
exits non-zero if there is one. All but `init` act on the project root of HAR-12.

Source: CLAUDE.md, working rules
Code: `harness.runner.main`

## HAR-9 Spec tracing
`problems` reports: a duplicate item id; an item without `Source:` or `Code:`; a `Code:`
symbol that is not a public top-level function or class; a public symbol of a spec'd
package that no item names; an item no test marks; a test mark with an unknown id; a test
without a mark.

Source: OpenFastTrace (uncovered, orphaned and duplicate items); jamb (`pytest.mark.requirement`, fail on uncovered)
Code: `harness.trace.problems`, `harness.trace.items`, `harness.trace.public_symbols`, `harness.trace.marks`

## HAR-10 Comment share
`comment_share` is the number of lines carrying a comment or a docstring over the number
of non-blank lines. Files of 20 or more non-blank lines in the code directories stay at
or below `max_comment_share` of HAR-12; `check` reports the ones that do not.

Source: CLAUDE.md, working rules (code)
Code: `harness.trace.comment_share`, `harness.project.check`

## HAR-11 Design before code
Every module in `experiments/` has a record `design/<module>.md` with a non-empty section
for each of Question, Prediction, Design, Data, Controls, Analysis, Threats and Outcomes,
and its Question names at least one hypothesis or gate of the protocol.

Source: AsPredicted and OSF preregistration templates (hypothesis, measures, conditions, analysis, exclusions fixed before the data); Arp et al., "Dos and Don'ts of Machine Learning in Computer Security" (threats)
Code: `harness.trace.design_problems`

## HAR-12 Project
The harness is installed once and serves any project. A project is a directory whose
`pyproject.toml` has a `[tool.harness]` table; `project_root` returns the nearest one at or
above the working directory and fails when there is none. `config` returns that table:
`code` (directories whose Python files are hashed into a result's manifest and held to the
comment limit), `spec` (packages whose public symbols need spec items) and
`max_comment_share` (0.30 when absent) and, optionally, `vision`, the path of the vision
file that HAR-16 checks. The harness holds no project name, metric or
hypothesis.

Source: docs/design.md, "Reuse for the next paper" (the harness becomes its own package when a second paper uses it)
Code: `harness.runner.project_root`, `harness.runner.config`

## HAR-13 Managed files
`install` copies the files under `harness/templates/` into a project: the skills, the CI
workflow, the permission rules and the working rules. Skills and the workflow are replaced
whole. `.claude/settings.json` keeps what the project has and gains every `deny` and `ask`
rule of the template. `CLAUDE.md` keeps the project's text and gets the working rules
between the lines `<!-- harness:begin -->` and `<!-- harness:end -->`, replacing an earlier
block or going on top when there is none. Files under `harness/seed/` belong to the project
once written: `install` writes one only when the project has no file at that path, and
`stale` ignores them. `stale` lists every managed file that differs
from what `install` would write, so a project that fell behind the framework, or edited a
managed file, is visible.

Source: docs/design.md, "Reuse for the next paper"; copies per paper drift, so the copy is made and checked by a program
Code: `harness.project.install`, `harness.project.stale`

## HAR-14 Check
`check` returns the problems of a project: every broken trace link (HAR-9) for the `spec`
packages, every incomplete design record (HAR-11) against the hypotheses and gates of
`protocol/protocol.json`, every code file over the comment limit (HAR-10), every stale
managed file (HAR-13) and, when `[tool.harness]` names a `vision` file, every problem of
that file (HAR-16).

Source: CLAUDE.md working rules (spec tracing, design gate and comment share fail the build)
Code: `harness.project.check`

## HAR-15 Run kind and inputs
An experiment module states `RUN_KIND`, `pilot` or `confirmatory`; `run` refuses any other
value and records it in the manifest. A pilot may shape a hypothesis; only a confirmatory
run backs a claim (HAR-6). A module may list `INPUTS`, paths relative to the project root;
`run` records the SHA-256 of each file in the manifest and `assess` fails the result when
a recorded input is missing or has changed, so the data a result was computed from cannot
be swapped without a rerun.

Source: Hofman et al. 2023, "Pre-registration for Predictive Modeling" (state test-data access before the single confirmatory run); Registered Reports (exploratory analyses labelled); Luo et al. 2025 (agents substitute subsampled or synthetic data silently)
Code: `harness.runner.run`, `harness.runner.assess`

## HAR-16 Vision
The vision file states the problem and the research questions, where each question
stands, and how the statement changed. `vision.problems` reports:

* a missing header line `Reviewed against:` or `Pending:`;
* a missing section among: If you are lost, Objective, Problem, Limit of current practice,
  Core commitments, Research questions, Working assumptions, Out of scope, Gates, Change log
  (a `##` heading that contains the name, so a number or more words may surround it);
* in Limit of current practice: no link to a note under `research_notes/`, or a link to a
  note that does not exist;
* in the Research questions table (columns `id`, `status` and `evidence` among others): a
  repeated id; a status outside `open`, `supported`, `refuted`, `not tested`, `dropped`,
  `superseded by <id>`; a `supported` or `refuted` row whose evidence is not an existing
  result file with data kind `real` and run kind `confirmatory`;
* in the Change log table (columns `date`, `class`, `timing` and `trigger` among others): a
  date that is not `YYYY-MM-DD`; a class outside `status` (a result or a pre-written branch
  sets a status), `amendment` (the plan changes before the results it affects exist),
  `deviation` (the plan in force was not followed, or changes after those results exist) and
  `exploratory` (a question prompted by a result); a timing outside `before results` and
  `after results`; an amendment timed `after results`; an empty trigger.

Source: Heilmeier Catechism (objective without jargon, limits of current practice, exams); Cochrane living systematic review guidance (pre-specified update decisions, visible status of pending evidence); Willroth & Atherton 2024 (deviation table with timing relative to results); Nygard 2011 (dated records, superseded entries kept); reports/Research design best practices.md in the first project
Code: `harness.vision.problems`

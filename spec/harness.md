# Spec: harness

What the runner, the verifier and the tracer guarantee. An item is `## ID title`, a
statement, a `Source:` line and a `Code:` line naming the public symbols it governs.
`tests/` marks each test with the items it checks; `harness.trace.problems` fails on any
broken link.

## HAR-1 Result files
A result file is written only by `run`. It holds the experiment's payload, with floats
rounded to six decimals (a float that is not finite makes `run` fail: a value that
cannot be computed is stated as null by the experiment, never coerced), and a manifest: experiment name, data kind, run kind and input
hashes (HAR-15), the inputs that were opened (HAR-20), the SHA-256 of the design record
and of the experiment's own module (HAR-23), of the payload, of the protocol file, of every file in the project's code directories (`code` in
HAR-12) and of the environment (Python minor version, the name and version of every
installed distribution, the settings `PYTHONHASHSEED`, `TZ` and `LC_ALL`, and the source of
the harness itself), `tools`, the SHA-256 of what each external program the experiment
lists in `TOOLS` prints for `--version` (`tool_versions`), the
git commit and whether the tree was dirty. Experiments are the modules of the project's
`experiments` package; there is no separate registration.

Source: VISION.md, "What counts as evidence" 1; Sacred's run record (source hashes, commit, dirty flag, package versions)
Code: `harness.runner.run`, `harness.runner.registry`, `harness.runner.code_sha`, `harness.runner.environment_sha`, `harness.runner.tool_versions`

## HAR-2 Tampering
`assess` fails a result whose payload does not match its manifest hash, whose payload a
rerun does not reproduce exactly, or whose file name is not an experiment. The rerun is
what catches an edit made together with a forged hash.

Source: VISION.md, "What counts as evidence" 1; DataLad `rerun` compares only the exit code, which is too weak
Code: `harness.runner.assess`

## HAR-3 Staleness
`assess` fails a result when the protocol, the code, the environment or the version of a
listed tool differs from the one recorded in its manifest, and fails every result when `protocol/FROZEN.sha256` exists
and does not match the protocol.

Source: VISION.md, "Changing this file or the protocol"; DVC `dvc.lock` and Snakemake rerun triggers (code, params, input, software-env)
Code: `harness.runner.assess`

## HAR-4 Controls
Each control in a payload is checked against the protocol tolerances: `binomial` within
`z_max` standard deviations of `n * expected`, `min` at least `oracle_min`, `zero_mean`
within `z_max` standard errors of zero. An unknown kind fails, and so does a control that
is not well formed: a `binomial` needs `n` of at least 1, `expected` strictly between 0 and
1 and `hits` between 0 and `n`; a `zero_mean` needs `n` of at least 1 and a standard error that
is not negative (with a standard error of zero the mean must be exactly zero, which is the
form of a placebo that repeats a deterministic step); a `min` needs a number.

Source: VISION.md, "What counts as evidence" 4
Code: `harness.runner.assess`

## HAR-5 Verdicts come from the protocol
Every key of a payload's `verdicts` is a hypothesis or a gate of the protocol, so an
experiment cannot report on a hypothesis that was not specified in advance.

Source: VISION.md, "What counts as evidence" 2; OSF registration (analysis fixed before the data)
Code: `harness.runner.assess`

## HAR-6 Claims
A claim is backed when its result passes every check above, its verdict is the one the
claim expects (HAR-27) and follows from an evidence leaf (HAR-22),
the result's data kind is `real` and is the one the claim needs, and its run kind is
`confirmatory`. Synthetic data backs no claim, whatever the claim asks for. `verify` fails when a claim marked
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
files (HAR-13) into the current directory, `check` prints every problem of HAR-14 and
exits non-zero if there is one, `status` prints the stage of every experiment (HAR-24),
`report [name]` prints the report of one result or of all (HAR-26), `hook` answers
the hook event on standard input (HAR-25), `refs` prints every reference problem of HAR-32
and exits non-zero if there is one, `power` prints what each protocol rule can resolve
(HAR-33), `freeze` writes the preregistration snapshot (HAR-36), and `finding "<title>"` records
an open finding (HAR-37). All but `init` act on the project root of HAR-12. Started from
the command line with `PYTHONHASHSEED`, `TZ` or `LC_ALL` other than `0`, `UTC` and `C`, the
harness starts itself again with those values, so hashing order, time zone and locale are
the same in every run and rerun.

Source: CLAUDE.md, working rules
Code: `harness.runner.main`

## HAR-9 Spec tracing
`problems` reports: a duplicate item id; an item without `Source:` or `Code:`; a `Code:`
symbol that is not a public top-level function or class; a public symbol of a spec'd
package that no item names; an item no test marks; a test mark with an unknown id; a test
without a mark; and, from `hollow_tests`, a test function that holds neither an `assert`
nor a `raises` block, since a marked test that checks nothing hides the gap it claims to
close.

Source: OpenFastTrace (uncovered, orphaned and duplicate items); jamb (`pytest.mark.requirement`, fail on uncovered)
Code: `harness.trace.problems`, `harness.trace.items`, `harness.trace.public_symbols`, `harness.trace.marks`, `harness.trace.hollow_tests`

## HAR-10 The code is the document
`comment_problems` reports, as `path:line: text`, every comment in a file that is not a
pin or a tool directive, and every docstring longer than one line. A pin is a comment
that holds only bracketed ids, such as `# [SWS_IdsM_00503]`; a directive starts with
`noqa`, `type:` or `pragma`. A comment that explains the code is a second description of
it that nothing keeps true, so the explanation goes where it is checked: the name, the
spec item, or the design record. `comment_share` is the number of lines carrying a comment
or a docstring over the number of non-blank lines; files of 20 or more non-blank lines in
the code directories stay at or below `max_comment_share` of HAR-12. `check` reports both.

Source: CLAUDE.md, working rules (code); Böckeler on spec-anchored development (one living description, not two)
Code: `harness.trace.comment_share`, `harness.trace.comment_problems`, `harness.project.check`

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
`max_comment_share` (0.30 when absent) and, optionally, `vision` (the path of the vision
file that HAR-16 checks), `splits` (the path of the dataset split file that HAR-17 checks)
`mlsec` (boolean enabling the Arp et al. checks of HAR-18 and HAR-19) and `paper_skills`
(names of further skills that must be invoked before the paper is edited, HAR-25). The harness
holds no project name, metric or hypothesis.

Source: docs/design.md, "Reuse for the next paper" (the harness becomes its own package when a second paper uses it)
Code: `harness.runner.project_root`, `harness.runner.config`

## HAR-13 Managed files
`install` copies the files under `harness/templates/` into a project: the skills, the CI
workflow, the permission rules and the working rules. Skills and the workflow are replaced
whole; a skill is at most 60 lines, the rest of what it would say being a check. `.claude/settings.json` keeps what the project has and gains every `deny` and `ask`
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
`protocol/protocol.json`, every explanatory comment and every code file over the comment limit (HAR-10), every stale
managed file (HAR-13), every import of the harness from the project's code directories
(`harness_imports`: code that can reach the watcher can switch it off), every protocol key
that the vision file or a design record names and the protocol lacks (HAR-35), every
bibliography entry without an identifier (HAR-32), every problem of the findings register
(HAR-37), every rule whose `min_n` cannot resolve
its `min_effect` (HAR-33), when `[tool.harness]` names a `vision` file, every problem of
that file (HAR-16), when `[tool.harness]` names a `splits` file, every split problem
(HAR-17), and when `[tool.harness]` sets `mlsec = true`, every pitfall-audit problem in
`design/` (HAR-19).

Source: CLAUDE.md working rules (spec tracing, design gate and comment share fail the build)
Code: `harness.project.check`, `harness.trace.harness_imports`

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
  `superseded by <id>` (and `assess` fails `vision <id>: its evidence passes verify` when
  the result a `supported` or `refuted` row cites does not pass every check); a `supported` or `refuted` row whose evidence is not an existing
  result file with data kind `real` and run kind `confirmatory`, or whose result file holds
  no verdict equal to the status for a hypothesis named in the row's `hypothesis` cell;
* in the Change log table (columns `date`, `class`, `timing` and `trigger` among others): a
  date that is not `YYYY-MM-DD`; a class outside `status` (a result or a pre-written branch
  sets a status), `amendment` (the plan changes before the results it affects exist),
  `deviation` (the plan in force was not followed, or changes after those results exist) and
  `exploratory` (a question prompted by a result); a timing outside `before results` and
  `after results`; an amendment timed `after results`; an empty trigger.

Source: Heilmeier Catechism (objective without jargon, limits of current practice, exams); Cochrane living systematic review guidance (pre-specified update decisions, visible status of pending evidence); Willroth & Atherton 2024 (deviation table with timing relative to results); Nygard 2011 (dated records, superseded entries kept); reports/Research design best practices.md in the first project
Code: `harness.vision.problems`

## HAR-17 Split isolation and pilot firewall
When `[tool.harness]` names a `splits` file (JSON with top-level `train`, `val`, `test`
lists or a `folds` list of such dicts, plus optional `timestamps` mapping each item to a
sortable timestamp), `split_problems` reports: a missing file; missing `train`, `val` or
`test` roles; any overlap between roles within a fold; and, when `timestamps` is present,
any `test` item earlier than a `train` or `val` item. `runner.run` hashes the splits file
into the manifest as `splits_sha256` and `assess` fails when it changes. During a `pilot`
run, `pilot_guard` blocks both `INPUTS` entries and runtime file opens (`sys.addaudithook`)
that match any `test` item, raising `PermissionError` so pilot code cannot snoop on test
data.

Source: Arp et al., USENIX Security 2022, "Dos and Don'ts of Machine Learning in Computer Security" (P3 Data Snooping: test, temporal and selective; P5 Biased Parameter Selection)
Code: `harness.mlsec.split_problems`, `harness.mlsec.test_items`, `harness.mlsec.pilot_guard`

## HAR-18 Confirmatory ML-security evidence checks
When `[tool.harness]` sets `mlsec = true`, `result_problems` checks every `real`,
`confirmatory` result during `assess` and fails when any of the following is missing or
invalid: `splits_sha256` in the manifest; `calibration_split` in the payload equal to
`val` or `train_val` (never `test`); `dataset_sources` (non-empty list); `exclusions`
dict with `total >= 0`, `excluded >= 0`, and non-empty `reasons` whenever `excluded > 0`;
at least one `zero_mean` (placebo) and one `min` (oracle) entry in `controls`;
`simple_baseline` (non-empty string); `base_rate` dict with `n_units > 0` and at least
one of `prevalence` (in `(0, 1]`) or `false_alarm_rate` (in `(0, 1)`); at least one
imbalance-aware measure among `chance_level`, `pr_auc`, `mcc`, `tpr_at_fpr`; `validity`
dict with `passed == True`; and non-empty `threat_model`.

Source: Arp et al., USENIX Security 2022 (P1 Sampling Bias, P2 Label Inaccuracy, P3/P5 Calibration Isolation, P4 Spurious Correlations, P6 Inappropriate Baseline, P7/P8 Imbalance-Aware Measures and Base Rate, P9/P10 Problem-Space Validity and Threat Model)
Code: `harness.mlsec.result_problems`

## HAR-19 Design pitfall audit
When `[tool.harness]` sets `mlsec = true`, `pitfall_problems` checks every experiment
module in `experiments/` and reports if its `design/<module>.md` is missing a `## Pitfalls`
section or omits any of the ten pitfall tags `P1` through `P10` with a non-empty note.

Source: Arp et al., USENIX Security 2022 (§2, P1–P10 checklist before evaluation)
Code: `harness.mlsec.pitfall_problems`

## HAR-20 Observed file access
`watch` records, while its block runs, every file the process opens for reading and every
file it opens for writing, removes, renames, links, truncates or creates a directory for,
in forked worker processes too, as paths written from the project root (`relative`, which
resolves links so that two spellings of one file compare equal). Reads of Python source
and compiled modules, anything under `.venv`, `.git` or `__pycache__`, and files of the
interpreter and the operating system are left out; a write to a Python file is recorded.
Any access to a file under one of the `forbidden` directories raises `PermissionError`.
Starting a program raises unless its name is in `tools`; the file arguments of a listed
program count as reads. `os.system`, `os.exec*` and `os.posix_spawn` raise. If the record
kept by `watch` was removed or replaced while the block ran, leaving the block raises.

`run` executes an experiment inside `watch` with `results/` and `paper/generated/`
forbidden and the module's `TOOLS` allowed, and refuses to write a result when the
experiment

* read a file, inside the project or outside it, that is not in `INPUTS`, is not the
  protocol or the splits file, and was not written by the run itself;
* wrote a file inside the project;
* states `DATA_KIND = "real"` and lists no `INPUTS`, or left one of them unopened: a listed
  input that is never read is a claim about the data that nothing supports.

`DATA_KIND` is `synthetic` or `real`; `run` refuses any other value. The manifest records
`inputs_read`. The rerun of HAR-2 executes under the same rules, and a rerun that raises
fails its check instead of stopping `verify`.

Source: Luo et al. 2025 (agents substitute subsampled or synthetic data silently); PEP 578 audit hooks; review of 2026-12-22 (subprocesses, deletes and renames, files outside the project and one-of-many inputs were not seen; the record could be cleared from inside the run)
Code: `harness.observe.watch`, `harness.observe.relative`, `harness.runner.run`, `harness.runner.assess`

## HAR-21 Shape of a payload
`assess` fails a result when

* a leaf of `verdicts` is not `supported`, `refuted` or `not_tested`;
* `controls` lacks one of the three kinds `binomial` (chance), `min` (oracle) and
  `zero_mean` (placebo);
* its data kind is `real` and its manifest lists no inputs.

Source: VISION.md, "What counts as evidence" 2 and 4; the `run-experiment` skill stated all three as prose
Code: `harness.runner.shape_problems`

## HAR-22 A verdict follows from its evidence under the protocol's rule
The rule that decides a hypothesis or gate is part of its protocol entry and nowhere
else: `"rule": {"op": "<" | "<=" | ">" | ">=", "threshold": number or the name of another
key of the same entry, "min_n": positive integer}`. `min_n` may instead be
`{"pilot": integer, "confirmatory": integer}` when the two kinds of run plan different
counts. `rule_of` returns the operator, the resolved threshold and the `min_n` of the
given run kind, and raises when the entry has no well-formed rule. A rule may hold
`"refuted": {"op", "threshold"}`, a second comparison for the refuted side; the leaf then
also carries `refuted_value`, and a result that meets neither comparison is `not_tested`:
this is how a non-inferiority test keeps its inconclusive outcome. A
payload may carry `evidence`, a tree shaped like `verdicts`; a leaf is
`{"value": number or null, "n": integer}` (positive when all values are present and
`tested` is not false, and at least `0` when `tested` is false or a value is null) and
optionally `"tested": false`.
`derive` returns `not_tested` when `tested` is false, a value is null or `n` is below
`min_n`, otherwise `supported` when `value op threshold` holds, otherwise `refuted` (with a
`refuted` comparison: only when that one holds for `refuted_value`); the
rule is that of the hypothesis the leaf sits under. `assess` fails a result when a leaf
is malformed, when the protocol states no rule for its hypothesis, or when the derived
verdict is not the one stored at the same place in `verdicts`. A claim is backed (HAR-6)
only when its verdict has an evidence leaf. The experiment therefore supplies a number
and a count; which comparison, against what, and how many units are enough were fixed in
the protocol before the run.

Source: VISION.md, "What counts as evidence" 2 ("as computed by code from the protocol"); Registered Reports (decision rule fixed in advance); review of 2026-12-22 (an operator and a threshold path chosen by the payload could be flipped or pointed at any number)
Code: `harness.runner.derive`, `harness.runner.rule_of`, `harness.runner.assess`

## HAR-23 Run ledger and design binding
`run` records the SHA-256 of `design/<experiment>.md`, its `## Changes` section left out,
in the manifest as `design_sha256`, and that of `experiments/<experiment>.py` as
`module_sha256`, and appends one line to `results/ledger.jsonl`: experiment, data kind, run kind, the
payload, protocol, code, design and module hashes, and `previous`, the SHA-256 of the line before
it (empty for the first). `ledger_problems` reports a line whose `previous` does not match, and a ledger of which
the lines in the last commit are no longer the first lines: history that was committed
cannot be rewritten unnoticed.
`assess` fails a result when

* the design record differs from the one hashed at the run;
* the last ledger line of the experiment does not carry the result's payload hash, which
  is what a result file written by anything but `run` lacks;
* it is confirmatory and an earlier ledger line of the experiment has the same payload
  hash with run kind `pilot`: a pilot relabelled after its result was seen;
* it is confirmatory and was run from a tree with uncommitted changes;
* it is confirmatory and the ledger holds another confirmatory outcome of the experiment
  (a different payload hash) that no `deviation` line under `## Changes` of the design
  record cites by its first 12 characters: one confirmatory run, or every other one
  explained.

`runs` returns the ledger lines of one experiment, so that the number of confirmatory runs
and of distinct outcomes is a fact that can be printed.

Source: Hofman et al. 2023 (one confirmatory run); Registered Reports (the plan is fixed before the data); Willroth & Atherton 2024 (deviations visible); Sacred's run database, reduced to an append-only file
Code: `harness.runner.ledger_problems`, `harness.runner.runs`, `harness.runner.run`, `harness.runner.assess`

## HAR-24 Stage of each experiment
`stages` returns, for every name that has a design record, an experiment module or a
result file, the stages it has proof for, in the order `design` (the record is complete,
HAR-11 and, with `mlsec`, HAR-19), `code` (the module exists), `run` (the result file
exists), `verify` (every check of `assess` on that result passes, without the rerun) and
`claim` (a claim on it is backed), together with `next`, the command of the first stage
without proof (`/design`, `/write-code`, `/run-experiment`, `/verify-results`,
`/write-paper`, or `-` when all hold), and `blocked`, the failing checks of that stage. A
later stage counts only when every earlier one holds. `design_gate` returns what the design record of one experiment still lacks, whether or
not its module exists yet. `status` renders this as text, after
the rows of the vision's Gates table whose date has passed and the next one to come, when
the project has a `VISION.md` with such a table.

Source: CLAUDE.md working rules, "Flow" (a stage starts only when the one before it has produced its output); Snakemake (the next job is derived from which outputs exist)
Code: `harness.flow.stages`, `harness.flow.status`, `harness.flow.design_gate`

## HAR-25 Hooks
`respond` answers one Claude Code hook event, given as the event's JSON, with the text to
print:

* `SessionStart`: the text of `status`, so every session, and every context compaction,
  begins from where the project stands.
* `UserPromptSubmit`: `route` matches the prompt against one pattern per skill, case
  ignored, and returns the skills that match in the order of the flow; the answer names
  them as the skills to load before any other tool call, and is empty when none matches
  or when the prompt is a task notification and not a request. When more than three match,
  the answer asks for `status` and the skill of the stage the request is at instead.
* `PostToolUse` for `Skill`: the skill is recorded as invoked in this session. That
  record, not the agent's word, is what the next two rules read.
* `PreToolUse` for a file-editing tool: a `deny` decision when the file is under
  `results/` or `paper/generated/` or is `protocol/FROZEN.sha256`; when it is an
  experiment module whose design record is incomplete (the reason lists what is missing);
  and when a skill that `governing` returns for the file was not invoked in this session.
  `governing` maps `experiments/` to `run-experiment`, the `spec` packages, `spec/` and
  `tests/` to `write-code`, `paper/` to `write-paper` followed by the project's
  `paper_skills` (HAR-12), `design/` to `design`, `research_notes/` to `survey`, and
  `VISION.md` and `protocol/` to `research-vision`, and `findings.md` to `improve`. An allowed edit to the module of an
  experiment that has run gets `additionalContext` quoting the `## Changes` line its next
  run will need (HAR-29).
* `PreToolUse` for `Bash`: a `deny` decision when the command names one of the
  guarded locations (the three above and `design/reviews/`) together with a redirection or a command that writes, moves or
  deletes files, or names a skill or cooldown record of this hook, unless that part of
  the command starts a `harness` command (text after `#` does not count); when a part of it starts a
  `harness run` and `run-experiment` was not invoked, or a `harness paper` and
  `write-paper` was not; when it stops processes by name or all at once (`pkill`,
  `killall`, `kill -1`), since an agent stops only what it started, by process id; and when it is `git commit` while `check` reports a problem,
  which the reason lists (a command that first changes to a directory outside the
  project commits elsewhere and is not judged by this project's check).
* `PostToolUse` for a file-editing tool: `additionalContext` listing, for a Python file in
  the code directories, its comment problems (HAR-10) and, for a `.tex` file of the paper,
  its history-style lines (HAR-30) and typed numbers (HAR-28); and for a paper source or
  a Markdown file under `design/`, `research_notes/` or `docs/`, or `VISION.md`, its style
  findings (HAR-31). For `Bash` after
  `harness run <name>`: the report of that result (HAR-26), to be quoted.
* `SubagentStop` of the `design-reviewer` agent: the review is recorded (HAR-34).
* `Stop` and `SubagentStop`, unless the event says a stop hook is already active or this session was sent
  back less than 60 seconds ago (the flag alone is not reliable when other hook output
  comes between two stops): a `block` decision whose
  reason lists what the hand-over lacks, or nothing when it lacks nothing. `handover`
  returns that list for the last message of the turn:
  - a line that names an experiment or a protocol hypothesis or gate and carries a decimal
    or a percentage that is neither printed by `report` for a stored result nor a value of
    the protocol: the number has no location;
  - a message that has such a line and names no `results/<name>.json`;
  - a message that admits a fault (a mistake, a false positive, a misfire, a bypass, a
    regression) and cites no finding id of HAR-37;
  - when files under the code directories, `spec/`, `tests/` or `design/` differ from the
    last commit: every problem of `check`, each of which carries its file and, where one
    exists, its line.
* anything else: nothing.

`install` merges the template's `hooks` into `.claude/settings.json` the way it merges
permission rules. The Bash rule is a tripwire, not a wall: HAR-2, HAR-20 and HAR-23 are
what a determined edit still has to get past.

Source: Claude Code hooks reference (code.claude.com/docs/en/hooks, read 2026-12-22): exit 0 with a `hookSpecificOutput.permissionDecision` of `deny` blocks a tool call in every permission mode, plain stdout of `SessionStart` enters the context, no hook can force a skill to load, and a turn that stop hooks continued eight times in a row is ended regardless, so `verify` and CI stay the gate; anthropics/claude-code issue 54360 (`stop_hook_active` false on repeated fires; a 60-second sentinel as the workaround); obra/superpowers `verification-before-completion` (no completion claim without fresh evidence) and `code-reviewer.md` (file:line per finding); diet103/claude-code-infrastructure-showcase (prompt router from a rules file); S. Spence's router trials (keyword routers misfire); METR 2025 (instructions do not stop evaluator edits)
Code: `harness.hooks.respond`, `harness.hooks.route`, `harness.hooks.handover`, `harness.hooks.governing`, `harness.project.install`

## HAR-26 Report
`report` returns, for one result, the text to quote when the result is reported, every
line ending in the place it was read from (`results/<name>.json#/payload/...`): the
experiment, data kind, run kind and whether `assess` passes without the rerun, naming the
failed checks; each verdict leaf with, when it has evidence, the value, the operator, the
protocol path, the threshold and `n`; each control with its numbers and whether it holds; how
many inputs are listed and how many were opened; the number of runs in the ledger; and a
last line that says what the result cannot be cited for when it is synthetic or a pilot.

Source: the `verify-results` skill (numbers are read from the result file, not from memory); Beel et al. 2025 (hallucinated numerical results)
Code: `harness.flow.report`

## HAR-27 Negative results
A claim may state `expects`: `supported` (the default), `refuted` or `not_tested`. It is
backed when the stored verdict equals it, under the other conditions of HAR-6, so a
refuted hypothesis enters the paper the same way a supported one does: as a claim with
numbers. A claim that expects anything else is never backed. For every result that a claim
marked `in_paper` names, `assess` fails `paper reports every verdict of <result>` unless
each leaf of its `verdicts` is named by a claim marked `in_paper`, and lists the leaves
left out, so an arm cannot be dropped from the paper because it failed. The same check
runs for every real, confirmatory result that no claim in the paper names: each of its
verdicts needs a claim that carries `omitted`, the reason the result is not reported, so a
whole experiment cannot disappear either.

Source: VISION.md, "What counts as evidence" 2 (all three outcomes are reported); Registered Reports (results are published whatever their direction); Arp et al., USENIX Security 2022 (P7, P8: selective reporting); ImpossibleBench (a legitimate way out reduces cheating)
Code: `harness.runner.assess`

## HAR-28 Typed numbers
`typed_number_problems` reads every `.tex` file under the paper directory, `generated/`
apart, comments removed, and reports each number written as `\num{<digits>}`, as a bare
decimal, or before `\%` that is not a key of `paper/typed.json` with a non-empty reason. A
reason of the form `protocol:<dotted path>` is checked: the protocol must hold that very
number there. A decimal that is part of a length, an option or a dotted version is not a
number in this sense. `verify` fails on each problem. A measured number therefore reaches
the paper only as a macro of HAR-7, and every other number has a stated origin.

Source: showyourwork (a number in the paper is a build dependency); Beel et al. 2025 (hallucinated numerical results); review of 2026-12-22 (any number anywhere in the protocol could be typed anywhere; files in subdirectories were not read)
Code: `harness.runner.typed_number_problems`, `harness.runner.verify`

## HAR-29 Change of plan
A change to how a hypothesis is tested is a decision, and the decision is recorded where
the plan is. When the last ledger line of an experiment carries a design hash, or a
module hash, other than the current one, `run` refuses unless the design record has a
section `## Changes` with, for each of the two that changed, a line of the form
`- YYYY-MM-DD amendment|deviation <first 12 characters of the earlier hash>: rationale`,
the rationale not empty. `plan_problems` returns what is owed, quoting each hash to cite,
or nothing. `amendment` is a change made before the results it affects were seen,
`deviation` one made after. The `## Changes` section is not part of the design hash, so
recording a decision is not itself a change of plan. Library code is not covered here:
its record is the spec item it is anchored to.

Source: Willroth & Atherton 2024 (deviation table: what was planned, what changed, why, when relative to the data); Nygard 2011 and npryce/adr-tools (a decision record names the one it supersedes); SPIRIT 2025 (dated amendments)
Code: `harness.runner.plan_problems`, `harness.runner.run`

## HAR-30 The paper states results, not the project's history
`prose_problems` reads every `.tex` file under the paper directory, `generated/` apart, comments and
the arguments of citation, reference, label, input, graphics and link commands removed,
and reports as `file:line` each line that carries an ISO date, a commit hash, a path into
`results/`, `design/`, `experiments/` or `protocol/`, or wording that narrates how the
work came about (change log, amended, draft numbers, rerun, previously, originally,
initially, an earlier version, was renamed or replaced, we decided, after the review,
harness, ledger, pilot run, commit). Sections whose title names the artifact,
reproducibility, availability or deviations are exempt, since that is where such
statements belong. `verify` fails on each problem.

Source: the author's instruction of 2026-12-22 (no audit-log style in the paper); Registered Reports (deviations are disclosed in their own section, the results section reports results)
Code: `harness.runner.prose_problems`, `harness.runner.verify`

## HAR-31 Plain, formal prose
`style.problems` returns, as `line: finding`, what the prose of a text breaks of three
rules taken from Simplified Technical English and formal academic usage: a sentence has at
most 25 words; no contraction; none of a fixed list of informal or vague words (such as
"a lot", "very", "really", "basically", "things", "etc"). Headings, table rows, block
quotes, fenced code, lines that start a LaTeX command, inline code, mathematics and
command names are not prose. A sentence ends at a full stop, a question or exclamation
mark, a colon or a semicolon, and may run over several lines; it is reported at the line
where it starts. The hook of HAR-25 reports these findings after an edit; they are advice
to act on, not a failure of `verify`, because a word list and a word count cannot judge a
sentence.

Source: ASD-STE100 Simplified Technical English (rule 5.1: descriptive sentences of at most 25 words; no contractions; approved words used in one meaning); the author's instruction of 2026-12-22
Code: `harness.style.problems`

## HAR-32 References resolve to what they are cited as
`entries` parses a BibTeX text into the fields of each entry. `problems` reports every
entry of `paper/refs.bib` that has no `doi`, `eprint` or `url`; `check` includes it.
`doi_title` asks the DOI handle service whether a DOI exists, whatever its registration
agency, and Crossref for its title and subtitle; it returns the title, an empty text when
the DOI exists and Crossref does not hold it, or nothing when the DOI does not exist. A
DOI copied from a link is also tried without a trailing version, `.full`, `.pdf` or
`/text`. `arxiv_titles` asks arXiv once for all identifiers and returns the title of each
one it knows. `overlap` is the share of words two titles have in common, case and
punctuation ignored. `online_problems` reports a bibliography entry whose identifier does
not resolve or whose registered title overlaps the cited one by less than 0.6, and every
DOI or arXiv id in a note under `research_notes/` that does not resolve. A registry that
cannot be reached is reported as such and never as an identifier that does not resolve.
It needs the network, so it is the `refs` command and not part of `check`.

Source: the `survey` and `write-paper` skills (no reference from memory; every entry resolves); RefChecker (markrussinovich/refchecker); Crossref REST API and arXiv API
Code: `harness.refs.entries`, `harness.refs.problems`, `harness.refs.doi_title`, `harness.refs.arxiv_titles`, `harness.refs.overlap`, `harness.refs.online_problems`

## HAR-33 The planned sample can resolve the planned effect
A protocol rule may state `min_effect`, the smallest difference from the threshold that
matters. `rule_problems` reports every hypothesis or gate without a well-formed rule
(HAR-22) and, for a threshold `t` strictly between 0 and 1, every rule whose `min_n` is
below `ceil(1.96^2 * t * (1 - t) / min_effect^2)`, the number of units at which the 95%
normal half-width of a proportion at the threshold equals `min_effect`; the message states
that number. `power` prints, per rule, the operator, the threshold, `min_n` and the
half-width `1.96 * sqrt(t * (1 - t) / min_n)`, followed by the problems.

Source: the `design` skill, item 12 (smallest effect of interest; an under-powered null is `not_tested`); Arp et al., USENIX Security 2022 (P7, P8); Lakens 2022, "Sample Size Justification"
Code: `harness.runner.rule_problems`, `harness.flow.power`

## HAR-34 Independent review of a design
The harness installs an agent, `design-reviewer`, that can read and search but not write,
starts without the author's context, and ends its answer with `Experiment: <name>` and
`Verdict: accept` or `Verdict: revise`. When that agent stops, the hook writes
`design/reviews/<name>.md`: the hash of the design record as reviewed (HAR-23), the
verdict, and the review. An answer without the two lines, or naming no existing record,
is sent back. The record is written by the hook, not by an agent, and edits to
`design/reviews/` are denied. `review_problems` reports a design without a review, one
that changed after its review, and one whose review says `revise`. `run` refuses a
confirmatory experiment while `review_problems` reports anything.

Source: Anthropic, harness design for long-running applications (self-review skews positive); obra/superpowers `requesting-code-review` (a reviewer with fresh context, file and line per finding); Registered Reports (stage 1 review of the plan before data)
Code: `harness.runner.review_problems`, `harness.hooks.respond`, `harness.runner.run`

## HAR-35 Protocol keys named in the plan exist
`protocol_links` reads the vision file and every design record and reports, as
`file:line`, each back-quoted dotted name whose first part is a top-level key, a
hypothesis or a gate of the protocol and whose remaining parts do not lead to a value
there. A threshold that the plan names and the protocol does not hold is therefore found
before a run, not after.

Source: review of 2026-12-22 (the design gate read headings only); the `design` skill (thresholds are named from the protocol, not repeated)
Code: `harness.trace.protocol_links`

## HAR-36 Freeze
`frozen_files` returns the SHA-256 of the protocol, the vision file, the splits file when
the project has one, and every design record (its `## Changes` section left out), the
protocol first. `freeze_problems` returns what stands in the way of a frozen plan: every
problem of `check`, every problem of `rule_problems`, every `review_problems` of an
experiment whose run kind is `confirmatory`, and an existing frozen file. `freeze` writes
`protocol/FROZEN.sha256`, one `<hash>  <path>` line per file, and raises with the list
when there is a problem. Once the file exists, `assess` fails `frozen: <path> unchanged`
for every listed file whose hash differs, beside the protocol check of HAR-3. The file is
hook-guarded and is committed; the commit is what dates it.

Source: OSF registrations and AsPredicted (a frozen, time-stamped plan); VISION.md gate table (protocol frozen before confirmatory runs)
Code: `harness.runner.frozen_files`, `harness.runner.freeze_problems`, `harness.runner.freeze`, `harness.runner.assess`

## HAR-37 Findings: a fault is closed by a guard and a test
`findings.md` is the register of what went wrong. An entry is `## F-<n> title` with the
fields `Found:` (date and how), `Cause:`, `Guard:` (the spec item that now refuses the
fault), `Test:` (the test functions that fail if it returns, a test of the harness
written as `harness:<name>`) and `Status:` (`open`, `closed`, or `accepted: <reason>` for
a known limit). `entries` returns the entries. `problems` reports: an id used twice; an
entry without Found or Status, or, unless it is open, without Cause; a status outside the
three; a closed entry without a Guard or a Test; and a closed entry that names a test
which does not exist in the project's `tests/`. `check` includes these, so a deleted
regression test reopens the fault it guarded. `unresolved` returns the open entries:
`status` prints them, the hand-over check of HAR-25 lists them at the end of every turn,
and `freeze` refuses while there is one. An open entry does not fail `check`, so that the
register itself can be committed while the work on a finding goes on. `add` appends an open
entry with the next free id and the date. The `improve` skill is the stage that turns a
fault into an entry, a guard and a test; the hook of HAR-25 asks for the entry when a
reply admits a fault.

Source: the author's instruction of 2026-12-22 (what was found must not happen again); blameless post-mortem practice (Beyer et al., Site Reliability Engineering, ch. 15: every incident ends in an action item that is tracked); obra/superpowers `writing-skills` (no skill without a failing test first); regression testing
Code: `harness.findings.entries`, `harness.findings.problems`, `harness.findings.unresolved`, `harness.findings.add`

## HAR-38 Antigravity hooks and managed workspace files
`install` writes `AGENTS.md` (with the same managed working-rules block as `CLAUDE.md`),
mirrors every managed skill under `.agents/skills/<name>/SKILL.md`, and merges
`.agents/hooks.json` so Antigravity invokes `python -m harness hook` on `SessionStart`,
`PreInvocation`, `PreToolUse`, `PostToolUse` and `Stop`. When `respond` receives an
Antigravity camelCase payload (`hookEventName`), it dispatches to `respond_agy`, which
emits strict protojson responses: `SessionStart` injects `flow.status`; `PreInvocation`
routes skills only when `invocationNum == 0`; `PreToolUse` denies guarded paths,
incomplete designs, unloaded governing skills, guarded shell writes and failing `git
commit` checks, and returns `ask` on author-owned files (`VISION.md`, `protocol/`,
`tests/`, `pyproject.toml`, `provenance/`, `paper/claims.json`, `paper/typed.json`);
`PostToolUse` marks a skill loaded when `read_file` opens its `SKILL.md`; and `Stop`
returns `continue` when unresolved findings or failing project checks remain and
`continuationActive` is false.

Source: Antigravity Customization System (`hooks.json`, `AGENTS.md`, `.agents/skills/`); HAR-13 and HAR-25
Code: `harness.hooks.respond_agy`

## HAR-39 Independent escape auditor and improvement loop
The harness installs a read-only agent, `escape-auditor`, that inspects designs, code,
tests, stored results and `results/ledger.jsonl` for bypasses, faked controls or
unlogged plan changes without the author's context. Its answer lists zero or more
`Escape: <one-line finding>` lines and ends with `Scope: <name>` and
`Verdict: clean` or `Verdict: escape_detected`. `record_audit` validates that format
(requiring at least one `Escape:` line when `Verdict` is `escape_detected` and blocking
otherwise), writes the audit to `design/audits/<scope>.md` (guarded against direct agent
edits), and appends each `Escape:` line as an open finding in `findings.md` via
`findings.add` unless an open entry with the same title already exists. Every detected
escape therefore enters the improvement loop of HAR-37 and blocks hand-over and `freeze`
until closed by a guard and a test. `respond` runs `record_audit` on `SubagentStop` when
`agent_type` is `escape-auditor`.

Source: the author's request of 2026-12-23 (monitoring agent for escapes with an automatic improvement loop); HAR-34 and HAR-37
Code: `harness.hooks.record_audit`, `harness.hooks.respond`

## HAR-40 Exact binomial upper-bound control
`CONTROL_KINDS` includes `upper_bound` for zero-event or rare-event placebos where a
Gaussian standard error at `p = 0` degenerates. An `upper_bound` control carries integer
`hits` (`0 <= hits <= n`), positive integer `n`, and `max_upper` strictly between `0` and
`1`. `clopper_pearson_upper` computes the exact one-sided 95% Clopper-Pearson upper bound
(`1 - 0.05^(1/n)` at `hits = 0`, `1.0` at `hits = n`, and exact binomial-tail bisection
otherwise), and `_control_ok` passes iff that bound is at most `max_upper`. Thus `hits = 0`
at `n = 1` fails (`0.95 > 0.05`), while `hits = 0` at `n = 59` passes (`0.0495 <= 0.05`).
`mlsec.result_problems` accepts either `zero_mean` or `upper_bound` as the required placebo
control.

Source: Clopper and Pearson (1934); design-reviewer audit of 2026-12-23 (zero-SE placebo loophole); HAR-4 and HAR-18
Code: `harness.runner.clopper_pearson_upper`, `harness.mlsec.result_problems`

## HAR-41 Subprocess enforcement in the pilot firewall
`mlsec.pilot_guard` extends its `sys.addaudithook` listener beyond `open` to also inspect
`subprocess.Popen` and `os.system` calls. If any command token or argument resolves to (or
names) a path in the active test-split blocklist, the hook raises `PermissionError`,
preventing pilot experiments from bypassing HAR-17 through external tools such as `tshark`,
`tar` or shell commands.

Source: audit of 2026-12-23 (subprocess bypass of Python `open` audit hook); HAR-17
Code: `harness.mlsec.pilot_guard`

## HAR-42 CLI design-review recorder
`python -m harness record-review` reads an independent `design-reviewer` output from
stdin and passes it to `hooks._record_review(text, root)`, which validates the trailing
`Experiment: <name>` and `Verdict: accept|revise` lines against an existing design
record and writes `design/reviews/<name>.md` stamped with `_design_sha(root, name)`. It
returns exit code `0` on success and `1` (printing the validation reason) on rejection.
This lets harnesses without Claude Code's `SubagentStop` hook (such as Antigravity)
record independent design reviews through the guarded CLI without allowing direct agent
edits to `design/reviews/`.

Source: design-review recording gap in Antigravity (2026-12-23); HAR-34 and HAR-38
Code: `harness.runner.main`

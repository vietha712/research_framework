# Research harness: design and sources

The harness is the part of a research project that does not depend on the paper: the
runner, verifier and tracer in `harness/`, and the skills, working rules, permission rules
and CI workflow that `python -m harness init` installs from `harness/templates/`. Its guarantees
are stated as testable items in `spec/harness.md`; this note records why it is built this
way and which public projects each mechanism comes from (surveyed 2026-12-17).

## The four chains

Each chain is closed by a program, not by a rule in prose.

| Chain | Links | Closed by |
|---|---|---|
| Design | idea → survey note → `design/<experiment>.md` → experiment module | `harness.trace.design_problems`, run by `harness check` |
| Code | source (paper, standard, plan) → spec item → public symbol → marked test | `harness.trace.problems`, run by `harness check` |
| Results | `VISION.md` hypothesis → protocol threshold → experiment → result file with manifest | `harness verify` |
| Paper | result verdict → claim → LaTeX macro → sentence | `harness verify`, then the LaTeX compiler |

A broken link is always visible as a failing check: an untested spec item, a public
function nobody specified, a result older than its code, a verdict the protocol never
named, a claim without support, a macro file that differs from the stored results.

## What was borrowed

| Mechanism here | Taken from | What they do |
|---|---|---|
| The spec outlives the task and is the reference for later changes | Böckeler's "spec-anchored" level ([martinfowler.com](https://martinfowler.com/articles/exploring-gen-ai/sdd-3-tools.html)); [OpenSpec](https://github.com/Fission-AI/OpenSpec) keeps one living `specs/` directory | spec-kit and Kiro specs are per task and end with the branch |
| Stable item ids; checker reports uncovered, orphaned and duplicate items | [OpenFastTrace](https://github.com/itsallcode/openfasttrace), [Doorstop](https://github.com/doorstop-dev/doorstop) | tags in code comments, YAML item files |
| Tests point at items with a pytest marker; an uncovered item fails the run | [jamb](https://jamb.readthedocs.io/en/stable/user-guide/pytest-integration.html) `@pytest.mark.requirement`, `--jamb-fail-uncovered` | same idea, with a requirements database |
| The spec names the code (`Code:` line), so the code needs no tag | [StrictDoc](https://github.com/strictdoc-project/strictdoc) forward relations (`RELATIONS: TYPE: File, FUNCTION:`) | also supports `@relation` markers in code |
| Manifest per result: source hash, commit, dirty flag, package versions | [Sacred](https://sacred.readthedocs.io/en/stable/observers.html) run record | stores the same in an observer database |
| A result is stale when code, parameters or environment changed | [DVC](https://doc.dvc.org/user-guide/project-structure/dvcyaml-files) `dvc.lock`, [Snakemake](https://snakemake.readthedocs.io/en/stable/executing/cli.html) rerun triggers | content hashes per dependency |
| Rerun compares output content | a weakness of [DataLad](https://docs.datalad.org/en/stable/generated/man/datalad-run.html) `rerun`, which compares the exit code only | — |
| Paper numbers are build dependencies, never typed | [showyourwork](https://show-your.work/en/latest/latex/) `\variable{}` | registers each value as a Snakemake output |
| Frozen protocol hash; verdicts only for hypotheses named in advance | [OSF registrations](https://help.osf.io/article/330-welcome-to-registrations), [Registered Reports](https://www.cos.io/initiatives/registered-reports) | frozen, timestamped plan; unregistered analyses labelled exploratory |
| A complete design record before the experiment exists | [AsPredicted](https://aspredicted.org) and OSF preregistration templates; Arp et al., [Dos and Don'ts of ML in Computer Security](https://arxiv.org/abs/2010.09470) for threats | hypothesis, measures, conditions, analysis and exclusions fixed before the data |
| Claims file mapping each claim to the result that reproduces it | [ACSAC artifact guide](https://submit.acsac.org/docs/artifact_guide/), [USENIX Security artifact appendix](https://secartifacts.github.io/usenixsec2026/instructions) | both require a list of major claims and how to reproduce each |
| The agent cannot write the evaluation side | [karpathy/autoresearch](https://github.com/karpathy/autoresearch): the agent edits `train.py` only, the eval code is read-only | there the rule is prose; here it is a deny rule in `.claude/settings.json` |
| Rules that must always hold are deny rules, hooks or tests | [Claude Code best practices](https://code.claude.com/docs/en/best-practices) | "if something has to happen every time, make it a hook, a deny rule" |
| Refuted and not-tested are valid, reported outcomes | [ImpossibleBench](https://arxiv.org/html/2510.20270v1): a legitimate way out reduced cheating; autoresearch logs crashes | — |

## Failures this is designed against

Observed in published audits of research agents and coding agents:

* Hallucinated numerical results, and 42% of experiments failing on coding errors, in AI
  Scientist ([Beel et al.](https://arxiv.org/abs/2502.14297)). Here: no number without a
  result file, a rerun and a macro.
* Silent substitution of subsampled or synthetic data, and selection on test performance
  ([Luo et al.](https://arxiv.org/html/2509.08713v2)). Here: `DATA_KIND` in the manifest,
  `needs_data` on the claim, thresholds fixed in the protocol. The same paper found an
  auditor 55% accurate from the paper alone and 82% with logs and code, which is the
  argument for shipping `results/` and the claims file as the artifact.
* Editing tests, special-casing them, or patching the evaluator ([METR](https://metr.org/blog/2025-06-05-recent-reward-hacking),
  ImpossibleBench). Asking the model not to cheat did not change the rate. Here: expected
  values come from arithmetic written in the test, controls (random, oracle, permuted
  mask) must land where theory puts them, and the protocol and results are guarded.
* Self-review skews positive ([Anthropic, harness design](https://www.anthropic.com/engineering/harness-design-long-running-apps)).
  Here: verdicts are computed by code from protocol thresholds, not judged.
* Spec bloat and duplicated truth (Böckeler's criticism of spec-kit). Here: one short
  item per behaviour, values kept in the protocol only, long layouts moved out of
  docstrings into the spec instead of copied.

## Deliberately left out

MLflow, Sacred's database, DVC remotes, Snakemake, showyourwork itself, Hydra, Quarto and
per-task spec folders. Each solves a problem this project does not have at one author and
megabyte-scale results, and each adds a second place where state lives.

## Limits

What the harness does not guarantee, so nobody assumes it does:

* A trace link shows that a test names an item, not that the test is adequate.
* Deny rules and the edit hook cover the agent's edit tools; the Bash hook is a pattern
  match that a determined command gets past. What such a command still has to defeat is the
  ledger line (HAR-23), the rerun (HAR-2) and the observed file access (HAR-20). All of
  these live in files the same user can write: an agent that rewrites the result, the
  ledger chain and the module together is caught only by review of the commit history, so
  `results/` must be committed after every run.
* Observed file access sees the Python process and its forked workers. A subprocess, a
  worker started with `spawn`, or a C extension that opens files itself is not seen; a
  real run whose inputs are read only that way is refused, not passed.
* An evidence leaf proves that the stored value, compared with the protocol threshold,
  gives the stored verdict. It does not prove the value was computed correctly; the
  controls and the spec'd, hand-checked metrics are what speak to that.
* The prompt router is a keyword match. It names skills; it cannot load them, and no hook
  can. A request that matches no pattern gets no reminder.
* The pilot or confirmatory label is declared by the experiment module. The harness
  refuses a pilot as evidence but cannot tell whether confirmatory data was looked at
  before; that is stated in the design record.
* The vision check reads structure, vocabulary and evidence paths. It cannot tell whether
  a timing entry is true; the commit history of `results/` can.
* CI runs `verify --no-rerun`: bit-exact reruns across machines are not established.
* A result written from a dirty tree is recorded as such but still accepted.
* The typed-number check (HAR-28) reads `\num{}`, bare decimals and percentages. A number
  spelled in words, or an integer outside `\num{}`, is not seen.
* Bibliography entries are not checked mechanically. [RefChecker](https://github.com/markrussinovich/refchecker)
  does this and fits the CI job once `refs.bib` exists.

## Added after the 2026-12-19 review of research-design practice

| Mechanism | Taken from | Closes |
|---|---|---|
| Vision with a status and evidence cell per question, a currency header and a link from each gap to a dated survey note (HAR-16) | Heilmeier Catechism; Cochrane living-review guidance (pre-specified update decisions, visible pending evidence) | the vision fixed direction but did not say where the project stands |
| Change log with class and timing; an amendment cannot be dated after the results it affects | Willroth & Atherton 2024 deviation table; SPIRIT 2025 dated amendments; Nygard's superseded records | a change of criterion after seeing data was visible only if someone wrote it down |
| `RUN_KIND`; only a confirmatory run backs a claim (HAR-15) | Hofman et al. 2023; Registered Reports | one category of run for both forming and testing a hypothesis |
| `INPUTS` hashed into the manifest (HAR-15) | DVC dependency hashes; Luo et al. 2025 on silent data substitution | data could change under a stored result |
| Managed files installed and compared by a program (HAR-13); tests on `ask` | METR 2025 and Huang et al. 2026: instructions do not stop evaluator edits, controls outside the agent's reach do | copies drifting per paper; the checks themselves editable without notice |

The vision structure and the change classes are assembled from practitioner formats, not
from a controlled study of goal documents for research agents; none was found.

## One framework, many papers

The harness started inside the first paper's repository and was split out on 2026-12-19.
It is installed as a package (`pip install -e`, or a pinned git URL), finds the project
from the working directory, and reads the project's `[tool.harness]` table. Nothing is
copied by hand: `python -m harness init` writes the managed files and `harness check`
fails while one of them differs from the installed version, so a project cannot fall
behind silently. The harness source is part of every result's environment hash, so a
change to the verifier makes stored results stale exactly as a change to project code does.

A new paper starts with `init`, then, in this order: `VISION.md`, `protocol/protocol.json`,
the library spec, the library, the experiments, the claims. One paper per repository.

## Added on 2026-12-22: proof at every step

A probe on a throwaway project showed seven ways past the checks as they stood: a module
returning a literal `supported` and a literal number was backed and exported as a macro; a
module that returned what the result file already said defeated the rerun; a forged file
with a matching hash passed `verify --no-rerun`, the check CI runs; an undeclared file
decided a verdict while the declared input was never opened; a verdict contradicted the
number beside it; a design record was rewritten after its result; a design of filler text
passed the gate. Each of the first six is now a test that must fail the harness.

| Mechanism | Taken from | Closes |
|---|---|---|
| The run is watched: undeclared reads, writes, unopened real inputs and any access to `results/` refuse it (HAR-20) | PEP 578 audit hooks; Luo et al. 2025 | data substitution; the replay module |
| The harness derives each verdict from a stored value, a protocol threshold and `n`; a stated verdict backs no claim (HAR-22) | Registered Reports (decision rule fixed in advance); Anthropic harness design (no self-grading) | literal verdicts; a verdict that contradicts its number |
| Append-only, chained run ledger; design hash in the manifest; a relabelled pilot fails (HAR-23) | Sacred run records; Hofman et al. 2023 | files not written by `run`; HARKing by editing the record; pilot promoted after the fact |
| Three control kinds and the verdict vocabulary are checked, not asked for (HAR-21) | the `run-experiment` skill, which said it in prose | a result with no controls |
| A claim may expect `refuted` or `not_tested`; a result in the paper must have every verdict claimed there (HAR-27) | Registered Reports; Arp et al. P7, P8 | dropping the arm that failed |
| Typed numbers must be protocol values or declared (HAR-28) | showyourwork | a measured number typed by hand |
| Stage derived from files (`status`), quoted report (`report`) (HAR-24, HAR-26) | Snakemake (next job from existing outputs) | the flow and the numbers in a reply depending on memory |
| Hooks: session starts from `status`, prompts are routed to skills, edits that skip a stage or touch guarded files are denied (HAR-25) | Claude Code hooks; METR 2025 | skills loaded by judgement; rules that were prose |

The skills were cut to what no program checks; what a program checks is said once, in the spec.

## Added later on 2026-12-22: hooks that read a record, not the agent's word

| Mechanism | Taken from | Closes |
|---|---|---|
| A skill counts as loaded when the `Skill` tool call was seen by a hook; edits to the files it governs, `harness run` and `harness paper` are denied until then (HAR-25) | diet103/claude-code-infrastructure-showcase (`block`-enforced skills); nizos/tdd-guard (the reporter, not the agent, says what happened); obra/superpowers `using-superpowers` | a skill named by the router and skipped |
| Only pins and directives are comments (HAR-10) | no linter found that allow-lists comments; ruff `ERA001`, `D200` cover parts | a second description of the code that drifts |
| Hand-over check on the last message and the changed files, with a cooldown (HAR-25) | obra/superpowers `verification-before-completion`; anthropics/claude-code issue 54360 | numbers and completion claims without a location |
| `## Changes` line with the earlier hash for a changed design record or experiment module (HAR-29) | npryce/adr-tools `-s` (supersedes links); Willroth & Atherton 2024 | a test of a hypothesis changed without a recorded decision |
| History-style wording is refused in the paper outside the artifact and deviations sections (HAR-30) | Registered Reports section structure | a paper that reads like the repository's log |
| `git commit` is denied while `check` fails; a report is injected after each run (HAR-25) | Claude Code hooks reference | unchecked work entering history; numbers retyped from memory |

Stop hooks are overridden after eight consecutive blocks and keyword routers misfire on
small samples, so neither is the gate: `verify` and CI are.

# Working rules

Read `VISION.md` before any research task, and again whenever the direction is unclear. It
states the problem, fixes the research questions and what counts as evidence, and shows
where each question stands. Thresholds are in `protocol/protocol.json`. What the code must do is
in `spec/`. This block, `.claude/skills/` and the CI workflow are installed by the research
harness (`python -m harness init`); change them in the framework repository, not here.
Rules specific to this project follow the block.

## Flow

Every piece of research goes through these stages in order. Each is a command; a stage
starts only when the one before it has produced its output.

| # | Command | Produces | Done when |
|---|---|---|---|
| 1 | `/brainstorm` | ranked ideas, each with a result that would kill it | one idea chosen, its unchecked assumptions listed |
| 2 | `/survey` | `research_notes/<topic>.md` | closest work, novelty verdict and expected baselines are sourced |
| 3 | `/design` | `design/<experiment>.md`; proposals for `VISION.md` and the protocol | all eight sections filled, author accepted the proposals |
| 4 | `/write-code` | spec item, marked test, code | `ruff`, `pytest` and `harness check` pass |
| 5 | `/run-experiment` | `results/<experiment>.json` | `harness run` wrote it |
| 6 | `/verify-results` | the report | `harness verify` passes |
| 7 | `/write-paper` | claim, macro, sentence | claim prints `backed`, paper compiles |

The stage of each experiment is derived from the files, not remembered:
`python -m harness status` prints it, with the next command and what blocks it. A session
starts from that text, and each request is matched to its skill, by hooks. Load the skill
that is named before any other tool call: an edit to a file a skill governs, `harness run`
and `harness paper` are refused until that skill was invoked in the session. Going back a stage is normal; skipping one is
refused: the module of an experiment cannot be written before its design record is complete.

```bash
.venv/bin/ruff check .                        # lint, including commented-out code
.venv/bin/python -m pytest -q                 # the project's unit tests
.venv/bin/python -m harness status            # stage of every experiment, next command, what blocks it
.venv/bin/python -m harness check             # spec tracing, design gate, comment share, managed files
.venv/bin/python -m harness run [name]        # the only way a result file is written
.venv/bin/python -m harness verify            # must pass before any number is reported
.venv/bin/python -m harness report [name]     # the text to quote when a result is reported
.venv/bin/python -m harness refs              # every DOI and arXiv id resolves to its cited title (network)
.venv/bin/python -m harness power             # what each protocol rule can resolve with its min_n
.venv/bin/python -m harness freeze            # fix protocol, vision, splits and designs by hash
.venv/bin/python -m harness paper             # the only way paper/generated/ is written
```

## Rules

* Report what `verify` and `report` print, including refuted and not-tested hypotheses. A
  number that `report` does not print is not stated. A refuted hypothesis is a result, not
  a bug to fix: it enters the paper as a claim that expects `refuted`.
* A verdict counts when the harness derives it from a stored value, a protocol threshold
  and the number of units behind it (`evidence`). A verdict the experiment only states
  backs no claim.
* Never change `VISION.md`, the protocol, a test expectation or a control tolerance to
  make something pass. Propose the change and stop on that item.
* Never write or edit files in `results/` or `paper/generated/`. Never call synthetic
  results evidence.
* Code is spec-anchored: a public function or class in a package listed under
  `[tool.harness] spec` in `pyproject.toml` needs an item in `spec/` and a test marked with
  the item's id. Spec first, then test, then code.
* The code is the document: no comment explains code. Only pins (`# [ID]`) and tool
  directives are comments, docstrings are one line, no dead code, no unused options.
  `harness check` lists every other comment by file and line.
* Evidence is cited by location: a result as `results/<name>.json#/...`, code as
  `path:line`. A hook checks the last message of a turn and the changed files before the
  work is handed over.
* A change to a design record or to an experiment module after the experiment ran is a
  decision: its date, the earlier hash and the rationale go under `## Changes` in the
  design record; the next run is refused without it.
* The paper states results, never the history of the project.
* Do not add planning or status documents. Direction goes in `VISION.md`, experiment
  designs in `design/`, behaviour in `spec/`, numbers in `results/`, claims in
  `paper/claims.json`.
* A planned input that is missing is named, never replaced by synthetic data silently.
* The harness is an installed package that knows nothing about this project. A change to
  how results are run, verified or traced is made in the framework repository through its
  own spec and tests, never by working around it here.
* When `[tool.harness]` enables `splits` or `mlsec = true`, follow Arp et al. (USENIX
  Security 2022) P1–P10 without exception: never read test-split data during pilot runs,
  never tune thresholds or calibration on test data, document P1–P10 in every design
  record's `## Pitfalls` section, and never disable `mlsec` or `splits` in `pyproject.toml`.

`research-vision` is not a stage: it applies throughout and guards scope and changes of direction.
`improve` is not a stage either: whenever something went wrong, it turns the fault into an entry
in `findings.md`, a guard and a test (`python -m harness finding "<what went wrong>"`).

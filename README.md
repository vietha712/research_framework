# Research harness

A staged research flow for one author working with AI agents, enforced by programs
instead of prose: brainstorm, survey, design, write code, run, verify, write the paper.
The package is installed once and used by any number of research projects; a project
holds its own vision, protocol, library, experiments, results and paper.

| Path | Content |
|---|---|
| `harness/runner.py` | runs experiments, verifies stored results, exports paper numbers |
| `harness/trace.py` | traces spec items to code and tests, checks design records and comment share |
| `harness/project.py` | installs the managed files into a project and reports a project's problems |
| `harness/observe.py` | records the files an experiment opens and refuses the ones it must not |
| `harness/flow.py` | derives the stage of every experiment from the files; prints a result as it must be quoted |
| `harness/hooks.py` | answers Claude Code hooks: status at session start, prompt-to-skill router, edit and shell guards |
| `harness/vision.py` | checks the vision file: sections, question status and evidence, change-log class and timing |
| `harness/templates/` | what `init` installs and keeps current: skills, working rules, permission rules, CI workflow |
| `harness/seed/` | what `init` writes once and the project then owns: the `VISION.md` skeleton |
| `spec/harness.md` | what the harness guarantees, one testable item each |
| `docs/design.md` | why it is built this way and where each mechanism comes from |

## Use in a project

```bash
python -m pip install -e /path/to/research-framework     # or a pinned git URL
cd my-paper
python -m harness init      # skills, CLAUDE.md block, .claude/settings.json, CI workflow
python -m harness check     # spec tracing, design gate, comment share, managed files
python -m harness run       # writes results/<experiment>.json
python -m harness verify    # every check on stored results and claims
python -m harness paper     # writes paper/generated/numbers.tex
python -m harness status    # stage of every experiment, next command, what blocks it
python -m harness report    # each result as text to quote
```

The project needs a `pyproject.toml` with

```toml
[tool.harness]
code = ["mylib", "experiments"]   # hashed into every result; held to the comment limit
spec = ["mylib"]                  # public symbols need an item in spec/
vision = "VISION.md"              # optional: check the vision structure (spec item HAR-16)

[tool.pytest.ini_options]
addopts = "--strict-markers"
markers = ["spec(*ids): spec items the test checks"]
```

and this layout: `VISION.md`, `protocol/protocol.json`, `spec/`, `design/`, `experiments/`,
`tests/`, `results/`, `paper/claims.json`, `requirements.txt`. The CI workflow installs the
harness from the repository variable `HARNESS_SOURCE`.

Run `python -m harness init` again after updating the framework; `check` fails while a
managed file is behind.

# Working rules

This repository is the research framework: an installed Python package (`harness/`) and
the files it installs into a research project (`harness/templates/`). It holds no research
of its own. What it guarantees is in `spec/harness.md`; why it is built this way and what
each mechanism was borrowed from is in `docs/design.md`.

```bash
.venv/bin/ruff check .
.venv/bin/python -m pytest -q        # behaviour, tamper tests and the trace of this repository itself
```

* Spec first, then a test marked with the item's id, then code. A public function or
  class in `harness/` without a spec item fails the tests.
* Nothing here names a project, a metric or a hypothesis. Wording that belongs to one
  paper goes in that project's `CLAUDE.md`, below the managed block.
* A change to `harness/templates/` reaches a project only when `python -m harness init` is
  run there; until then its `harness check` fails and says so.
* A change to anything under `harness/` makes every stored result in every project stale,
  on purpose: the harness source is part of the environment hash.
* Code: one-line docstrings, no comments that restate the code or the spec, no dead code,
  no unused options.

---
name: verify-results
description: Check stored results and report them without overstating. Use before stating any number, verdict or finding from this repo in a reply, a commit message, the paper or `paper/claims.json`; after any change to code or the protocol; when asked whether a result is real, current or reproducible; and before a gate decision.
---

# Verify and report results

```bash
python -m pytest -q && python -m harness check
python -m harness verify            # every check, with the rerun
python -m harness report [name]     # the text to quote
```

* Quote `report`. A number that is not in its output is not stated.
* Lead with refuted and not-tested verdicts.
* A failing check is fixed by a rerun or reported. Never edit a result, loosen a tolerance
  or remove a check. A failing control means the metric or the data path is wrong: find
  that before reading any other number.
* Synthetic and pilot results are reported with the `Not evidence` line `report` prints.
* A real, confirmatory result that passes is a trigger for the vision (`research-vision`).

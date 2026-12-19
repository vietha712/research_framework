---
name: write-paper
description: Write or edit paper text in this repo so that every result it states is backed by a stored, verified result. Use when drafting or revising any section, table, figure caption or abstract under `paper/`, adding or changing an entry in `paper/claims.json`, putting a number into LaTeX, or preparing a submission or artifact, even if the request is only about wording.
---

# Write the paper from verified results

No number is typed into the paper. A sentence that states a result exists as a claim, the
claim points at a verdict and at numbers inside a result file, and the harness turns the
numbers of backed claims into LaTeX macros. An unbacked number has no macro, so the paper
does not compile with it.

## Steps

1. Add the claim to `paper/claims.json`:

   ```json
   {"id": "C4", "text": "the sentence as it will appear",
    "result": "e1_effect", "verdict": ["H1"], "needs_data": "real", "in_paper": false,
    "numbers": {"effectSize": ["effect", "size"]}}
   ```

   `verdict` and each number are paths into the result payload. Macro names are letters only.
2. Run `.venv/bin/python -m harness verify`. The claim line prints `backed` or the reason
   it is not.
3. Only for a backed claim: set `in_paper` to true, run `.venv/bin/python -m harness paper`,
   and use the macro in the text: `\num{\effectSize}` with `siunitx` doing the
   rounding. `main.tex` inputs `generated/numbers.tex`.
4. Run `verify` again before committing. It fails if the macro file is out of date.

## Rules

* A refuted or not-tested verdict changes the sentence, never the claim's verdict path,
  the threshold or the data kind.
* Synthetic results back no claim. Write "to be measured" rather than a placeholder number.
* A number that is not a result (a count of datasets, a year, a parameter from the
  protocol) may be typed; anything measured may not.
* Every rate appears with its chance level and the number of units behind it.
* Every `refs.bib` entry must resolve to a real publication. Check each new entry against
  its DOI or arXiv id before citing it; do not write a reference from memory.
* Figures and tables follow the same rule as numbers once they exist: generated from
  `results/` by code under `experiments/`, never drawn from typed values.

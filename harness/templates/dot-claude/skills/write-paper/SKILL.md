---
name: write-paper
description: Write or edit paper text in this repo so that every result it states is backed by a stored, verified result. Use when drafting or revising any section, table, figure caption or abstract under `paper/`, adding or changing an entry in `paper/claims.json`, putting a number into LaTeX, or preparing a submission or artifact, even if the request is only about wording.
---

# Write the paper from verified results

This skill governs what may be stated. How it is written is the job of the prose skills
the project names under `paper_skills` in `[tool.harness]`; the edit hook refuses a paper
file until each of them was invoked in the session.

1. Add the claim to `paper/claims.json`:

   ```json
   {"id": "C4", "text": "the sentence", "result": "e1_effect", "verdict": ["H1"],
    "expects": "supported", "needs_data": "real", "in_paper": false,
    "numbers": {"effectSize": ["effect", "size"]}}
   ```
   `expects` is the verdict the sentence reports: a refuted or not-tested hypothesis is
   a claim too, with `"expects": "refuted"` or `"not_tested"`.
2. `python -m harness verify` prints `backed` or why not.
3. For a backed claim: `in_paper` true, `python -m harness paper`, then `\num{\effectSize}`.
4. `verify` again. It fails when the macro file is stale, when a result in the paper has
   a verdict no claim in the paper reports, and on a typed number that is neither a
   protocol value nor declared with its reason in `paper/typed.json`.

* A verdict that came out otherwise changes the sentence and `expects`, never the
  threshold, the verdict path or the data kind.
* No backed claim: write "to be measured".
* The paper states results, not how the project got there: no dates, commits, repository
  paths, "originally", "amended", "rerun", "pilot run" or mention of the harness outside
  an artifact, reproducibility or deviations section. `verify` lists each such line.
* Every rate with its chance level and `n`. Every `refs.bib` entry resolves to a DOI or
  arXiv id that was checked.
* Figures and tables are generated from `results/` by code.

---
name: survey
description: Stage 2 of the research flow. Research the literature and public artifacts for an idea before it is designed or coded, to establish the closest prior work, the exact difference, and the baselines, datasets and metrics a reviewer will expect. Use when the user asks to research, survey, check novelty, find related work, find datasets or baselines, verify a citation or a claim about a paper, or after `/brainstorm` picks an idea.
---

# Survey

The output is a note in `research_notes/<topic>.md` that the design stage can rely on.
No code is written in this stage.

## Steps

1. **Questions first.** Write the three to six questions the survey must answer, taken
   from the brainstorm hand-over: has this been done, what is the closest work, which
   baseline, dataset and metric are standard, what are the known pitfalls.
2. **Search widely, then read narrowly.** Use the scholarly search tools and the web;
   include venues of the last three years, preprints, and public repositories and
   datasets. Run independent searches in parallel. Read the primary source of anything
   that will be cited; an abstract is enough only to discard a paper.
3. **Record each source** in the note with: full reference and link, what it does in one
   line, what it does not do that the idea needs, and a status:

   | Status | Meaning |
   |---|---|
   | read | the claim was checked in the paper, the code or the data itself |
   | abstract | only the abstract or a summary was read |
   | unverified | found in a secondary source or remembered; not checked |

4. **Answer the questions.** End the note with:
   * **Closest work**: three to five items, and for each the exact difference to the idea.
   * **Novelty verdict**: new, incremental, or already done, with the evidence.
   * **What a reviewer will expect**: baselines, datasets, metrics, controls.
   * **Reusable artifacts**: code and data with licence and link.
   * **Open**: what could not be found or accessed.
   * **Gap record**, one per gap the idea rests on: the claim in one line; what was
     searched (databases, search strings, date); the start set and whether backward and
     forward citations were followed; borderline papers and why each does not close the
     gap; the verdict `confirmed as of <date>`, `narrowed` or `closed`; and what would
     trigger a re-check (a venue's next proceedings, a named preprint).
5. **Hand over to the vision.** Propose the link from Limit of current practice in
   `VISION.md` to this note with its date, and say whether any research question must
   narrow or drop (`research-vision`). A gap that is not linked from the vision is not
   confirmed for this project.

## Rules

* Never write a reference from memory. A reference that cannot be resolved to a DOI,
  arXiv id or URL does not go in the note.
* "Nobody has done X" is a claim about a search. State what was searched and when.
* Report work that weakens or pre-empts the idea first, not last.
* If the verdict is "already done", say so and stop; do not reshape the idea silently to
  save it. Reshaping is a new `/brainstorm`.
* Existing surveys are in `research_notes/` and wherever the project rules in `CLAUDE.md`
  say. Extend them; do not repeat them.

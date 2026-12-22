---
name: survey
description: Stage 2 of the research flow. Research the literature and public artifacts for an idea before it is designed or coded, to establish the closest prior work, the exact difference, and the baselines, datasets and metrics a reviewer will expect. Use when the user asks to research, survey, check novelty, find related work, find datasets or baselines, verify a citation or a claim about a paper, or after `/brainstorm` picks an idea.
---

# Survey

Output: `research_notes/<topic>.md`. No code.

1. Write the three to six questions the note must answer.
2. Search widely, in parallel; read the primary source of anything that will be cited.
3. Record each source: reference with DOI, arXiv id or URL; what it does; what it does not
   do that the idea needs; status `read`, `abstract` or `unverified`.
4. End the note with: closest work and the exact difference; novelty verdict (new,
   incremental, already done); what a reviewer will expect; reusable artifacts with licence;
   what stayed open; and per gap a record of what was searched, when, the borderline
   papers, the verdict and what triggers a re-check.
5. Propose the link from `VISION.md` to the note (`research-vision`).

* No reference from memory: one that does not resolve does not go in the note.
  `python -m harness refs` asks Crossref and arXiv for every DOI and arXiv id in the notes
  and in `paper/refs.bib`, and compares the registered title with the cited one.
* "Nobody has done X" is a statement about a search: say what was searched and when.
* Work that pre-empts the idea is reported first. "Already done" ends the stage.

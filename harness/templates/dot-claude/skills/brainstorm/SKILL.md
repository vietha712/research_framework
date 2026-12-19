---
name: brainstorm
description: Stage 1 of the research flow. Generate and stress-test research ideas, questions, hypotheses or experiment ideas before anything is surveyed, designed or coded. Use when the user wants to brainstorm, explore a new direction, find a follow-up paper, decide what to work on next, react to a surprising or refuted result, or says "what if", "could we", "idea", even if they also ask for code in the same message.
---

# Brainstorm

The aim is a short list of ideas that survive attack, not a long list. Nothing is written
to the repository and no code is written in this stage.

## Steps

1. **Frame.** State the trigger in one sentence: a gap, a surprising result, a new dataset,
   a reviewer objection. Read `VISION.md` so the ideas are placed relative to the current
   thesis and scope.
2. **Diverge.** Give five to eight candidates that differ in kind, not in wording: a new
   question, a mechanism, a negative result, a measurement nobody made, a baseline nobody
   ran, a replication on new data. Include at least one that would be embarrassing for
   the current thesis if true.
3. **Attack each one** with the same eight questions:

   | | Question |
   |---|---|
   | 1 | What exactly is claimed, in one sentence without jargon? |
   | 2 | How is it done today, and by whom (closest work, if known)? |
   | 3 | What is new, and why would it work? |
   | 4 | Who changes what they do if it is true? |
   | 5 | What result would show it is false? |
   | 6 | What data, ground truth and compute does it need, and do we have them (the project rules in `CLAUDE.md` say where missing inputs are listed)? |
   | 7 | What is the smallest experiment that could kill it, and how long would it take? |
   | 8 | What would a hostile reviewer say first? |

   An idea with no answer to 5 is not a research idea yet. Say so.
4. **Converge.** Rank by (value if true) × (chance it survives) ÷ (time to the killing
   experiment). Recommend one or two and say plainly which ones to drop and why.
5. **Hand over.** For each survivor list what is assumed but unchecked about prior work.
   That list is the input to `/survey`.

## Rules

* Label every statement about the literature made here as unverified. Verification is
  the next stage, and an idea that rests on "nobody has done this" is not accepted until
  `/survey` has looked.
* An idea outside the scope in `VISION.md` is allowed here but is marked as a change of
  direction, which the author decides (`research-vision`).
* Do not soften the attack to be agreeable. The cheapest time to lose an idea is now.

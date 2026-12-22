"""Check prose against rules taken from Simplified Technical English and formal academic usage."""
from __future__ import annotations

import re

MAX_WORDS = 25
CONTRACTION = re.compile(r"\b\w+(n't|'re|'ve|'ll|'d|'m)\b|\b(it|that|there|what|let|here)'s\b", re.I)
INFORMAL = re.compile(
    r"\b(a lot|lots of|kind of|sort of|pretty much|basically|obviously|of course|really|very|huge|tons of|stuff"
    r"|things?|nice|awesome|crazy|gonna|wanna|ok|okay|etc)\b", re.I)
NOT_PROSE = re.compile(r"^\s*([|#%>\\]|```|-{3,}|\w+:\s*$)")
MARKUP = re.compile(r"\$[^$]*\$|`[^`]*`|\\\w+\*?(\[[^\]]*\])?|[{}~]|\[[^\]]*\]\([^)]*\)")


def problems(text: str) -> list:
    """`line: finding` for each sentence over 25 words, each contraction and each informal word in `text`."""
    out, sentence, start, fenced = [], [], 0, False
    for number, line in enumerate([*text.splitlines(), ""], 1):
        fenced ^= line.lstrip().startswith("```")
        prose = "" if fenced or NOT_PROSE.match(line) else MARKUP.sub(" ", line)
        out += [f"{number}: contraction {found[0]!r}" for found in CONTRACTION.finditer(prose)]
        out += [f"{number}: informal wording {found[0]!r}" for found in INFORMAL.finditer(prose)]
        for part in re.split(r"(?<=[.!?:;])\s+", prose) if prose.strip() else [None]:
            words = re.findall(r"[A-Za-z0-9][\w'/-]*", part or "")
            start = start or (number if words else 0)
            sentence += words
            if part is None or re.search(r"[.!?:;]\s*$", part):
                if len(sentence) > MAX_WORDS:
                    out.append(f"{start}: sentence of {len(sentence)} words, the limit is {MAX_WORDS}")
                sentence, start = [], 0
    return sorted(out, key=lambda finding: int(finding.split(":")[0]))

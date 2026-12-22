"""Check that every reference carries an identifier, and that the identifier resolves to the work it is cited as."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>{}|\\^`\]\)]+[^\s\"<>{}|\\^`\]\).,;]")
ARXIV = re.compile(r"arxiv(?:\.org/abs/|:\s*)(\d{4}\.\d{4,5})", re.I)
ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,(.*?)\n\}", re.S)
FIELD = re.compile(r"(\w+)\s*=\s*(?:\{(.*?)\}|\"(.*?)\")\s*,?\s*$", re.S | re.M)
MIN_OVERLAP = 0.6
URL_TAIL = re.compile(r"(v\d+)?(\.full)?(\.pdf)?$|/(text|full|pdf|abstract)$")
AGENT = {"User-Agent": "research-harness-reference-check"}


def entries(bib: str) -> dict:
    """The fields of every entry of a BibTeX text, by citation key, field names in lower case."""
    return {key: {name.lower(): (braced or quoted).strip() for name, braced, quoted in FIELD.findall(body)}
            for kind, key, body in ENTRY.findall(bib) if kind.lower() not in ("comment", "string", "preamble")}


def problems(root: Path) -> list:
    """Bibliography entries of the paper that carry no DOI, arXiv id or URL."""
    bib = root / "paper/refs.bib"
    found = entries(bib.read_text()) if bib.exists() else {}
    return [f"paper/refs.bib: {key} has no doi, eprint or url" for key, fields in found.items()
            if not (fields.get("doi") or fields.get("eprint") or fields.get("url"))]


def overlap(first: str, second: str) -> float:
    """Shared words of two titles over all their words, case and punctuation ignored."""
    a, b = (set(re.findall(r"[a-z0-9]+", text.lower())) for text in (first, second))
    return len(a & b) / len(a | b) if a | b else 0.0


def _fetch(url: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=20) as answer:
        return answer.read().decode()


def _found(url: str, fetch) -> str | None:
    try:
        return fetch(url)
    except urllib.error.HTTPError as problem:
        if problem.code == 404:
            return None
        raise


def doi_title(doi: str, fetch=_fetch) -> str | None:
    """The title registered for a DOI, empty when its registry gives none, or None when the DOI does not exist."""
    for candidate in dict.fromkeys((doi, URL_TAIL.sub("", doi))):
        handle = _found("https://doi.org/api/handles/" + urllib.parse.quote(candidate), fetch)
        if handle and json.loads(handle).get("responseCode") == 1:
            record = _found("https://api.crossref.org/works/" + urllib.parse.quote(candidate), fetch)
            message = json.loads(record)["message"] if record else {}
            return " ".join([*message.get("title", [])[:1], *message.get("subtitle", [])[:1]])
    return None


def arxiv_titles(identifiers, fetch=_fetch) -> dict:
    """The title arXiv holds for each of the identifiers it knows, asked in one request."""
    if not identifiers:
        return {}
    feed = fetch("https://export.arxiv.org/api/query?max_results=200&id_list=" + ",".join(sorted(identifiers)))
    found = re.findall(r"<entry>.*?<id>[^<]*/abs/(\d{4}\.\d{4,5})[^<]*</id>.*?<title>(.*?)</title>", feed, re.S)
    return {identifier: " ".join(title.split()) for identifier, title in found}


def online_problems(root: Path, fetch=_fetch) -> list:
    """Identifiers in the bibliography and the survey notes that do not resolve, or resolve to another title."""
    bib = root / "paper/refs.bib"
    cited = [(f"paper/refs.bib: {key}", fields.get("doi") or "arXiv:" + fields.get("eprint", ""), fields.get("title"))
             for key, fields in (entries(bib.read_text()) if bib.exists() else {}).items()]
    for note in sorted((root / "research_notes").rglob("*.md")):
        text = note.read_text()
        cited += [(str(note.relative_to(root)), identifier, None) for identifier in sorted(set(DOI.findall(text)))]
        cited += [(str(note.relative_to(root)), "arXiv:" + i, None) for i in sorted(set(ARXIV.findall(text)))]
    wanted = {identifier[6:] for _, identifier, _ in cited if ARXIV.fullmatch(identifier)}
    try:
        preprints = arxiv_titles(wanted, fetch)
    except OSError as problem:
        preprints = None
        out = [f"arXiv could not be asked ({problem}); {len(wanted)} identifiers are unchecked"]
    else:
        out = []
    for where, identifier, title in cited:
        if identifier.startswith("10."):
            try:
                registered = doi_title(identifier, fetch)
            except OSError as problem:
                out.append(f"{where}: {identifier} could not be checked ({problem})")
                continue
        elif ARXIV.fullmatch(identifier) and preprints is not None:
            registered = preprints.get(identifier[6:])
        else:
            continue
        if registered is None:
            out.append(f"{where}: {identifier} does not resolve")
        elif title and registered and overlap(registered, title) < MIN_OVERLAP:
            out.append(f"{where}: {identifier} is registered as \"{registered}\", not as the cited title")
    return out

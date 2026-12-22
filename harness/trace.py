"""Trace spec items to the code they govern and the tests that check them."""
from __future__ import annotations

import ast
import io
import re
import tokenize
from pathlib import Path

HEADING = re.compile(r"^## ([A-Z]+-\d+) .*$", re.M)
SYMBOL = re.compile(r"`([\w.]+)`")
DESIGN_SECTIONS = ("Question", "Prediction", "Design", "Data", "Controls", "Analysis", "Threats", "Outcomes")


def items(spec_dir: Path) -> list:
    """(id, has_source, symbols) for every `## ID title` section of every spec file."""
    found = []
    for path in sorted(spec_dir.glob("*.md")):
        parts = HEADING.split(path.read_text())
        for ident, body in zip(parts[1::2], parts[2::2], strict=True):
            code = " ".join(re.findall(r"^Code: (.+)$", body, re.M))
            found.append((ident, bool(re.search(r"^Source: \S", body, re.M)), SYMBOL.findall(code)))
    return found


def public_symbols(root: Path, packages) -> set:
    """Dotted names of the top-level functions and classes that do not start with an underscore."""
    names = set()
    for package in packages:
        for path in (root / package).rglob("*.py"):
            module = ".".join(path.relative_to(root).with_suffix("").parts).removesuffix(".__init__")
            names |= {f"{module}.{node.name}" for node in ast.parse(path.read_text()).body
                      if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_")}
    return names


def marks(tests_dir: Path) -> dict:
    """Spec ids named by `pytest.mark.spec(...)` on each test function."""
    found = {}
    for path in sorted(tests_dir.glob("test_*.py")):
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                found[f"{path.name}::{node.name}"] = [
                    arg.value for dec in node.decorator_list
                    if isinstance(dec, ast.Call) and getattr(dec.func, "attr", "") == "spec" for arg in dec.args]
    return found


def hollow_tests(tests_dir: Path) -> list:
    """Test functions that assert nothing: no `assert` statement and no `raises` block."""
    out = []
    for path in sorted(tests_dir.glob("test_*.py")):
        for node in ast.parse(path.read_text()).body:
            checks = [n for n in ast.walk(node) if isinstance(n, ast.Assert)
                      or isinstance(n, ast.Attribute) and n.attr == "raises"]
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_") and not checks:
                out.append(f"{path.name}::{node.name}: asserts nothing")
    return out


def harness_imports(root: Path, directories) -> list:
    """`path:line` of every import of the harness from project code, which could switch its checks off."""
    out = []
    for path in sorted(p for d in directories for p in (root / d).rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            if any(n.split(".")[0] == "harness" for n in names):
                out.append(f"{path.relative_to(root)}:{node.lineno}: project code imports the harness")
    return out


def problems(root: Path, packages) -> list:
    """Every broken link between `spec/`, the public code of `packages` and `tests/`."""
    spec, tests = items(root / "spec"), marks(root / "tests")
    ids = [ident for ident, _, _ in spec]
    public = public_symbols(root, packages)
    claimed = {s for _, _, symbols in spec for s in symbols}
    tested = {ident for found in tests.values() for ident in found}
    out = [f"{i}: duplicate id" for i in sorted(set(ids)) if ids.count(i) > 1]
    out += [f"{i}: no Source" for i, source, _ in spec if not source]
    out += [f"{i}: no Code" for i, _, symbols in spec if not symbols]
    out += [f"{i}: {s} is not a public symbol" for i, _, symbols in spec for s in symbols if s not in public]
    out += [f"{s}: in no spec item" for s in sorted(public - claimed)]
    out += [f"{i}: no test" for i in ids if i not in tested]
    out += [f"{t}: unknown spec id {i}" for t, found in tests.items() for i in found if i not in ids]
    out += [f"{t}: no spec mark" for t, found in tests.items() if not found]
    return out + hollow_tests(root / "tests")


def _record_problems(root: Path, stem: str, hypotheses) -> list:
    record = root / "design" / f"{stem}.md"
    parts = re.split(r"^## (.+)$", record.read_text() if record.exists() else "", flags=re.M)
    sections = dict(zip(parts[1::2], parts[2::2], strict=True))
    out = [f"{stem}: design has no {s}" for s in DESIGN_SECTIONS if not sections.get(s, "").strip()]
    if not set(re.findall(r"\w+", sections.get("Question", ""))) & set(hypotheses):
        out.append(f"{stem}: Question names no protocol hypothesis")
    return out


def design_problems(root: Path, hypotheses) -> list:
    """Every experiment whose record in `design/` is missing a section or names no protocol hypothesis."""
    return [problem for path in sorted((root / "experiments").glob("[!_]*.py"))
            for problem in _record_problems(root, path.stem, hypotheses)]


PIN = re.compile(r"#\s*(\[[\w.:-]+\]\s*)+|#\s*(noqa|type:|pragma)\b.*")


def comment_problems(text: str) -> list:
    """`line: text` for every comment that is not a pin or a directive and every docstring over one line."""
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.COMMENT and not PIN.fullmatch(tok.string):
            out.append(f"{tok.start[0]}: comment explains the code: {tok.string[:60]}")
        is_doc = tok.type == tokenize.STRING and tok.line.lstrip().startswith(('"""', "'''"))
        if is_doc and tok.end[0] > tok.start[0]:
            out.append(f"{tok.start[0]}: docstring longer than one line")
    return out


def protocol_links(root: Path, proto: dict) -> list:
    """`file:line` of every back-quoted protocol key in the vision file or a design record that the protocol lacks."""
    scopes = {**proto, **proto.get("hypotheses", {}), **proto.get("gates", {})}
    out = []
    for path in [root / "VISION.md", *sorted((root / "design").glob("*.md"))]:
        for number, line in enumerate(path.read_text().splitlines() if path.exists() else [], 1):
            for key in re.findall(r"`([A-Za-z]\w*(?:\.\w+)+)`", line):
                node = scopes.get(key.split(".")[0], key if key.split(".")[0] in scopes else None)
                for part in key.split(".")[1:]:
                    node = node.get(part, key) if isinstance(node, dict) else key
                if node == key and key.split(".")[0] in scopes:
                    out.append(f"{path.relative_to(root)}:{number}: `{key}` is not in the protocol")
    return out


def comment_share(text: str) -> float:
    """Lines carrying a comment or docstring, as a share of the non-blank lines."""
    code = [line for line in text.splitlines() if line.strip()]
    noted = set()
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        is_doc = tok.type == tokenize.STRING and tok.line.lstrip().startswith(('"""', "'''"))
        if tok.type == tokenize.COMMENT and tok.line.lstrip().startswith("#") or is_doc:
            noted.update(range(tok.start[0], tok.end[0] + 1))
    return len(noted) / len(code)

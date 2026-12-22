"""ML-security pitfall guards based on Arp et al. (USENIX Security 2022)."""
from __future__ import annotations

import json
import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path

ROLES = ("train", "val", "test")
PITFALLS = tuple(f"P{i}" for i in range(1, 11))
IMBALANCE_KEYS = ("chance_level", "pr_auc", "mcc", "tpr_at_fpr")
_ACTIVE_PATHS: set[Path] = set()
_HOOK_INSTALLED = False


def _folds(doc: dict) -> list[dict]:
    return doc["folds"] if "folds" in doc else [doc]


def _audit(event: str, args: tuple) -> None:
    if event != "open" or not _ACTIVE_PATHS or not args:
        return
    target = args[0]
    if isinstance(target, (str, bytes, os.PathLike)):
        resolved = Path(os.fsdecode(target)).resolve()
        if resolved in _ACTIVE_PATHS:
            raise PermissionError(f"pilot run blocked from opening test item: {target}")


def test_items(splits_path: Path) -> set[str]:
    """Every test item listed across all folds of a splits JSON file."""
    doc = json.loads(splits_path.read_text())
    return {item for fold in _folds(doc) for item in fold.get("test", ())}


def split_problems(root: Path, rel_path: str) -> list[str]:
    """Overlap and temporal-order violations in the project's split file."""
    path = root / rel_path
    if not path.is_file():
        return [f"{rel_path}: missing"]
    doc = json.loads(path.read_text())
    out, timestamps = [], doc.get("timestamps", {})
    for idx, fold in enumerate(_folds(doc)):
        missing = [r for r in ROLES if not isinstance(fold.get(r), list)]
        if missing:
            out.append(f"{rel_path}: fold {idx} missing roles {', '.join(missing)}")
            continue
        sets = {r: set(fold[r]) for r in ROLES}
        for i, a in enumerate(ROLES):
            for b in ROLES[i + 1:]:
                if sets[a] & sets[b]:
                    out.append(f"{rel_path}: fold {idx} {a}/{b} overlap: {sorted(sets[a] & sets[b])}")
        if timestamps:
            prior = [timestamps[x] for r in ("train", "val") for x in sets[r] if x in timestamps]
            later = [timestamps[x] for x in sets["test"] if x in timestamps]
            if prior and later and min(later) < max(prior):
                out.append(f"{rel_path}: fold {idx} temporal snooping (test earlier than train/val)")
    return out


@contextmanager
def pilot_guard(root: Path, blocked: set[str]):
    """Block runtime file opens of test-split items while a pilot experiment executes."""
    global _HOOK_INSTALLED
    if not _HOOK_INSTALLED:
        sys.addaudithook(_audit)
        _HOOK_INSTALLED = True
    prev = set(_ACTIVE_PATHS)
    _ACTIVE_PATHS.clear()
    _ACTIVE_PATHS.update((root / p).resolve() for p in blocked)
    try:
        yield
    finally:
        _ACTIVE_PATHS.clear()
        _ACTIVE_PATHS.update(prev)


def result_problems(manifest: dict, payload: dict) -> list[str]:
    """Arp et al. P1–P10 evidence violations on a real confirmatory result."""
    if manifest.get("data_kind") != "real" or manifest.get("run_kind") != "confirmatory":
        return []
    out = []
    if not manifest.get("splits_sha256"):
        out.append("missing splits_sha256 in manifest (P3)")
    if payload.get("calibration_split") not in ("val", "train_val"):
        out.append("calibration_split must be 'val' or 'train_val' (P3/P5)")
    sources = payload.get("dataset_sources")
    if not isinstance(sources, list) or not sources:
        out.append("dataset_sources must be a non-empty list (P1)")
    exc = payload.get("exclusions")
    if not isinstance(exc, dict) or exc.get("total", -1) < 0 or exc.get("excluded", -1) < 0 or (
        exc.get("excluded", 0) > 0 and not exc.get("reasons")
    ):
        out.append("exclusions must record total, excluded, and reasons when excluded > 0 (P1/P2)")
    kinds = {c.get("kind") for c in payload.get("controls", ()) if isinstance(c, dict)}
    if not {"min", "zero_mean"} <= kinds:
        out.append("controls must include both oracle ('min') and placebo ('zero_mean') checks (P4)")
    if not isinstance(payload.get("simple_baseline"), str) or not payload["simple_baseline"].strip():
        out.append("simple_baseline must name a baseline method (P6)")
    br = payload.get("base_rate")
    prev = br.get("prevalence") if isinstance(br, dict) else None
    far = br.get("false_alarm_rate") if isinstance(br, dict) else None
    valid_rate = (isinstance(prev, (int, float)) and 0 < prev <= 1) or (
        isinstance(far, (int, float)) and 0 < far < 1)
    n_units = br.get("n_units") if isinstance(br, dict) else None
    if not (isinstance(n_units, (int, float)) and n_units > 0) or not valid_rate:
        out.append("base_rate must declare n_units > 0 and prevalence or false_alarm_rate (P8)")
    if not any(payload.get(k) is not None for k in IMBALANCE_KEYS):
        out.append(f"must report at least one imbalance-aware measure from {', '.join(IMBALANCE_KEYS)} (P7)")
    val = payload.get("validity")
    if not isinstance(val, dict) or val.get("passed") is not True:
        out.append("validity must record passed=True (P9/P10)")
    tm = payload.get("threat_model")
    if not tm or (isinstance(tm, str) and not tm.strip()):
        out.append("threat_model must be declared (P10)")
    return out


def _record_pitfalls(root: Path, stem: str) -> list[str]:
    record = root / "design" / f"{stem}.md"
    parts = re.split(r"^## (.+)$", record.read_text() if record.exists() else "", flags=re.M)
    body = dict(zip(parts[1::2], parts[2::2], strict=True)).get("Pitfalls", "").strip()
    if not body:
        return [f"{stem}: design has no Pitfalls section"]
    return [f"{stem}: Pitfalls section misses {pid}" for pid in PITFALLS
            if not re.search(rf"\b{pid}\b\s*[:\-–]\s*\S", body)]


def pitfall_problems(root: Path) -> list[str]:
    """Missing Pitfalls sections or P1–P10 entries across experiment design records."""
    return [problem for path in sorted((root / "experiments").glob("[!_]*.py"))
            for problem in _record_pitfalls(root, path.stem)]

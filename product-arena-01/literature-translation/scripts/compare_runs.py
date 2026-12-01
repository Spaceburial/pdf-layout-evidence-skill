#!/usr/bin/env python3
"""Compare two actual translation results on identical case and source hashes.

Only deterministic run metrics are compared. Semantic accuracy requires separate
blind review; similarity to a baseline is not correctness evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

METRICS = [
    "segments_total", "segments_translated", "segments_pending", "segments_draft",
    "segments_untranslated", "source_blocks_expected", "source_blocks_assigned",
    "source_blocks_translated", "errors", "warnings",
]


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8-sig") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"result must be an object: {path}")
    return value


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_fingerprints(result: dict[str, Any]) -> list[dict[str, Any]]:
    sources = result.get("sources", [])
    if not isinstance(sources, list):
        return []
    fingerprints = []
    for item in sources:
        if isinstance(item, dict):
            fingerprints.append({"path": item.get("path") if isinstance(item.get("path"), str) else None, "sha256": item.get("sha256") if isinstance(item.get("sha256"), str) else None})
        else:
            fingerprints.append({"path": None, "sha256": None})
    return fingerprints


def metrics(result: dict[str, Any]) -> dict[str, Any]:
    summary = result.get("audit_summary", {})
    summary = summary if isinstance(summary, dict) else {}
    coverage = result.get("coverage", {})
    coverage = coverage if isinstance(coverage, dict) else {}
    values = {}
    for name in METRICS:
        value = summary.get(name)
        if value is None:
            value = coverage.get(name)
        values[name] = value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    for name in ("elapsed_seconds", "requests_used"):
        value = result.get(name)
        values[name] = value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    values["status"] = result.get("status") if isinstance(result.get("status"), str) else None
    return values


def compare(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    baseline_sources = source_fingerprints(baseline)
    candidate_sources = source_fingerprints(candidate)
    same_case = baseline.get("case_id") == candidate.get("case_id") and baseline.get("case_id") is not None
    same_sources = baseline_sources == candidate_sources and bool(baseline_sources) and all(isinstance(item.get("sha256"), str) and item.get("sha256") for item in baseline_sources)
    left = metrics(baseline)
    right = metrics(candidate)
    deltas = {name: (right[name] - left[name] if left[name] is not None and right[name] is not None else None) for name in METRICS + ["elapsed_seconds", "requests_used"]}
    improvements = []
    for name in ("segments_translated", "source_blocks_translated"):
        if deltas[name] is not None and deltas[name] > 0:
            improvements.append(name)
    for name in ("segments_pending", "segments_untranslated", "errors", "warnings"):
        if deltas[name] is not None and deltas[name] < 0:
            improvements.append(name)
    return {
        "schema_version": "literature-translation-comparison/v1",
        "case_id": candidate.get("case_id"),
        "fair_input_match": same_case and same_sources,
        "same_case_id": same_case,
        "same_source_hashes": same_sources,
        "baseline_sources": baseline_sources,
        "candidate_sources": candidate_sources,
        "baseline": left,
        "candidate": right,
        "deltas_candidate_minus_baseline": deltas,
        "deterministic_improvement_signals": improvements,
        "semantic_accuracy": None,
        "relative_quality_claim": "not established by deterministic comparison; requires blind semantic review",
        "missing_metrics": "null is missing, never zero",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        baseline = read_json(args.baseline)
        candidate = read_json(args.candidate)
        report = compare(baseline, candidate)
        report["inputs"] = {
            "baseline": {"path": str(args.baseline.resolve()), "sha256": file_sha256(args.baseline)},
            "candidate": {"path": str(args.candidate.resolve()), "sha256": file_sha256(args.candidate)},
        }
        atomic_json(args.output, report)
        print(json.dumps({"output": str(args.output), "fair_input_match": report["fair_input_match"], "deterministic_improvement_signals": report["deterministic_improvement_signals"]}, ensure_ascii=False))
        return 0 if report["fair_input_match"] else 2
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"comparison error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

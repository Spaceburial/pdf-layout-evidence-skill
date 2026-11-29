#!/usr/bin/env python3
"""Compute the explicit synthetic reading-order/table regression comparison."""

from itertools import combinations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKERS = ["L1", "L2", "L3", "R1", "R2", "R3"]


def ordered_markers(text: str) -> list[str]:
    return sorted(MARKERS, key=lambda marker: text.index(marker))


def pair_accuracy(actual: list[str]) -> float:
    expected = {marker: index for index, marker in enumerate(MARKERS)}
    concordant = sum(1 for left, right in combinations(actual, 2) if expected[left] < expected[right])
    return concordant / (len(MARKERS) * (len(MARKERS) - 1) / 2)


def main() -> None:
    baseline = (ROOT / "tests" / "work" / "regression-synthetic" / "plain.txt").read_text(encoding="utf-8")
    document = json.loads((ROOT / "tests" / "outputs" / "regression-synthetic" / "document.json").read_text(encoding="utf-8"))
    page = document["pages"][0]
    by_id = {block["id"]: block for block in page["blocks"]}
    skill_text = "\n".join(by_id[block_id]["text"] for block_id in page["reading_order"])
    baseline_order = ordered_markers(baseline)
    skill_order = ordered_markers(skill_text)
    expected_table = [["Sample", "Alpha", "Beta"], ["Group A"], ["S1", "1.0", "2.0"], ["S2", "3.0", "4.0"]]
    actual_table = [[cell["text"] for cell in row["cells"]] for row in document["table_candidates"][0]["rows"]]
    report = {
        "data_status": "synthetic; local regression only; not an official case or platform score",
        "input": "tests/fixtures/synthetic-two-column.pdf",
        "expected_order": MARKERS,
        "pdftotext_plain_order": baseline_order,
        "skill_order": skill_order,
        "pdftotext_plain_pair_accuracy": pair_accuracy(baseline_order),
        "skill_pair_accuracy": pair_accuracy(skill_order),
        "skill_table_exact_match": actual_table == expected_table,
        "expected_synthetic_table": expected_table,
        "actual_synthetic_table": actual_table,
        "scope": "One controlled two-column page; no generalization claim.",
    }
    target = ROOT / "tests" / "outputs" / "synthetic-benchmark.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

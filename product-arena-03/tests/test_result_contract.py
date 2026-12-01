#!/usr/bin/env python3
"""Synthetic result-contract tests; no official case schema or output is used."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "reference-citation-manager" / "scripts" / "result_contract.py"
RUNTIME = ROOT / "tests" / "runtime"
SPEC = importlib.util.spec_from_file_location("result_contract", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def case_data() -> dict:
    return {
        "case_id": "synthetic-contract",
        "output_contract": {
            "properties": {
                "manuscript": {"type": "string"},
                "details": {
                    "type": "object",
                    "required": ["citations"],
                    "properties": {"citations": {"type": "array", "items": {"type": "object"}}},
                },
                "count": {"type": "integer"},
            }
        },
    }


def result_data() -> dict:
    return {
        "case_id": "synthetic-contract",
        "status": "success",
        "manuscript": "synthetic-manuscript.txt",
        "details": {"citations": [{"occurrence_id": "p@1"}]},
        "count": 1,
        "sources": [{"path": "synthetic-manuscript.txt"}],
        "uncertainty": [],
        "change_records": [{"action": "synthetic test"}],
        "artifacts": ["synthetic-manuscript.txt"],
    }


def citation_audit(status: str = "pass") -> Path:
    path = RUNTIME / f"result-citation-{status}.json"
    path.write_text(json.dumps({"status": status}), encoding="utf-8")
    return path


class ResultContractTests(unittest.TestCase):
    def _validate(self, result: dict, audit_status: str) -> dict:
        case_path = RUNTIME / "result-case.json"
        result_path = RUNTIME / "result.json"
        case_path.write_text(json.dumps(case_data()), encoding="utf-8")
        result_path.write_text(json.dumps(result), encoding="utf-8")
        return MODULE.validate(case_path, result_path, RUNTIME, citation_audit(audit_status))

    def test_valid_result_and_artifact(self) -> None:
        report = self._validate(result_data(), "pass")
        self.assertEqual(report["status"], "valid")
        self.assertEqual(report["errors"], [])

    def test_case_id_and_top_level_type(self) -> None:
        result = result_data()
        result["case_id"] = "changed"
        result["count"] = True
        report = self._validate(result, "pass")
        self.assertTrue(any("case_id" in error for error in report["errors"]))
        self.assertTrue(any("count" in error for error in report["errors"]))

    def test_missing_contract_field_and_nested_required_field(self) -> None:
        result = result_data()
        del result["manuscript"]
        result["details"] = {}
        report = self._validate(result, "pass")
        self.assertTrue(any("manuscript" in error for error in report["errors"]))
        self.assertTrue(any("citations" in error for error in report["errors"]))

    def test_partial_retains_empty_field_with_explanation(self) -> None:
        result = result_data()
        result["status"] = "partial"
        result["manuscript"] = ""
        result["uncertainty"] = [{"type": "missing_material", "message": "synthetic limitation"}]
        report = self._validate(result, "pass_with_warnings")
        self.assertEqual(report["status"], "valid")
        self.assertTrue(report["warnings"])

    def test_success_rejects_nonempty_citation_errors(self) -> None:
        report = self._validate(result_data(), "fail")
        self.assertEqual(report["status"], "invalid")

    def test_artifact_must_exist_inside_output_root(self) -> None:
        result = result_data()
        result["artifacts"] = ["../outside.txt"]
        report = self._validate(result, "pass")
        self.assertTrue(any("outside output root" in error for error in report["errors"]))
        result["artifacts"] = ["missing.txt"]
        report = self._validate(result, "pass")
        self.assertTrue(any("does not exist" in error for error in report["errors"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)

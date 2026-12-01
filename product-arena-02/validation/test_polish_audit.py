from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(os.environ.get("POLISH_AUDIT_SCRIPT", ROOT / "academic-language-polish" / "scripts" / "polish_audit.py"))
HEADER = "concept_id,source_term,target_term,abbreviation,allowed_variants,forbidden_variants,source_locator,note\n"


class PolishAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = ROOT / "test-runs" / uuid.uuid4().hex
        self.root.mkdir(parents=True)
        self.output = self.root / "output"
        self.output.mkdir()
        self.source = self.root / "source.md"
        self.revised = self.output / "polished.md"
        self.case = self.root / "case.json"
        self.result = self.output / "result.json"
        self.report = self.output / "qa.json"
        self.source_text = "The results proves that conversion increased from 62% to 71% at 800 °C [2]."
        self.revised_text = "The results prove that conversion increased from 62% to 71% at 800 °C [2]."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()

    def tearDown(self) -> None:
        expected_parent = (ROOT / "test-runs").resolve()
        is_generated_id = len(self.root.name) == 32 and all(char in "0123456789abcdef" for char in self.root.name)
        if self.root.resolve().parent == expected_parent and is_generated_id:
            shutil.rmtree(self.root)

    def make_records(self, original: str, revised: str, status: str = "changed") -> list[dict]:
        return [{
            "source_id": "S1.P01.S01",
            "location": "source.md / S1.P01",
            "original": original,
            "revised": revised,
            "change_type": ["grammar"] if status == "changed" else [],
            "reason": "合成测试：修正主谓一致。" if status == "changed" else "合成测试：按最小编辑原则保留。",
            "evidence": "S1.P01.S01",
            "status": status,
        }]

    def write_fixture(self) -> None:
        self.source.write_text(self.source_text, encoding="utf-8", newline="\n")
        self.revised.write_text(self.revised_text, encoding="utf-8", newline="\n")
        case = {
            "case_id": "synthetic-case",
            "output_contract": {
                "polished_text": {"type": "string"},
                "changes": {"type": "array"},
            },
        }
        result = {
            "case_id": "synthetic-case",
            "polished_text": self.revised_text,
            "changes": self.records,
            "status": "success",
            "main_artifact": "polished.md",
            "sources": [{"path": str(self.source), "locator": "S1.P01", "role": "source_text"}],
            "uncertainty": [],
            "change_records": self.records,
            "coverage": {"total": 1, "changed": 1, "unchanged": 0, "needs_confirmation": 0, "remaining": 0},
            "verification": {"manual_semantic_review": "passed", "deterministic_audit": "pending"},
        }
        self.case.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8", newline="\n")
        self.result.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8", newline="\n")

    def run_cli(self, glossary: Path | None = None, report: Path | None = None) -> subprocess.CompletedProcess[str]:
        command = [
            sys.executable, str(SCRIPT),
            "--source", str(self.source),
            "--revised", str(self.revised),
            "--case", str(self.case),
            "--result", str(self.result),
            "--report", str(report or self.report),
        ]
        if glossary is not None:
            command.extend(["--glossary", str(glossary)])
        return subprocess.run(command, cwd=self.root.parent, text=True, encoding="utf-8", capture_output=True)

    def payload(self) -> dict:
        return json.loads(self.result.read_text(encoding="utf-8"))

    def save_payload(self, payload: dict) -> None:
        self.result.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8", newline="\n")

    def test_positive_and_unrelated_working_directory(self) -> None:
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "passed")
        self.assertTrue(report["checks"]["numbers"]["passed"])
        self.assertTrue(report["checks"]["output_contract"]["polished_text"]["type_checked"])

    def test_number_change_is_error(self) -> None:
        self.revised.write_text(self.revised_text.replace("62%", "63%"), encoding="utf-8")
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2)
        self.assertIn("numbers", json.loads(self.report.read_text(encoding="utf-8"))["errors"][0])

    def test_unit_change_is_error(self) -> None:
        self.revised.write_text(self.revised_text.replace("°C", "K"), encoding="utf-8")
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["units"]["passed"])

    def test_citation_change_is_error(self) -> None:
        self.revised.write_text(self.revised_text.replace("[2]", "[3]"), encoding="utf-8")
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["numeric_citations"]["passed"])

    def test_bilingual_cross_reference_is_normalized(self) -> None:
        self.source_text = "图 1 表明转化率从 62% 增至 71%。"
        self.revised_text = "Fig. 1 shows that conversion increased from 62% to 71%."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertTrue(report["checks"]["cross_references"]["passed"])

    def test_math_change_is_error(self) -> None:
        self.source_text = "The model satisfies $E = mc^2$."
        self.revised_text = "The model satisfies $E = mc^3$."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["math_spans"]["passed"])

    def test_missing_contract_field_and_wrong_type(self) -> None:
        payload = self.payload()
        del payload["polished_text"]
        payload["changes"] = "not-an-array"
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2)
        errors = json.loads(self.report.read_text(encoding="utf-8"))["errors"]
        self.assertTrue(any("polished_text" in error for error in errors))
        self.assertTrue(any("changes" in error and "type" in error for error in errors))

    def test_unchanged_valid_text_can_succeed(self) -> None:
        self.source_text = "The results are internally consistent."
        self.revised_text = self.source_text
        self.records = self.make_records(self.source_text, self.revised_text, "unchanged")
        self.write_fixture()
        payload = self.payload()
        payload["coverage"] = {"total": 1, "changed": 0, "unchanged": 1, "needs_confirmation": 0, "remaining": 0}
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_needs_confirmation_cannot_be_success(self) -> None:
        self.revised_text = self.source_text
        self.records = self.make_records(self.source_text, self.source_text, "needs_confirmation")
        self.write_fixture()
        payload = self.payload()
        payload["coverage"] = {"total": 1, "changed": 0, "unchanged": 0, "needs_confirmation": 1, "remaining": 0}
        payload["uncertainty"] = [{"type": "unable_to_determine", "item": "S1.P01.S01", "reason": "合成缺料反例"}]
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2)
        errors = json.loads(self.report.read_text(encoding="utf-8"))["errors"]
        self.assertIn("success cannot contain needs_confirmation records", errors)
        payload["status"] = "partial"
        self.save_payload(payload)
        self.assertEqual(self.run_cli().returncode, 0)

    def test_external_change_records(self) -> None:
        self.case.write_text(json.dumps({"case_id": "synthetic-case", "output_contract": {"polished_text": {"type": "string"}}}), encoding="utf-8")
        payload = self.payload()
        del payload["change_records"]
        payload["change_records_path"] = "changes.json"
        self.save_payload(payload)
        (self.output / "changes.json").write_text(json.dumps(self.records, ensure_ascii=False), encoding="utf-8")
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_glossary_forbidden_and_conflict(self) -> None:
        glossary = self.root / "terms.csv"
        glossary.write_text(
            HEADER
            + "C001,catalyst,catalyst,,,catalyzer,S1.P01.S01,test\n"
            + "C001,catalyst,catalyser,,,,S1.P01.S02,conflict\n",
            encoding="utf-8",
        )
        self.revised.write_text("The catalyzer was tested.", encoding="utf-8")
        completed = self.run_cli(glossary)
        self.assertEqual(completed.returncode, 2)
        errors = json.loads(self.report.read_text(encoding="utf-8"))["errors"]
        self.assertTrue(any("forbidden term" in error for error in errors))
        self.assertTrue(any("conflicting target" in error for error in errors))

    def test_glossary_valid(self) -> None:
        glossary = self.root / "terms.csv"
        glossary.write_text(HEADER + "C001,catalyst,catalyst,,,catalyzer,S1.P01.S01,test\n", encoding="utf-8")
        completed = self.run_cli(glossary)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertEqual(json.loads(self.report.read_text(encoding="utf-8"))["glossary"]["rows"], 1)

    def test_missing_source_is_exit_one_with_report(self) -> None:
        self.source.unlink()
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 1)
        self.assertEqual(json.loads(self.report.read_text(encoding="utf-8"))["status"], "error")

    def test_invalid_utf8_is_exit_one(self) -> None:
        self.source.write_bytes(b"\xff\xfe\xfa")
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 1)
        self.assertIn("Unicode", json.loads(self.report.read_text(encoding="utf-8"))["errors"][0])

    def test_malformed_result_json_is_exit_one(self) -> None:
        self.result.write_text("{not-json", encoding="utf-8")
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 1)
        self.assertEqual(json.loads(self.report.read_text(encoding="utf-8"))["status"], "error")

    def test_missing_change_records_is_error(self) -> None:
        self.case.write_text(json.dumps({"case_id": "synthetic-case", "output_contract": {"polished_text": {"type": "string"}}}), encoding="utf-8")
        payload = self.payload()
        del payload["change_records"]
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2)
        self.assertTrue(any("change_records" in error for error in json.loads(self.report.read_text(encoding="utf-8"))["errors"]))

    def test_missing_revised_input_is_exit_one(self) -> None:
        self.revised.unlink()
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 1)
        self.assertEqual(json.loads(self.report.read_text(encoding="utf-8"))["status"], "error")

    def test_missing_main_artifact_is_error(self) -> None:
        payload = self.payload()
        payload["main_artifact"] = "nonexistent.md"
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2)
        self.assertTrue(any("main_artifact does not exist" in error for error in json.loads(self.report.read_text(encoding="utf-8"))["errors"]))

    def test_json_schema_contract_checks_all_declared_properties(self) -> None:
        case = {
            "case_id": "synthetic-case",
            "output_contract": {
                "type": "object",
                "properties": {"polished_text": {"type": "string"}, "optional_notes": {"type": "string"}},
                "required": ["polished_text"],
            },
        }
        self.case.write_text(json.dumps(case), encoding="utf-8")
        payload = self.payload()
        del payload["changes"]
        self.save_payload(payload)
        self.assertEqual(self.run_cli().returncode, 2)
        payload["optional_notes"] = "synthetic"
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_list_contract_and_boolean_integer_rejection(self) -> None:
        case = {"case_id": "synthetic-case", "output_contract": [{"name": "count", "type": "integer"}]}
        self.case.write_text(json.dumps(case), encoding="utf-8")
        payload = self.payload()
        payload["count"] = True
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2)
        self.assertTrue(any("count" in error for error in json.loads(self.report.read_text(encoding="utf-8"))["errors"]))

    def test_compact_measurements_and_cjk_numbers(self) -> None:
        self.source_text = "温度从20℃升至30℃，质量为5kg。"
        self.revised_text = self.source_text
        self.records = self.make_records(self.source_text, self.revised_text, "unchanged")
        self.write_fixture()
        payload = self.payload()
        payload["coverage"] = {"total": 1, "changed": 0, "unchanged": 1, "needs_confirmation": 0, "remaining": 0}
        self.save_payload(payload)
        self.assertEqual(self.run_cli().returncode, 0)
        self.revised.write_text("温度从25℃升至30℃，质量为6kg。", encoding="utf-8")
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["numbers"]["passed"])

    def test_no_space_unit_change_is_error(self) -> None:
        self.source_text = "The sample was heated to 800°C."
        self.revised_text = "The sample was heated to 800°F."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["units"]["passed"])

    def test_article_edit_does_not_create_unit(self) -> None:
        self.source_text = "A experiment was designed."
        self.revised_text = "An experiment was designed."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 0)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertEqual(report["checks"]["units"]["source_count"], 0)

    def test_subfigure_change_is_error(self) -> None:
        self.source_text = "Figure 1a shows the result."
        self.revised_text = "Figure 1b shows the result."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["cross_references"]["passed"])

    def test_math_environment_change_is_error(self) -> None:
        self.source_text = "The equality follows.\n\\begin{equation}\nE = mc^2\n\\end{equation}"
        self.revised_text = "The equality follows.\n\\begin{equation}\nE = mc^3\n\\end{equation}"
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["math_spans"]["passed"])

    def test_escaped_dollar_math_change_is_error(self) -> None:
        self.source_text = r"The model uses $x = \$value$."
        self.revised_text = r"The model uses $y = \$value$."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["math_spans"]["passed"])

    def test_optional_argument_citation_deletion_is_error(self) -> None:
        self.source_text = r"Prior work \citep[see][p. 2]{key} informs the design."
        self.revised_text = "Prior work informs the design."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["latex_commands"]["passed"])

    def test_record_must_match_actual_artifacts(self) -> None:
        payload = self.payload()
        del payload["change_records"]
        payload["changes"][0]["revised"] = self.source_text
        payload["changes"][0]["status"] = "unchanged"
        payload["changes"][0]["change_type"] = []
        payload["coverage"] = {"total": 1, "changed": 0, "unchanged": 1, "needs_confirmation": 0, "remaining": 0}
        self.save_payload(payload)
        self.assertEqual(self.run_cli().returncode, 2)
        errors = json.loads(self.report.read_text(encoding="utf-8"))["errors"]
        self.assertTrue(any("does not occur verbatim" in error for error in errors))

    def test_required_schema_field_without_property_is_checked(self) -> None:
        case = {"case_id": "synthetic-case", "output_contract": {"type": "object", "properties": {}, "required": ["polished_text"]}}
        self.case.write_text(json.dumps(case), encoding="utf-8")
        payload = self.payload()
        del payload["polished_text"]
        self.save_payload(payload)
        self.assertEqual(self.run_cli().returncode, 2)
        errors = json.loads(self.report.read_text(encoding="utf-8"))["errors"]
        self.assertTrue(any("polished_text" in error for error in errors))

    def test_wrong_status_type_returns_structured_failure(self) -> None:
        payload = self.payload()
        payload["status"] = []
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2, completed.stdout + completed.stderr)
        self.assertTrue(self.report.is_file())
        self.assertTrue(any("status" in error for error in json.loads(self.report.read_text(encoding="utf-8"))["errors"]))

    def test_coverage_rejects_boolean_counts(self) -> None:
        payload = self.payload()
        payload["coverage"]["changed"] = True
        self.save_payload(payload)
        self.assertEqual(self.run_cli().returncode, 2)
        errors = json.loads(self.report.read_text(encoding="utf-8"))["errors"]
        self.assertTrue(any("coverage.changed" in error for error in errors))

    def test_glossary_uses_unicode_aware_boundaries(self) -> None:
        self.source_text = "The cat was observed."
        self.revised_text = "The catalyst was observed."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        glossary = self.root / "terms.csv"
        glossary.write_text(HEADER + "C001,cat,cat,,,cat,S1.P01.S01,test\n", encoding="utf-8")
        completed = self.run_cli(glossary)
        self.assertEqual(completed.returncode, 0)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertEqual(report["glossary"]["preferred_absent"], 1)
        self.assertEqual(report["glossary"]["forbidden_hits"], 0)
        self.revised.write_text("The écat was observed.", encoding="utf-8")
        payload = self.payload()
        payload["changes"][0]["revised"] = "The écat was observed."
        payload["polished_text"] = "The écat was observed."
        self.save_payload(payload)
        self.assertEqual(self.run_cli(glossary).returncode, 0)

    def test_collision_safe_aliases(self) -> None:
        payload = self.payload()
        payload["status"] = {"contract_specific": True}
        payload["delivery_status"] = "success"
        payload["main_artifact"] = {"contract_specific": True}
        payload["main_artifact_path"] = "polished.md"
        payload["sources"] = {"contract_specific": True}
        payload["source_records"] = [{"path": str(self.source), "locator": "S1.P01"}]
        payload["uncertainty"] = "not_applicable"
        payload["uncertainties"] = []
        payload["coverage"] = "not_applicable"
        payload["coverage_audit"] = {"total": 1, "changed": 1, "unchanged": 0, "needs_confirmation": 0, "remaining": 0}
        payload["verification"] = "not_applicable"
        payload["verification_audit"] = {"manual_semantic_review": "passed"}
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_many_to_one_records_cover_each_source_sentence(self) -> None:
        self.source_text = "First sentence. Second sentence."
        self.revised_text = "First and second sentence."
        self.records = []
        for source_id, original in (("S1.P01.S01", "First sentence."), ("S1.P01.S02", "Second sentence.")):
            self.records.append({
                "source_id": source_id,
                "location": "source.md / S1.P01",
                "original": original,
                "revised": self.revised_text,
                "change_type": ["syntax"],
                "reason": "合成合并对齐测试。",
                "evidence": source_id,
                "status": "changed",
                "alignment_group": "G001",
            })
        self.write_fixture()
        payload = self.payload()
        payload["coverage"] = {"total": 2, "changed": 2, "unchanged": 0, "needs_confirmation": 0, "remaining": 0}
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
    def test_same_type_contract_collisions_use_aliases(self) -> None:
        contract = {
            "polished_text": {"type": "string"},
            "changes": {"type": "array"},
            "status": {"type": "string"},
            "sources": {"type": "array"},
            "change_records": {"type": "array"},
            "coverage": {"type": "object"},
            "main_artifact": {"type": "string"},
            "uncertainty": {"type": "array"},
            "verification": {"type": "object"},
        }
        self.case.write_text(json.dumps({"case_id": "synthetic-case", "output_contract": contract}), encoding="utf-8")
        payload = self.payload()
        payload.update({
            "status": "failed",
            "delivery_status": "success",
            "sources": [{"contract_payload": True}],
            "source_records": [{"path": str(self.source), "locator": "S1.P01"}],
            "change_records": [{"contract_payload": True}],
            "change_records_path": "changes.json",
            "coverage": {"contract_payload": True},
            "coverage_audit": {"total": 1, "changed": 1, "unchanged": 0, "needs_confirmation": 0, "remaining": 0},
            "main_artifact": "contract-value.md",
            "main_artifact_path": "polished.md",
            "uncertainty": [{"contract_payload": True}],
            "uncertainties": [],
            "verification": {"contract_payload": True},
            "verification_audit": {"manual_semantic_review": "passed"},
        })
        self.save_payload(payload)
        (self.output / "changes.json").write_text(json.dumps(self.records, ensure_ascii=False), encoding="utf-8")
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertEqual(report["checks"]["change_records"]["count"], 1)

    def test_literal_fields_contract_name_is_not_envelope(self) -> None:
        contract = {"fields": {"type": "object"}, "polished_text": {"type": "string"}}
        self.case.write_text(json.dumps({"case_id": "synthetic-case", "output_contract": contract}), encoding="utf-8")
        payload = self.payload()
        payload["fields"] = {"contract_value": True}
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertEqual(set(report["checks"]["output_contract"]), {"fields", "polished_text"})
        self.assertTrue(report["checks"]["output_contract"]["fields"]["type_checked"])

    def test_measurement_value_unit_swap_is_error(self) -> None:
        self.source_text = "Conditions were 800 °C and 300 K."
        self.revised_text = "Conditions were 300 °C and 800 K."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertTrue(report["checks"]["numbers"]["passed"])
        self.assertFalse(report["checks"]["units"]["passed"])

    def test_case_sensitive_unit_swap_is_error(self) -> None:
        self.source_text = "The length was 5 m and the concentration was 2 M."
        self.revised_text = "The length was 5 M and the concentration was 2 m."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertTrue(report["checks"]["numbers"]["passed"])
        self.assertFalse(report["checks"]["units"]["passed"])

    def test_spaced_percent_deletion_is_error(self) -> None:
        self.source_text = "Conversion reached 62 %."
        self.revised_text = "Conversion reached 62."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["units"]["passed"])

    def test_parenthesized_subfigure_change_is_error(self) -> None:
        self.source_text = "Figure 1(a) shows the result."
        self.revised_text = "Figure 1(b) shows the result."
        self.records = self.make_records(self.source_text, self.revised_text)
        self.write_fixture()
        self.assertEqual(self.run_cli().returncode, 2)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["cross_references"]["passed"])

    def test_all_coverage_counts_are_required(self) -> None:
        payload = self.payload()
        payload["coverage"] = {"total": 1, "remaining": 0}
        self.save_payload(payload)
        self.assertEqual(self.run_cli().returncode, 2)
        errors = json.loads(self.report.read_text(encoding="utf-8"))["errors"]
        for key in ("changed", "unchanged", "needs_confirmation"):
            self.assertTrue(any(f"coverage.{key}" in error for error in errors))

    def test_glossary_excess_columns_return_structured_error(self) -> None:
        glossary = self.root / "terms.csv"
        glossary.write_text(HEADER + ",,,,,,,,\n", encoding="utf-8")
        completed = self.run_cli(glossary)
        self.assertEqual(completed.returncode, 1, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "error")
        self.assertTrue(any("excess columns" in error for error in report["errors"]))
    def test_contract_ledger_with_string_type_needs_no_internal_copy(self) -> None:
        payload = self.payload()
        record = payload["changes"][0]
        record["type"] = record.pop("change_type")[0]
        del record["status"]
        del payload["change_records"]
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertEqual(report["checks"]["change_records"]["contract_field"], "changes")
        self.assertEqual(report["checks"]["change_records"]["changed"], 1)
        self.assertIsInstance(payload["changes"][0]["type"], str)

    def test_contract_ledger_infers_unchanged_without_status(self) -> None:
        self.source_text = "The control samples were analyzed under identical conditions."
        self.revised_text = self.source_text
        self.records = self.make_records(self.source_text, self.revised_text, "unchanged")
        self.write_fixture()
        payload = self.payload()
        record = payload["changes"][0]
        record["type"] = "unchanged"
        del record["change_type"]
        del record["status"]
        del payload["change_records"]
        payload["coverage"] = {"total": 1, "changed": 0, "unchanged": 1, "needs_confirmation": 0, "remaining": 0}
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertEqual(report["checks"]["change_records"]["unchanged"], 1)

    def test_nonledger_same_name_contract_still_uses_external_alias(self) -> None:
        contract = {"polished_text": {"type": "string"}, "change_records": {"type": "array"}}
        self.case.write_text(json.dumps({"case_id": "synthetic-case", "output_contract": contract}), encoding="utf-8")
        payload = self.payload()
        payload["change_records"] = [{"contract_payload": True}]
        payload["change_records_path"] = "changes.json"
        self.save_payload(payload)
        (self.output / "changes.json").write_text(json.dumps(self.records, ensure_ascii=False), encoding="utf-8")
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertIsNone(report["checks"]["change_records"]["contract_field"])
        self.assertTrue(report["checks"]["change_records"]["external_path"].endswith("changes.json"))
    def test_contract_needs_confirmation_type_cannot_be_success(self) -> None:
        self.source_text = "The mechanism requires further evidence."
        self.revised_text = self.source_text
        self.records = self.make_records(self.source_text, self.revised_text, "needs_confirmation")
        self.write_fixture()
        payload = self.payload()
        record = payload["changes"][0]
        record["type"] = "needs_confirmation"
        del record["change_type"]
        del record["status"]
        del payload["change_records"]
        payload["coverage"] = {"total": 1, "changed": 0, "unchanged": 0, "needs_confirmation": 1, "remaining": 0}
        payload["uncertainty"] = [{"issue": "mechanism evidence missing", "action": "author confirmation required"}]
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertIn("success cannot contain needs_confirmation records", report["errors"])
        self.assertEqual(report["checks"]["change_records"]["needs_confirmation"], 1)
        payload["status"] = "partial"
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_inline_text_and_main_path_bind_to_final_artifact(self) -> None:
        payload = self.payload()
        payload["polished_text"] = "Stale inline text."
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertIn("contract inline field polished_text differs from the final revised artifact", report["errors"])
        payload["polished_text"] = self.revised_text
        payload["main_artifact"] = "../source.md"
        self.save_payload(payload)
        completed = self.run_cli()
        self.assertEqual(completed.returncode, 2, completed.stdout + completed.stderr)
        report = json.loads(self.report.read_text(encoding="utf-8"))
        self.assertIn("main_artifact and --revised must identify the same final artifact", report["errors"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

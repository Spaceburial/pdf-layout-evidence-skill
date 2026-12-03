import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(os.environ.get("GROUNDED_SKILL_ROOT", str(ROOT / "grounded-introduction-writing"))).resolve()
SCRIPT = SKILL / "scripts" / "audit.py"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AuditFixture:
    def __init__(self, root):
        self.root = Path(root)
        self.case_path = self.root / "case.json"
        self.result_path = self.root / "result.json"
        self.evidence_path = self.root / "evidence.json"
        self.manuscript_path = self.root / "manuscript.md"
        self.report_path = self.root / "audit.json"
        self.target_path = self.root / "target.md"
        self.source1_path = self.root / "source-1.md"
        self.source2_path = self.root / "source-2.md"

        self.target_path.write_text(
            "RuleRoute: A Synthetic Constraint-Routing System\n"
            "Section 2. RuleRoute selects between two supplied operators.\n"
            "Section 3. CheckGate rejects outputs that violate constraint C. Figure 1 shows RuleRoute followed by CheckGate.\n"
            "Table 1. On ToySet, the supplied comparator scores 0.60 and the target system scores 0.70.\n"
            "Limitations. The evaluation uses only ToySet.\n",
            encoding="utf-8",
        )
        self.source1_path.write_text(
            "A. Example and C. Model. Synthetic Lexical Routing. Synthetic Letters, 2024.\n"
            "Abstract: Lexical routing is inexpensive, but the supplied system does not enforce constraint C.\n",
            encoding="utf-8",
        )
        self.source2_path.write_text(
            "B. Sample and D. Check. Synthetic Constraint Checking. Synthetic Proceedings, 2025.\n"
            "Section 2: The checker enforces constraint C, but its operator route remains fixed.\n",
            encoding="utf-8",
        )

        self.claims_text = {
            "C1": "Constraint-sensitive operator selection requires both route selection and verification against task constraints (Example and Model, 2024; Sample and Check, 2025).",
            "C2": "Example and Model (2024) report inexpensive lexical routing without enforcement of constraint C, whereas Sample and Check (2025) describe constraint checking with a fixed operator route.",
            "C3": "Within these two supplied studies, adaptive routing and constraint checking are treated separately (Example and Model, 2024; Sample and Check, 2025).",
            "C4": "Its method contributions are the RuleRoute operator-selection component (Section 2) and the subsequent CheckGate rejection step (Section 3).",
            "C5": "On ToySet, Table 1 reports a score of 0.70 for the target system compared with 0.60 for the supplied comparator; this empirical result is limited to ToySet.",
        }
        self.manuscript_path.write_text(
            "## Introduction\n\n"
            + " ".join([self.claims_text["C1"], self.claims_text["C3"], self.claims_text["C4"], self.claims_text["C5"]])
            + "\n\n## Related Work\n\n"
            + self.claims_text["C2"]
            + "\n\n## References\n\nExample, A., and Model, C. (2024). Synthetic Lexical Routing. Synthetic Letters.\n\nSample, B., and Check, D. (2025). Synthetic Constraint Checking. Synthetic Proceedings.\n",
            encoding="utf-8",
        )

        self.case = {
            "case_id": "demo-synthetic",
            "output_contract": {"manuscript_path": "string", "references": "array"},
        }
        self.evidence = {
            "schema_version": "grounded-writing-evidence/v1",
            "case_id": "demo-synthetic",
            "sources": [
                self.source("T0", self.target_path, "full_text", "Target2026", ["A. Prototype", "B. Fixture"], "2026", "RuleRoute: A Synthetic Constraint-Routing System", "Synthetic Workshop"),
                self.source("S01", self.source1_path, "abstract_only", "Example2024", ["A. Example", "C. Model"], "2024", "Synthetic Lexical Routing", "Synthetic Letters"),
                self.source("S02", self.source2_path, "partial_text", "Sample2025", ["B. Sample", "D. Check"], "2025", "Synthetic Constraint Checking", "Synthetic Proceedings"),
            ],
            "evidence": [
                self.evidence_item("E-T0-M", "T0", "Section 2", "RuleRoute selects between two supplied operators."),
                self.evidence_item("E-T0-C", "T0", "Section 3", "CheckGate rejects outputs that violate constraint C."),
                self.evidence_item("E-T0-R", "T0", "Table 1", "On ToySet, the supplied comparator scores 0.60 and the target system scores 0.70."),
                self.evidence_item("E-T0-L", "T0", "Limitations", "The evaluation uses only ToySet."),
                self.evidence_item("E-S01-01", "S01", "Abstract", "Lexical routing is inexpensive, but the supplied system does not enforce constraint C."),
                self.evidence_item("E-S02-01", "S02", "Section 2", "The checker enforces constraint C, but its operator route remains fixed."),
            ],
            "target_facts": [
                {"fact_id": "F01", "kind": "method", "statement": "RuleRoute selects an operator.", "label": None, "evidence_ids": ["E-T0-M"]},
                {"fact_id": "F02", "kind": "method", "statement": "CheckGate enforces C.", "label": None, "evidence_ids": ["E-T0-C"]},
                {"fact_id": "F04", "kind": "table", "statement": "ToySet scores are 0.60 and 0.70.", "label": "Table 1", "evidence_ids": ["E-T0-R"]},
                {"fact_id": "F05", "kind": "limitation", "statement": "Only ToySet is evaluated.", "label": None, "evidence_ids": ["E-T0-L"]},
            ],
            "claims": [
                self.claim("C1", "background", "author_inference", ["S01", "S02"], ["E-S01-01", "E-S02-01"], ["Example2024", "Sample2025"]),
                self.claim("C2", "comparison", "supported", ["S01", "S02"], ["E-S01-01", "E-S02-01"], ["Example2024", "Sample2025"]),
                self.claim("C3", "gap", "author_inference", ["S01", "S02"], ["E-S01-01", "E-S02-01"], ["Example2024", "Sample2025"]),
                self.claim("C4", "contribution", "supported", ["T0"], ["E-T0-M", "E-T0-C"], []),
                self.claim("C5", "contribution", "supported", ["T0"], ["E-T0-R", "E-T0-L"], []),
            ],
            "routes": [{"route_id": "R01", "name": "Routing and constraint checking", "source_ids": ["S01", "S02"], "axes": ["adaptivity", "constraint enforcement"], "claim_ids": ["C1", "C2"]}],
            "gaps": [{"gap_id": "G01", "claim_ids": ["C3"], "evidence_ids": ["E-S01-01", "E-S02-01"], "basis": "cross_source_inference", "countercheck": {"closest_source_ids": ["S01", "S02"], "finding": "Each supplied work covers only one component.", "status": "checked"}, "target_fact_ids": ["F01", "F02"]}],
            "contributions": [
                {"contribution_id": "K01", "kind": "method", "claim_ids": ["C4"], "target_fact_ids": ["F01", "F02"]},
                {"contribution_id": "K02", "kind": "empirical", "claim_ids": ["C5"], "target_fact_ids": ["F04"]},
            ],
        }
        self.result = {
            "case_id": "demo-synthetic",
            "manuscript_path": "manuscript.md",
            "references": ["Example and Model (2024)", "Sample and Check (2025)"],
            "status": "success",
            "artifacts": [
                {"path": "manuscript.md", "role": "manuscript"},
                {"path": "evidence.json", "role": "evidence_map"},
            ],
            "sources": [
                {"source_id": "T0", "path": "target.md", "availability": "full_text"},
                {"source_id": "S01", "path": "source-1.md", "availability": "abstract_only"},
                {"source_id": "S02", "path": "source-2.md", "availability": "partial_text"},
            ],
            "uncertainties": [{"issue": "Citation style is unspecified; author-year is used.", "affected_ids": [], "severity": "nonblocking", "resolution": "Apply a supplied style later."}],
            "change_records": [{"target": "Introduction and Related Work", "action": "created", "reason": "Synthetic task", "evidence_ids": ["E-T0-M", "E-S01-01", "E-S02-01"]}],
            "audit": {"path": "audit.json"},
        }
        self.save()

    def source(self, source_id, path, availability, key, authors, year, title, venue):
        return {
            "source_id": source_id,
            "path": str(path),
            "url": None,
            "sha256": sha256(path),
            "availability": availability,
            "text_path": str(path),
            "metadata": {"citation_key": key, "authors": authors, "year": year, "title": title, "venue": venue, "doi": None},
            "metadata_provenance": [path.name + ", title block"],
        }

    @staticmethod
    def evidence_item(evidence_id, source_id, locator, quote):
        return {"evidence_id": evidence_id, "source_id": source_id, "locator": locator, "quote": quote, "match": "exact"}

    def claim(self, claim_id, role, support, sources, evidence_ids, citation_keys):
        section = "related_work" if claim_id == "C2" else "introduction"
        standard_markers = {"Example2024": "Example and Model (2024)", "Sample2025": "Sample and Check (2025)"}
        if claim_id in {"C1", "C3"}:
            citation_markers = {key: "(Example and Model, 2024; Sample and Check, 2025)" for key in citation_keys}
        else:
            citation_markers = {key: standard_markers[key] for key in citation_keys}
        return {"claim_id": claim_id, "section": section, "role": role, "text": self.claims_text[claim_id], "citation_keys": citation_keys, "citation_markers": citation_markers, "source_ids": sources, "evidence_ids": evidence_ids, "support": support}

    def save(self):
        self.case_path.write_text(json.dumps(self.case, ensure_ascii=False), encoding="utf-8")
        self.result_path.write_text(json.dumps(self.result, ensure_ascii=False), encoding="utf-8")
        self.evidence_path.write_text(json.dumps(self.evidence, ensure_ascii=False), encoding="utf-8")

    def run(self, require_full=True, cwd=None):
        command = [sys.executable, str(SCRIPT), "--case", str(self.case_path), "--result", str(self.result_path), "--evidence", str(self.evidence_path), "--manuscript", str(self.manuscript_path), "--report", str(self.report_path)]
        if require_full:
            command.append("--require-full")
        completed = subprocess.run(command, cwd=str(cwd or self.root), capture_output=True, text=True, encoding="utf-8")
        report = json.loads(self.report_path.read_text(encoding="utf-8")) if self.report_path.exists() else {}
        return completed.returncode, report, completed


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="grounded-writing-tests-", dir=ROOT / "tests")
        self.fixture = AuditFixture(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def codes(self, report):
        return {item["code"] for item in report.get("errors", [])}

    def assert_pass(self, require_full=True, cwd=None):
        self.fixture.save()
        code, report, completed = self.fixture.run(require_full=require_full, cwd=cwd)
        self.assertEqual(0, code, completed.stdout + completed.stderr + json.dumps(report, ensure_ascii=False))
        self.assertEqual("pass", report["status"])
        self.assertEqual("not_performed_by_this_tool", report["semantic_assessment"])
        return report

    def assert_error(self, expected_code, require_full=True):
        self.fixture.save()
        code, report, completed = self.fixture.run(require_full=require_full)
        self.assertEqual(1, code, completed.stdout + completed.stderr + json.dumps(report, ensure_ascii=False))
        self.assertIn(expected_code, self.codes(report), json.dumps(report, ensure_ascii=False))
        return report

    def test_01_positive_full(self):
        report = self.assert_pass()
        self.assertGreater(report["checks_performed"], 80)
        self.assertEqual(64, len(report["inputs"]["case"]["sha256"]))

    def test_02_unrelated_working_directory(self):
        unrelated = self.fixture.root / "unrelated"
        unrelated.mkdir()
        self.assert_pass(cwd=unrelated)

    def test_03_missing_contract_field(self):
        del self.fixture.result["references"]
        self.assert_error("contract_field")

    def test_04_wrong_contract_type(self):
        self.fixture.result["references"] = "not-an-array"
        self.assert_error("contract_type")

    def test_05_case_id_mismatch(self):
        self.fixture.result["case_id"] = "other"
        self.assert_error("case_id")

    def test_06_tampered_quote(self):
        self.fixture.evidence["evidence"][4]["quote"] = "Lexical routing is costly."
        self.assert_error("quote_mismatch")

    def test_07_normalized_quote(self):
        self.fixture.evidence["evidence"][4]["quote"] = "Lexical routing is inexpensive,\nbut the supplied system does not enforce constraint C."
        self.fixture.evidence["evidence"][4]["match"] = "normalized"
        self.assert_pass()

    def test_08_exact_rejects_normalized_only(self):
        self.fixture.evidence["evidence"][4]["quote"] = "Lexical routing is inexpensive,\nbut the supplied system does not enforce constraint C."
        self.assert_error("quote_mismatch")

    def test_09_unknown_evidence_link(self):
        self.fixture.evidence["claims"][1]["evidence_ids"] = ["E-MISSING"]
        self.assert_error("evidence_reference")

    def test_10_success_rejects_unverified_claim(self):
        self.fixture.evidence["claims"][1]["support"] = "unverified"
        self.assert_error("claim_support")

    def test_11_partial_preserves_specific_warning(self):
        self.fixture.result["status"] = "partial"
        self.fixture.result["uncertainties"] = [{"issue": "Claim C2 is not fully supported by the supplied excerpts.", "affected_ids": ["C2"], "severity": "blocking", "resolution": "Obtain fuller sources or revise the claim."}]
        self.fixture.evidence["claims"][1]["support"] = "unverified"
        report = self.assert_pass()
        self.assertIn("claim_support", {item["code"] for item in report["warnings"]})

    def test_12_partial_requires_limits(self):
        self.fixture.result["status"] = "partial"
        self.fixture.result["uncertainties"] = []
        self.assert_error("uncertainty")

    def test_13_success_rejects_blocking_uncertainty(self):
        self.fixture.result["uncertainties"][0]["severity"] = "blocking"
        self.assert_error("uncertainty")

    def test_14_gap_requires_countercheck(self):
        self.fixture.evidence["gaps"][0]["countercheck"]["status"] = "not_checked"
        self.assert_error("countercheck")

    def test_15_contribution_requires_target_fact(self):
        self.fixture.evidence["contributions"][0]["target_fact_ids"] = []
        self.assert_error("contribution_fact")

    def test_16_empirical_contribution_rejects_method_only_fact(self):
        self.fixture.evidence["contributions"][1]["target_fact_ids"] = ["F01"]
        self.assert_error("contribution_alignment")

    def test_17_missing_metadata(self):
        self.fixture.evidence["sources"][1]["metadata"]["venue"] = ""
        self.assert_error("metadata")

    def test_18_invalid_doi_syntax(self):
        self.fixture.evidence["sources"][1]["metadata"]["doi"] = "not-a-doi"
        self.assert_error("doi_syntax")

    def test_19_duplicate_citation_key(self):
        self.fixture.evidence["sources"][2]["metadata"]["citation_key"] = "Example2024"
        self.assert_error("duplicate_citation")

    def test_20_placeholder(self):
        self.fixture.manuscript_path.write_text(self.fixture.manuscript_path.read_text(encoding="utf-8") + "\nTODO\n", encoding="utf-8")
        self.assert_error("placeholder")

    def test_21_missing_artifact(self):
        self.fixture.result["artifacts"][1]["path"] = "missing.json"
        self.assert_error("artifact_missing")

    def test_22_full_coverage_requires_gap(self):
        self.fixture.evidence["gaps"] = []
        self.assert_error("coverage")

    def test_23_partial_task_can_omit_gap(self):
        self.fixture.evidence["gaps"] = []
        self.fixture.evidence["claims"] = [claim for claim in self.fixture.evidence["claims"] if claim["claim_id"] != "C3"]
        self.assert_pass(require_full=False)

    def test_24_malformed_json_exit_2(self):
        self.fixture.evidence_path.write_text("{not-json", encoding="utf-8")
        code, report, completed = self.fixture.run()
        self.assertEqual(2, code, completed.stdout + completed.stderr)
        self.assertEqual("error", report["status"])

    def test_25_missing_source_file(self):
        self.fixture.source2_path.unlink()
        self.assert_error("source_missing")

    def test_26_hash_mismatch(self):
        self.fixture.evidence["sources"][0]["sha256"] = "0" * 64
        self.assert_error("sha256")

    def test_27_valid_failed_status_can_lack_manuscript(self):
        self.fixture.target_path.write_text("", encoding="utf-8")
        target = self.fixture.evidence["sources"][0]
        target.update({"availability": "unreadable", "text_path": None, "sha256": sha256(self.fixture.target_path), "metadata": {}, "metadata_provenance": []})
        self.fixture.evidence["sources"] = [target]
        for field in ("evidence", "target_facts", "claims", "routes", "gaps", "contributions"):
            self.fixture.evidence[field] = []
        self.fixture.result["status"] = "failed"
        self.fixture.result["manuscript_path"] = ""
        self.fixture.result["artifacts"] = []
        self.fixture.result["sources"] = [{"source_id": "T0", "path": "target.md", "availability": "unreadable"}]
        self.fixture.result["uncertainties"] = [{"issue": "Target method and results are unreadable.", "affected_ids": ["T0"], "severity": "blocking", "resolution": "Supply readable target source."}]
        self.fixture.result["change_records"] = []
        self.fixture.manuscript_path.unlink()
        self.assert_pass()

    def test_28_frontmatter_and_nontrigger(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = text.split("---", 2)[1]
        keys = [line.split(":", 1)[0] for line in frontmatter.splitlines() if line and not line.startswith(" ")]
        self.assertEqual(["name", "description"], keys)
        self.assertTrue("Do not use" in text or "不要使用" in text)
        self.assertTrue("standalone full-paper translation" in text or "全文翻译" in text)

    def test_29_no_private_paths_or_credentials(self):
        for path in SKILL.rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("C:\\Users\\", text, str(path))
                self.assertNotIn("asp_", text, str(path))
                self.assertNotIn("Authorization: Bearer", text, str(path))
    def test_30_union_contract_type_rejects_array(self):
        self.fixture.case["output_contract"]["manuscript_path"] = {"type": ["string", "null"]}
        self.fixture.result["manuscript_path"] = []
        self.assert_error("contract_type")

    def test_31_union_contract_type_accepts_null(self):
        self.fixture.case["output_contract"]["manuscript_path"] = {"type": ["string", "null"]}
        self.fixture.result["manuscript_path"] = None
        self.assert_pass()

    def test_32_unknown_contract_type_does_not_pass(self):
        self.fixture.case["output_contract"]["references"] = {"type": "mystery"}
        self.assert_error("contract_type")

    def test_33_manuscript_path_must_match_audited_file(self):
        self.fixture.result["manuscript_path"] = "other.md"
        self.assert_error("manuscript_link")

    def test_34_result_source_path_must_match_registry(self):
        self.fixture.result["sources"][1]["path"] = "invented.md"
        self.assert_error("source_mismatch")

    def test_35_audit_report_link_is_required(self):
        del self.fixture.result["audit"]
        self.assert_error("audit_link")

    def test_36_metadata_only_cannot_support_claim(self):
        self.fixture.evidence["sources"][1]["availability"] = "metadata_only"
        self.fixture.evidence["sources"][1]["text_path"] = None
        self.fixture.evidence["evidence"][4]["match"] = "unverified"
        self.fixture.result["sources"][1]["availability"] = "metadata_only"
        self.assert_error("availability_support")

    def test_37_citation_marker_must_touch_atomic_claim(self):
        self.fixture.evidence["claims"][0]["citation_markers"] = {
            "Example2024": "Example and Model (2024)",
            "Sample2025": "Sample and Check (2025)",
        }
        self.assert_error("citation_marker")

    def test_38_route_claim_must_reference_route_source(self):
        self.fixture.evidence["routes"][0]["claim_ids"] = ["C4"]
        self.assert_error("route_binding")

    def test_39_gap_evidence_must_bind_to_gap_claim(self):
        self.fixture.evidence["gaps"][0]["evidence_ids"].append("E-T0-M")
        self.assert_error("gap_binding")

    def test_40_contribution_must_include_underlying_fact_evidence(self):
        self.fixture.evidence["claims"][3]["evidence_ids"] = ["E-T0-M"]
        self.assert_error("contribution_binding")

    def test_41_partial_full_task_can_degrade_without_fabrication(self):
        self.fixture.result["status"] = "partial"
        self.fixture.result["uncertainties"] = [{"issue": "Target evidence is insufficient for a complete gap and contribution assessment.", "affected_ids": ["T0"], "severity": "blocking", "resolution": "Supply complete target methods and results."}]
        self.fixture.evidence["gaps"] = []
        self.fixture.evidence["contributions"] = []
        self.fixture.evidence["claims"] = [claim for claim in self.fixture.evidence["claims"] if claim["claim_id"] in {"C1", "C2"}]
        report = self.assert_pass(require_full=True)
        self.assertIn("coverage", {item["code"] for item in report["warnings"]})

    def test_42_null_claim_sources_report_without_traceback(self):
        self.fixture.evidence["claims"][1]["source_ids"] = None
        self.fixture.save()
        code, report, completed = self.fixture.run()
        self.assertEqual(1, code, completed.stdout + completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)
        self.assertTrue(report["errors"])

    def test_43_null_metadata_reports_without_traceback(self):
        self.fixture.evidence["sources"][1]["metadata"] = None
        self.fixture.save()
        code, report, completed = self.fixture.run()
        self.assertEqual(1, code, completed.stdout + completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)
        self.assertIn("metadata", self.codes(report))

    def test_44_unhashable_result_source_id_reports_without_traceback(self):
        self.fixture.result["sources"][1]["source_id"] = []
        self.fixture.save()
        code, report, completed = self.fixture.run()
        self.assertEqual(1, code, completed.stdout + completed.stderr)
        self.assertNotIn("Traceback", completed.stderr)
        self.assertIn("source_reference", self.codes(report))

    def test_45_report_binds_final_result_hash(self):
        report = self.assert_pass()
        self.assertEqual(sha256(self.fixture.result_path), report["inputs"]["result"]["sha256"])
    def test_46_contracted_citation_artifact_must_exist(self):
        self.fixture.case["output_contract"]["citation_result_path"] = "string"
        self.fixture.result["citation_result_path"] = "missing-citation-result.md"
        self.assert_error("contract_artifact")

    def test_47_citation_result_role_can_identify_main_text(self):
        self.fixture.result["artifacts"][0]["role"] = "citation-result"
        self.assert_pass(require_full=False)

    def test_48_positive_contracted_citation_artifact(self):
        citation_path = self.fixture.root / "citation-result.md"
        citation_path.write_text("Example and Model (2024); Sample and Check (2025).\n", encoding="utf-8")
        self.fixture.case["output_contract"]["citation_result_path"] = "string"
        self.fixture.result["citation_result_path"] = "citation-result.md"
        self.fixture.result["artifacts"].append({"path": "citation-result.md", "role": "citation-result"})
        self.assert_pass()

    def test_49_every_claim_source_requires_evidence(self):
        self.fixture.evidence["claims"][1]["evidence_ids"] = ["E-S01-01"]
        self.assert_error("evidence_binding")

    def test_50_gap_cannot_pool_evidence_from_non_gap_claim(self):
        self.fixture.evidence["gaps"][0]["claim_ids"].append("C4")
        self.fixture.evidence["gaps"][0]["evidence_ids"].append("E-T0-M")
        report = self.assert_error("gap_claim")
        self.assertIn("gap_binding", self.codes(report))

    def test_51_result_source_cannot_substitute_invalid_url_for_path(self):
        self.fixture.result["sources"][1]["path"] = None
        self.fixture.result["sources"][1]["url"] = "not a URL"
        report = self.assert_error("source_mismatch")
        self.assertIn("source_url", self.codes(report))

    def test_52_report_alias_cannot_overwrite_result(self):
        self.fixture.report_path = self.fixture.result_path
        self.fixture.result["audit"]["path"] = "result.json"
        self.fixture.save()
        before = self.fixture.result_path.read_bytes()
        code, report, completed = self.fixture.run()
        self.assertEqual(2, code, completed.stdout + completed.stderr)
        self.assertEqual(before, self.fixture.result_path.read_bytes())
        self.assertNotIn("Traceback", completed.stderr)

    def test_53_malformed_nested_values_are_normal_validation_errors(self):
        original_result = copy.deepcopy(self.fixture.result)
        original_evidence = copy.deepcopy(self.fixture.evidence)
        mutations = [
            ("status", lambda f: f.result.__setitem__("status", [])),
            ("availability", lambda f: f.evidence["sources"][0].__setitem__("availability", [])),
            ("evidence_source", lambda f: f.evidence["evidence"][0].__setitem__("source_id", [])),
            ("citation_marker", lambda f: f.evidence["claims"][0]["citation_markers"].__setitem__("Example2024", [])),
            ("claim_role", lambda f: f.evidence["claims"][0].__setitem__("role", [])),
            ("claim_support", lambda f: f.evidence["claims"][0].__setitem__("support", [])),
            ("gap_basis", lambda f: f.evidence["gaps"][0].__setitem__("basis", [])),
            ("uncertainty_severity", lambda f: f.result["uncertainties"][0].__setitem__("severity", [])),
            ("fact_kind", lambda f: f.evidence["target_facts"][0].__setitem__("kind", [])),
            ("contribution_kind", lambda f: f.evidence["contributions"][0].__setitem__("kind", [])),
            ("artifact_role", lambda f: f.result["artifacts"][0].__setitem__("role", [])),
        ]
        for name, mutate in mutations:
            with self.subTest(name=name):
                self.fixture.result = copy.deepcopy(original_result)
                self.fixture.evidence = copy.deepcopy(original_evidence)
                mutate(self.fixture)
                self.fixture.save()
                code, report, completed = self.fixture.run()
                self.assertEqual(1, code, completed.stdout + completed.stderr)
                self.assertNotIn("Traceback", completed.stderr)
                self.assertNotEqual("error", report["status"])
                self.assertNotIn("internal_error", self.codes(report))
    def test_54_report_temporary_alias_cannot_overwrite_result(self):
        self.fixture.report_path = self.fixture.root / "audit.json"
        self.fixture.result_path = self.fixture.root / "audit.json.tmp"
        self.fixture.result["audit"]["path"] = "audit.json"
        self.fixture.save()
        before = self.fixture.result_path.read_bytes()
        code, report, completed = self.fixture.run()
        self.assertEqual(2, code, completed.stdout + completed.stderr)
        self.assertEqual(before, self.fixture.result_path.read_bytes())
        self.assertNotIn("Traceback", completed.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)

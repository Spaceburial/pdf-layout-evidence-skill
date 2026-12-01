import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "nanopublication-evidence"
SCRIPT = ROOT / "scripts" / "nanopub_audit.py"
SPEC = importlib.util.spec_from_file_location("nanopub_audit", SCRIPT)
AUDIT_MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(AUDIT_MODULE)


@contextmanager
def workspace_context(name):
    path = ROOT.parent / "development" / name
    path.mkdir(parents=True, exist_ok=True)
    yield str(path)


class NanopubAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = json.loads((ROOT / "examples" / "synthetic_result.json").read_text(encoding="utf-8"))
        cls.case = json.loads((ROOT / "examples" / "synthetic_case.json").read_text(encoding="utf-8"))
        cls.source_bytes = (ROOT / "examples" / "synthetic_source.txt").read_bytes()
        cls.source_text = cls.source_bytes.decode("utf-8")
        cls.relations = AUDIT_MODULE.load_vocabulary(ROOT / "references" / "relation-vocabulary.json")

    def evaluate(self, result=None, case="default", with_source=True):
        if result is None:
            result = copy.deepcopy(self.result)
        if case == "default":
            case = copy.deepcopy(self.case)
        audit = AUDIT_MODULE.Audit()
        texts = {}
        if with_source:
            texts = {"S001": self.source_text}
            audit.source_hashes["S001"] = hashlib.sha256(self.source_bytes).hexdigest()
        AUDIT_MODULE.validate_result(result, case, texts, self.relations, audit)
        return audit

    def codes(self, audit):
        return {item["code"] for item in audit.errors}

    def test_positive_fixture_has_no_errors_or_warnings(self):
        audit = self.evaluate()
        self.assertEqual([], audit.errors)
        self.assertEqual([], audit.warnings)
        self.assertEqual(21, len(audit.evidence_matches))
        self.assertTrue(all(item["match"] == "exact" for item in audit.evidence_matches))

    def test_fixture_has_twenty_atomic_assertions(self):
        ids = [item["assertion_id"] for item in self.result["assertions"]]
        self.assertEqual(20, len(ids))
        self.assertEqual(20, len(set(ids)))

    def test_tampered_quote_is_error(self):
        result = copy.deepcopy(self.result)
        result["assertions"][8]["evidence"][0]["quote"] = result["assertions"][8]["evidence"][0]["quote"].replace("90%", "91%")
        self.assertIn("quote_not_found", self.codes(self.evaluate(result)))

    def test_whitespace_normalized_quote_is_accepted_when_disclosed(self):
        result = copy.deepcopy(self.result)
        evidence = result["assertions"][8]["evidence"][0]
        evidence["quote"] = evidence["quote"].replace("After 500 h", "After\n500 h")
        evidence["verification"] = "normalized_whitespace"
        audit = self.evaluate(result)
        self.assertNotIn("quote_not_found", self.codes(audit))
        self.assertNotIn("verification_overclaim", self.codes(audit))
        self.assertIn("normalized_whitespace", {item["match"] for item in audit.evidence_matches})

    def test_exact_overclaim_is_error(self):
        result = copy.deepcopy(self.result)
        evidence = result["assertions"][8]["evidence"][0]
        evidence["quote"] = evidence["quote"].replace("After 500 h", "After\n500 h")
        evidence["verification"] = "exact"
        self.assertIn("verification_overclaim", self.codes(self.evaluate(result)))

    def test_missing_original_contract_field_is_error(self):
        result = copy.deepcopy(self.result)
        del result["status"]
        self.assertIn("missing_contract_field", self.codes(self.evaluate(result)))

    def test_case_id_mismatch_is_error(self):
        result = copy.deepcopy(self.result)
        result["case_id"] = "different-case"
        self.assertIn("case_id_mismatch", self.codes(self.evaluate(result)))

    def test_duplicate_statement_is_error(self):
        result = copy.deepcopy(self.result)
        duplicate = copy.deepcopy(result["assertions"][7])
        duplicate["assertion_id"] = "A999"
        duplicate["identifier"] = "local:synthetic-fixture-001#A999"
        result["assertions"].append(duplicate)
        self.assertIn("duplicate_statement", self.codes(self.evaluate(result)))

    def test_evidence_id_collision_is_error(self):
        result = copy.deepcopy(self.result)
        result["assertions"][9]["evidence"][0]["evidence_id"] = "E009"
        result["assertions"][9]["evidence"][0]["location"]["paragraph"] = 3
        self.assertIn("evidence_id_collision", self.codes(self.evaluate(result)))

    def test_missing_evidence_is_error(self):
        result = copy.deepcopy(self.result)
        result["assertions"][0]["evidence"] = []
        self.assertIn("missing_evidence", self.codes(self.evaluate(result)))

    def test_contradicting_evidence_cannot_be_success(self):
        result = copy.deepcopy(self.result)
        opposing = copy.deepcopy(result["assertions"][18]["evidence"][0])
        opposing["evidence_id"] = "E999"
        opposing["support"] = "contradicting"
        result["assertions"][17]["evidence"].append(opposing)
        self.assertIn("conflict_marked_success", self.codes(self.evaluate(result)))

    def test_partial_status_requires_uncertainty(self):
        result = copy.deepcopy(self.result)
        result["status"] = "partial"
        result["uncertainties"] = []
        self.assertIn("unexplained_status", self.codes(self.evaluate(result)))

    def test_unanswerable_missing_material_is_valid(self):
        result = {
            "case_id": "synthetic-fixture-001",
            "schema_version": "nanopub-result/v1",
            "status": "unanswerable",
            "sources": [],
            "assertions": [],
            "uncertainties": ["The supplied source is unreadable; no scientific statement can be grounded."],
            "change_records": ["Inspected the input and stopped without fabricating assertions."]
        }
        audit = self.evaluate(result, with_source=False)
        self.assertEqual([], audit.errors)

    def test_success_with_no_assertions_is_error(self):
        result = copy.deepcopy(self.result)
        result["assertions"] = []
        self.assertIn("empty_success", self.codes(self.evaluate(result)))

    def test_unknown_predicate_is_error(self):
        result = copy.deepcopy(self.result)
        result["assertions"][0]["predicate"] = "magically_causes"
        self.assertIn("unknown_predicate", self.codes(self.evaluate(result)))

    def test_other_predicate_requires_raw_and_rationale(self):
        result = copy.deepcopy(self.result)
        result["assertions"][0]["predicate"] = "other"
        codes = self.codes(self.evaluate(result))
        self.assertIn("missing_raw_predicate", codes)
        self.assertIn("missing_mapping_rationale", codes)

    def test_offsets_must_reproduce_quote(self):
        result = copy.deepcopy(self.result)
        evidence = result["assertions"][8]["evidence"][0]
        start = self.source_text.index(evidence["quote"])
        evidence["location"]["char_start"] = start + 1
        evidence["location"]["char_end"] = start + 1 + len(evidence["quote"])
        self.assertIn("offset_quote_mismatch", self.codes(self.evaluate(result)))

    def test_original_and_extracted_hashes_are_independent(self):
        result = copy.deepcopy(self.result)
        result["sources"][0]["content_sha256"] = "0" * 64
        audit = self.evaluate(result)
        self.assertEqual([], audit.errors)

    def test_extracted_text_hash_mismatch_is_error(self):
        result = copy.deepcopy(self.result)
        result["sources"][0]["extracted_text_sha256"] = "0" * 64
        self.assertIn("extracted_text_hash_mismatch", self.codes(self.evaluate(result)))

    def test_numeric_drift_is_warning_not_fake_semantic_proof(self):
        result = copy.deepcopy(self.result)
        result["assertions"][8]["statement"] = result["assertions"][8]["statement"].replace("90%", "91%")
        audit = self.evaluate(result)
        self.assertNotIn("quote_not_found", self.codes(audit))
        self.assertIn("number_not_in_evidence", {item["code"] for item in audit.warnings})

    def test_indirect_only_evidence_is_warning(self):
        result = copy.deepcopy(self.result)
        result["assertions"][17]["evidence"][0]["support"] = "indirect"
        audit = self.evaluate(result)
        self.assertIn("indirect_only", {item["code"] for item in audit.warnings})

    def test_list_output_contract_is_checked(self):
        case = {"case_id": "synthetic-fixture-001", "output_contract": ["case_id", "status", "required_extra"]}
        self.assertIn("missing_contract_field", self.codes(self.evaluate(case=case)))

    def custom_contract_case(self):
        return {
            "case_id": "custom-contract",
            "output_contract": {
                "properties": {
                    "case_id": {"type": "string"},
                    "status": {"type": "string", "enum": ["completed"]},
                    "count": {"type": "integer"},
                    "nanopublications": {"type": "array"},
                    "uncertainties": {"type": "array"},
                    "change_records": {"type": "array"}
                }
            }
        }

    def custom_contract_result(self):
        return {
            "case_id": "custom-contract",
            "status": "completed",
            "count": 2,
            "nanopublications": [{"custom_shape": True}],
            "uncertainties": [],
            "change_records": ["Used the original custom output contract."]
        }

    def test_custom_contract_and_enum_take_precedence(self):
        audit = self.evaluate(self.custom_contract_result(), case=self.custom_contract_case(), with_source=False)
        self.assertEqual([], audit.errors)
        self.assertIn("canonical_checks_not_run", {item["code"] for item in audit.warnings})

    def test_original_contract_type_is_enforced(self):
        result = self.custom_contract_result()
        result["count"] = "2"
        self.assertIn("contract_type_error", self.codes(self.evaluate(result, case=self.custom_contract_case(), with_source=False)))

    def test_modality_changes_duplicate_identity(self):
        asserted = copy.deepcopy(self.result["assertions"][17])
        asserted["modality"] = "asserted"
        suggested = copy.deepcopy(asserted)
        suggested["modality"] = "suggested"
        self.assertNotEqual(
            AUDIT_MODULE.assertion_duplicate_key(asserted),
            AUDIT_MODULE.assertion_duplicate_key(suggested)
        )

    def test_reconciled_conflict_can_remain_success(self):
        result = copy.deepcopy(self.result)
        opposing = copy.deepcopy(result["assertions"][18]["evidence"][0])
        opposing["evidence_id"] = "E999"
        opposing["support"] = "contradicting"
        result["assertions"][17]["evidence"].append(opposing)
        result["assertions"][17]["conflict_resolution"] = "The opposing span concerns untested humid conditions, whereas this interpretation concerns illumination L1; no material conflict remains for the recorded scope."
        self.assertNotIn("conflict_marked_success", self.codes(self.evaluate(result)))

    def test_negative_page_is_error(self):
        result = copy.deepcopy(self.result)
        result["assertions"][0]["evidence"][0]["location"]["page"] = -7
        self.assertIn("invalid_page", self.codes(self.evaluate(result)))

    def test_blank_uncertainty_entry_is_error(self):
        result = copy.deepcopy(self.result)
        result["uncertainties"] = [" "]
        self.assertIn("type_error", self.codes(self.evaluate(result)))

    def test_duplicate_local_identifier_is_error(self):
        result = copy.deepcopy(self.result)
        result["assertions"][1]["identifier"] = result["assertions"][0]["identifier"]
        self.assertIn("duplicate_identifier", self.codes(self.evaluate(result)))

    def test_numeric_substring_does_not_count_as_token_match(self):
        result = copy.deepcopy(self.result)
        result["assertions"][8]["statement"] = result["assertions"][8]["statement"].replace("90%", "9%")
        audit = self.evaluate(result)
        self.assertIn("number_not_in_evidence", {item["code"] for item in audit.warnings})

    def test_no_source_text_explicitly_limits_recheck(self):
        audit = self.evaluate(with_source=False)
        self.assertIn("quotation_recheck_not_run", {item["code"] for item in audit.warnings})

    def test_custom_integer_status_does_not_force_canonical_fields(self):
        case = {
            "case_id": "custom-int",
            "output_contract": {"properties": {
                "case_id": {"type": "string"},
                "status": {"type": "integer"},
                "payload": {"type": "array"}
            }}
        }
        result = {"case_id": "custom-int", "status": 1, "payload": []}
        audit = self.evaluate(result, case=case, with_source=False)
        self.assertEqual([], audit.errors)

    def test_nested_required_contract_field_is_checked(self):
        case = {
            "case_id": "nested-contract",
            "output_contract": {"properties": {
                "case_id": {"type": "string"},
                "status": {"type": "string", "enum": ["done"]},
                "answer": {
                    "type": "object",
                    "required": ["score"],
                    "properties": {"score": {"type": "number"}}
                }
            }}
        }
        result = {"case_id": "nested-contract", "status": "done", "answer": {}}
        self.assertIn("missing_contract_field", self.codes(self.evaluate(result, case=case, with_source=False)))

    def test_contract_compatible_canonical_shape_runs_quote_check_without_version(self):
        result = copy.deepcopy(self.result)
        del result["schema_version"]
        result["assertions"][0]["evidence"][0]["quote"] = "This quotation is absent from the actual source."
        case = copy.deepcopy(self.case)
        del case["output_contract"]["properties"]["schema_version"]
        self.assertIn("quote_not_found", self.codes(self.evaluate(result, case=case)))

    def test_alias_only_without_version_still_runs_canonical_checks(self):
        result = copy.deepcopy(self.result)
        result["nanopublications"] = result.pop("assertions")
        del result["schema_version"]
        audit = self.evaluate(result, case=None)
        self.assertEqual([], audit.errors)
        self.assertEqual(21, len(audit.evidence_matches))

    def test_malformed_types_report_errors_without_crashing(self):
        mutations = ["status", "predicate", "support", "source_id", "location"]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                result = copy.deepcopy(self.result)
                if mutation == "status":
                    result["status"] = []
                elif mutation == "predicate":
                    result["assertions"][0]["predicate"] = []
                elif mutation == "support":
                    result["assertions"][0]["evidence"][0]["support"] = []
                elif mutation == "source_id":
                    result["assertions"][0]["evidence"][0]["source_id"] = []
                else:
                    result["assertions"][0]["evidence"][0]["location"] = None
                audit = self.evaluate(result)
                self.assertTrue(audit.errors)

    def test_exact_quote_page_mismatch_is_error(self):
        result = copy.deepcopy(self.result)
        result["assertions"][0]["evidence"][0]["location"]["page"] = 999
        self.assertIn("page_quote_mismatch", self.codes(self.evaluate(result)))

    def test_page_only_location_is_imprecise(self):
        result = copy.deepcopy(self.result)
        result["assertions"][0]["evidence"][0]["location"] = {"page": 1}
        self.assertIn("imprecise_location", self.codes(self.evaluate(result)))

    def test_empty_local_identifier_body_is_error(self):
        result = copy.deepcopy(self.result)
        result["assertions"][0]["identifier"] = "local:"
        self.assertIn("invalid_local_identifier", self.codes(self.evaluate(result)))

    def test_scientific_numeric_tokenizer_and_identifier_exclusion(self):
        self.assertEqual([], AUDIT_MODULE.NUMBER_RE.findall("PX-7"))
        self.assertEqual(["12e-3"], AUDIT_MODULE.NUMBER_RE.findall("value 12e-3"))
        self.assertEqual([".5"], AUDIT_MODULE.NUMBER_RE.findall("value .5"))
        self.assertEqual(["1,200"], AUDIT_MODULE.NUMBER_RE.findall("value 1,200"))

    def test_entity_suffix_does_not_satisfy_separate_numeric_value(self):
        result = copy.deepcopy(self.result)
        result["assertions"][8]["statement"] = result["assertions"][8]["statement"].replace("90%", "7%")
        audit = self.evaluate(result)
        self.assertIn("number_not_in_evidence", {item["code"] for item in audit.warnings})

    def test_preparer_block_index_is_enforced(self):
        with workspace_context("block-audit") as temporary:
            directory = Path(temporary)
            source_path = directory / "S001.txt"
            source_path.write_bytes(self.source_bytes)
            result = copy.deepcopy(self.result)
            evidence = result["assertions"][0]["evidence"][0]
            quote = evidence["quote"]
            start = self.source_text.index(quote)
            block_id = "S001-P0001-B0001"
            evidence["location"]["source_block_id"] = block_id
            block_index = {
                "schema_version": "nanopub-source-blocks/v1",
                "source_id": "S001",
                "extracted_text_sha256": hashlib.sha256(self.source_bytes).hexdigest(),
                "blocks": [{
                    "source_block_id": block_id,
                    "page": 1,
                    "char_start": start,
                    "char_end": start + len(quote),
                    "text": quote
                }]
            }
            (directory / "S001.blocks.json").write_text(json.dumps(block_index), encoding="utf-8")
            result_path = directory / "result.json"
            result_path.write_text(json.dumps(result), encoding="utf-8")
            command = [sys.executable, str(SCRIPT), "validate", "--result", str(result_path), "--source", "S001=" + str(source_path), "--report", str(directory / "report.json")]
            completed = subprocess.run(command, cwd=directory, capture_output=True, text=True)
            self.assertEqual(0, completed.returncode, completed.stdout + completed.stderr)
            block_index["blocks"][0]["source_block_id"] = "S001-P0001-B9999"
            (directory / "S001.blocks.json").write_text(json.dumps(block_index), encoding="utf-8")
            completed = subprocess.run(command, cwd=directory, capture_output=True, text=True)
            self.assertEqual(1, completed.returncode)
            report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
            self.assertIn("unknown_source_block", {item["code"] for item in report["errors"]})

    def test_frontmatter_and_nontrigger_boundary(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = text.split("---", 2)[1]
        keys = [line.split(":", 1)[0] for line in frontmatter.splitlines() if line.strip()]
        self.assertEqual(["name", "description"], keys)
        self.assertIn("Do not trigger", frontmatter)
        self.assertNotIn("C:\\Users", text)

    def test_cli_runs_from_unrelated_directory(self):
        with workspace_context("cli-positive") as temporary:
            report = Path(temporary) / "validation.json"
            command = [
                sys.executable,
                str(SCRIPT),
                "validate",
                "--result", str(ROOT / "examples" / "synthetic_result.json"),
                "--case", str(ROOT / "examples" / "synthetic_case.json"),
                "--source", "S001=" + str(ROOT / "examples" / "synthetic_source.txt"),
                "--report", str(report),
            ]
            completed = subprocess.run(command, cwd=temporary, capture_output=True, text=True)
            self.assertEqual(0, completed.returncode, completed.stderr)
            summary = json.loads(completed.stdout)
            self.assertTrue(summary["valid"])
            self.assertEqual(0, summary["warnings"])
            self.assertTrue(report.exists())

    def test_cli_invalid_json_returns_nonzero(self):
        with workspace_context("cli-invalid") as temporary:
            bad = Path(temporary) / "bad.json"
            bad.write_text("{not-json", encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(SCRIPT), "validate", "--result", str(bad)],
                cwd=temporary,
                capture_output=True,
                text=True,
            )
            self.assertEqual(2, completed.returncode)
            self.assertIn("Input error", completed.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
SCRIPT = BASE / "work" / "literature-evidence-notes" / "scripts" / "paper_notes.py"
if not SCRIPT.is_file():
    SCRIPT = BASE / "literature-evidence-notes" / "scripts" / "paper_notes.py"
DEFAULT_KEYS = (
    "paper_card", "section_notes", "knowledge_points", "notes_markdown", "notes_path", "source_index",
    "sources", "status", "status_reason", "uncertainties", "change_records",
)
HEADINGS = (
    "## 论文卡片", "## 原文章节与论证", "## 知识点清单", "## 限制、冲突与未报告",
    "## 检索与复用", "## 运行与变更",
)


class PaperNotesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "synthetic.txt"
        self.source.write_text(
            "Example Study\n\n"
            "Abstract\nThis study asks whether a synthetic counter works. The gap is the absence of a tested synthetic counter.\n\n"
            "2 Method\nThe synthetic sample contains 12 items. We count each item once.\n\n"
            "3 Results\nThe synthetic score was 1.5 units. We conclude the counter works for this sample. External validity was not tested.\n",
            encoding="utf-8",
        )
        self.index = self.root / "source_index.json"
        self.case_path = self.root / "case.json"
        self.result_path = self.root / "result.json"
        self.notes_path = self.root / "notes.md"
        self.case = {"case_id": "synthetic-demo", "output_contract": {"summary": {"type": "string"}}}
        self.case_path.write_text(json.dumps(self.case), encoding="utf-8")
        self.run_cli("index", "--input", str(self.source), "--output", str(self.index))
        index_data = json.loads(self.index.read_text(encoding="utf-8"))
        self.abstract = next(block for block in index_data["blocks"] if "asks whether" in block["text"])
        self.method = next(block for block in index_data["blocks"] if "12 items" in block["text"])
        self.finding = next(block for block in index_data["blocks"] if "1.5 units" in block["text"])
        abstract_id, method_id, finding_id = self.abstract["block_id"], self.method["block_id"], self.finding["block_id"]

        def note(item_id, text, anchor):
            return {"id": item_id, "text": text, "status": "reported", "anchors": [anchor]}

        self.result = {
            "case_id": "synthetic-demo",
            "summary": "A complete synthetic contract fixture.",
            "paper_card": {
                "metadata": {"title": "Example Study", "study_type": "synthetic methods test"},
                "research_question": [note("Q1", "Whether the synthetic counter works.", abstract_id)],
                "research_gap": [note("G1", "No tested synthetic counter was available.", abstract_id)],
                "data_and_materials": [note("D1", "The sample contains 12 items.", method_id)],
                "methods_and_conditions": [note("M1", "Each item is counted once.", method_id)],
                "main_findings": [note("F1", "The score was 1.5 units.", finding_id)],
                "conclusions": [note("C1", "The counter works for this sample only.", finding_id)],
                "author_limitations": [note("L1", "External validity was not tested.", finding_id)],
                "inferred_limitations": [],
                "reproducibility": [note("R1", "Count each item once.", method_id)],
            },
            "section_notes": [
                {"section_id": "sec-a", "title": "Abstract", "parent_id": None, "order": 1, "page_range": None, "coverage": "summarized", "purpose": "State the question and gap.", "items": [note("SA1", "The study asks whether its counter works.", abstract_id)], "transition": "The method follows."},
                {"section_id": "sec-2", "title": "2 Method", "parent_id": None, "order": 2, "page_range": None, "coverage": "summarized", "purpose": "Describe the sample and counting rule.", "items": [note("SM1", "Twelve items are each counted once.", method_id)], "transition": "The results follow."},
                {"section_id": "sec-3", "title": "3 Results", "parent_id": None, "order": 3, "page_range": None, "coverage": "summarized", "purpose": "Report the score and scope.", "items": [note("SR1", "The score was 1.5 units; external validity was not tested.", finding_id)], "transition": "Final section."},
            ],
            "knowledge_points": [
                {"id": "K1", "term": "synthetic score", "aliases": [], "type": "finding", "statement": "The synthetic score was 1.5 units.", "conditions": "This synthetic sample only.", "anchors": [finding_id], "tags": ["synthetic", "score"]}
            ],
            "notes_markdown": "notes.md",
            "notes_path": "notes.md",
            "source_index": "source_index.json",
            "sources": [
                {"evidence_id": "E1", "source_id": "S1", "block_id": abstract_id, "pdf_page": None, "printed_page": None, "section_path": ["Abstract"], "locator": "text segment 1, abstract", "evidence_type": "text", "quote": "This study asks whether a synthetic counter works.", "supports": ["Q1", "G1", "SA1"]},
                {"evidence_id": "E2", "source_id": "S1", "block_id": method_id, "pdf_page": None, "printed_page": None, "section_path": ["2 Method"], "locator": "text segment 1, method block", "evidence_type": "text", "quote": "The synthetic sample contains 12 items.", "supports": ["D1", "M1", "R1", "SM1"]},
                {"evidence_id": "E3", "source_id": "S1", "block_id": finding_id, "pdf_page": None, "printed_page": None, "section_path": ["3 Results"], "locator": "text segment 1, results block", "evidence_type": "text", "quote": "The synthetic score was 1.5 units.", "supports": ["F1", "C1", "L1", "SR1", "K1"]},
            ],
            "status": "success",
            "status_reason": "All synthetic sections and required card fields were processed.",
            "uncertainties": [],
            "change_records": [{"stage": "index", "action": "created synthetic fixture", "status": "done"}],
        }
        self.write_result(self.result)

    def tearDown(self):
        self.temporary.cleanup()

    def run_cli(self, *arguments):
        return subprocess.run([sys.executable, str(SCRIPT), *arguments], capture_output=True, text=True, encoding="utf-8")

    def write_result(self, result):
        self.result_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        completed = self.run_cli("render", "--case", str(self.case_path), "--result", str(self.result_path), "--output", str(self.notes_path))
        if completed.returncode != 0:
            raise AssertionError(completed.stdout + completed.stderr)

    def convert_to_core_first(self):
        card = self.result["paper_card"]
        for optional in ("research_gap", "inferred_limitations", "reproducibility"):
            card.pop(optional, None)
        lightweight = []
        for section in self.result["section_notes"]:
            lightweight.append({
                "section_id": section["section_id"], "title": section["title"],
                "order": section["order"], "coverage": "summarized",
                "summary": " ".join(item["text"] for item in section["items"]),
                "anchors": list(section["items"][0]["anchors"]),
            })
        self.result["section_notes"] = lightweight
        self.result["knowledge_points"] = []
        self.result["change_records"] = []
        for source in self.result["sources"]:
            source["supports"] = []
        self.result_path.write_text(json.dumps(self.result, ensure_ascii=False), encoding="utf-8")
        completed = self.run_cli("relink", "--case", str(self.case_path), "--result", str(self.result_path), "--output", str(self.result_path))
        self.assert_pass(completed)
        self.result = json.loads(self.result_path.read_text(encoding="utf-8"))
        self.write_result(self.result)

    def audit(self, use_index=True, output=None):
        arguments = ["audit", "--case", str(self.case_path), "--result", str(self.result_path)]
        if use_index:
            arguments += ["--index", str(self.index)]
        if output:
            arguments += ["--output", str(output)]
        return self.run_cli(*arguments)

    def assert_pass(self, completed):
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_positive_complete_contract_and_backlinks(self):
        completed = self.audit()
        self.assert_pass(completed)
        report = json.loads(completed.stdout)
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["counts"]["unique_blocks"], 4)
        self.assertGreaterEqual(report["counts"]["claims"], 12)

    def test_renderer_produces_complete_notes(self):
        completed = self.run_cli("render", "--case", str(self.case_path), "--result", str(self.result_path), "--output", str(self.notes_path))
        self.assert_pass(completed)
        text = self.notes_path.read_text(encoding="utf-8")
        self.assertIn("## 来源台账", text)
        self.assertIn("The synthetic score was 1.5 units.", text)
        self.assert_pass(self.audit())

    def test_missing_contract_field_fails(self):
        del self.result["summary"]
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)

    def test_wrong_contract_type_and_shorthand_fail(self):
        for specification in ({"type": "string"}, "string"):
            self.case["output_contract"] = {"summary": specification}
            self.case_path.write_text(json.dumps(self.case), encoding="utf-8")
            self.result["summary"] = ["wrong"]
            self.write_result(self.result)
            self.assertNotEqual(self.audit().returncode, 0)

    def test_unknown_contract_type_warns_without_false_pass_claim(self):
        self.case["output_contract"] = {"summary": {"type": "strnig"}}
        self.case_path.write_text(json.dumps(self.case), encoding="utf-8")
        completed = self.audit()
        self.assert_pass(completed)
        self.assertIn("not machine-verified", completed.stdout)

    def test_case_id_mismatch_fails(self):
        self.result["case_id"] = "other"
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)

    def test_unknown_and_malformed_anchors_fail(self):
        for anchor in ("S1#p0001-b999", "S1#p0001-b99", ""):
            self.result["knowledge_points"][0]["anchors"] = [anchor]
            self.write_result(self.result)
            self.assertNotEqual(self.audit().returncode, 0)

    def test_quote_mismatch_fails(self):
        self.result["sources"][0]["quote"] = "This sentence is absent."
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)

    def test_empty_source_ledger_fails(self):
        self.result["sources"] = []
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)

    def test_nonreciprocal_backlink_fails(self):
        self.result["sources"][2]["supports"].remove("K1")
        self.write_result(self.result)
        completed = self.audit()
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("reciprocal", completed.stdout)

    def test_unknown_supports_id_fails(self):
        self.result["sources"][0]["supports"].append("UNKNOWN")
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)

    def test_not_reported_requires_matching_uncertainty(self):
        item = {"id": "N1", "text": "Not reported.", "status": "not_reported", "anchors": []}
        self.result["paper_card"]["inferred_limitations"] = [item]
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)
        self.result["uncertainties"] = [{"item_id": "N1", "reason": "The supplied synthetic text does not report this field.", "scope": "all supplied blocks"}]
        self.write_result(self.result)
        self.assert_pass(self.audit())

    def test_partial_known_scope_does_not_force_uncertainty(self):
        self.result["status"] = "partial"
        self.result["status_reason"] = "Only the user-requested fields were required in this run."
        self.write_result(self.result)
        self.assert_pass(self.audit())

    def test_partial_without_reason_fails(self):
        self.result["status"] = "partial"
        self.result["status_reason"] = ""
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)

    def test_unresolved_section_requires_partial_and_uncertainty(self):
        section = self.result["section_notes"][2]
        section["coverage"] = "unresolved"
        section["exclusion_reason"] = "The results page was not readable."
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)
        self.result["status"] = "partial"
        self.result["uncertainties"] = [{"item_id": "sec-3", "reason": "Results page unreadable.", "handoff": "Inspect text segment 1 manually."}]
        self.write_result(self.result)
        self.assert_pass(self.audit())

    def test_visual_evidence_may_have_null_quote(self):
        index_data = json.loads(self.index.read_text(encoding="utf-8"))
        for block in index_data["blocks"]:
            block["pdf_page"] = 1
        self.index.write_text(json.dumps(index_data), encoding="utf-8")
        for source in self.result["sources"]:
            source["pdf_page"] = 1
        self.result["sources"][2]["evidence_type"] = "visual"
        self.result["sources"][2]["quote"] = None
        self.result["sources"][2]["locator"] = "Figure 1, left panel"
        self.write_result(self.result)
        self.assert_pass(self.audit())

    def test_visual_evidence_without_physical_page_fails(self):
        self.result["sources"][2]["evidence_type"] = "visual"
        self.result["sources"][2]["quote"] = None
        self.result["sources"][2]["locator"] = "Figure 1, left panel"
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)

    def test_front_matter_may_have_empty_section_path(self):
        self.result["sources"][0]["section_path"] = []
        self.result["sources"][0]["locator"] = "Title page, abstract"
        self.write_result(self.result)
        self.assert_pass(self.audit())

    def test_incompatible_original_contract_uses_structured_notes(self):
        extension = {key: self.result.pop(key) for key in DEFAULT_KEYS}
        self.result["paper_card"] = "Original contract requires a string here."
        self.result["structured_notes"] = extension
        self.case["output_contract"] = {"summary": "string", "paper_card": "string"}
        self.case_path.write_text(json.dumps(self.case), encoding="utf-8")
        self.write_result(self.result)
        self.assert_pass(self.audit())
        self.assert_pass(self.run_cli("render", "--case", str(self.case_path), "--result", str(self.result_path), "--output", str(self.notes_path)))

    def test_bad_types_return_structured_audit_not_traceback(self):
        self.result["status"] = "partial"
        self.result["status_reason"] = 7
        self.result["source_index"] = {"unexpected": 1}
        self.write_result(self.result)
        output = self.root / "audit.json"
        completed = self.audit(use_index=False, output=output)
        self.assertNotEqual(completed.returncode, 0)
        self.assertNotIn("Traceback", completed.stderr)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["status"], "failed")

    def test_placeholder_title_is_not_an_error_and_todo_is_warning(self):
        self.result["paper_card"]["metadata"]["title"] = "A Placeholder Study"
        self.result["summary"] = "TODO"
        self.write_result(self.result)
        completed = self.audit()
        self.assert_pass(completed)
        self.assertIn("possible placeholder", completed.stdout)

    def test_missing_notes_fails(self):
        self.notes_path.unlink()
        self.assertNotEqual(self.audit().returncode, 0)

    def test_missing_input_returns_nonzero(self):
        completed = self.run_cli("index", "--input", str(self.root / "absent.pdf"), "--output", str(self.root / "x.json"))
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("does not exist", completed.stderr)

    def test_plain_text_page_semantics_are_explicit(self):
        data = json.loads(self.index.read_text(encoding="utf-8"))
        self.assertIsNone(data["blocks"][0]["pdf_page"])
        self.assertTrue(any("not a verified PDF page" in item for item in data["warnings"]))

    def test_properties_and_field_list_contracts(self):
        for contract in ({"type": "object", "properties": {"summary": {"type": "string"}}}, {"fields": [{"name": "summary", "type": "string"}]}):
            self.case["output_contract"] = contract
            self.case_path.write_text(json.dumps(self.case), encoding="utf-8")
            self.assert_pass(self.audit())

    def test_large_duplicate_lines_keep_monotonic_ranges(self):
        source = self.root / "large.txt"
        source.write_text("\n".join(["Repeated line with a stable address."] * 100), encoding="utf-8")
        output = self.root / "large.json"
        self.assert_pass(self.run_cli("index", "--input", str(source), "--output", str(output)))
        blocks = json.loads(output.read_text(encoding="utf-8"))["blocks"]
        previous_end = 0
        for block in blocks:
            self.assertGreater(block["line_start"], previous_end)
            self.assertLessEqual(block["line_start"], block["line_end"])
            previous_end = block["line_end"]

    def test_block_1001_is_a_valid_anchor(self):
        source = self.root / "many.txt"
        source.write_text("\n\n".join(f"Paragraph {number}." for number in range(1001)), encoding="utf-8")
        output = self.root / "many.json"
        self.assert_pass(self.run_cli("index", "--input", str(source), "--output", str(output)))
        last = json.loads(output.read_text(encoding="utf-8"))["blocks"][-1]["block_id"]
        self.assertTrue(last.endswith("b1001"))
        spec = importlib.util.spec_from_file_location("paper_notes", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertIsNotNone(module.ANCHOR_FULL.fullmatch(last))

    def test_two_source_merge_preserves_both_backlinks(self):
        second = self.root / "second.txt"
        second.write_text("Second Study\n\n2 Method\nThe second sample has 7 items.\n", encoding="utf-8")
        second_index = self.root / "S2.json"
        self.assert_pass(self.run_cli("index", "--input", str(second), "--output", str(second_index), "--source-id", "S2"))
        merged = self.root / "merged.json"
        self.assert_pass(self.run_cli("merge-index", "--inputs", str(self.index), str(second_index), "--output", str(merged)))
        second_data = json.loads(second_index.read_text(encoding="utf-8"))
        block = next(item for item in second_data["blocks"] if "7 items" in item["text"])
        self.result["paper_card"]["data_and_materials"].append({"id": "D2", "text": "The second sample has 7 items.", "status": "reported", "anchors": [block["block_id"]]})
        self.result["sources"].append({"evidence_id": "E4", "source_id": "S2", "block_id": block["block_id"], "pdf_page": None, "printed_page": None, "section_path": ["2 Method"], "locator": "second text, method", "evidence_type": "text", "quote": "The second sample has 7 items.", "supports": ["D2"]})
        self.write_result(self.result)
        self.index = merged
        self.assert_pass(self.audit())
        merged_data = json.loads(merged.read_text(encoding="utf-8"))
        self.assertEqual(len(merged_data["documents"]), 2)
        self.assertEqual(len({block["source_id"] for block in merged_data["blocks"]}), 2)

    def test_extra_empty_structured_notes_does_not_shadow_top_level(self):
        self.result["structured_notes"] = {}
        self.write_result(self.result)
        self.assertIn("The synthetic score was 1.5 units.", self.notes_path.read_text(encoding="utf-8"))
        self.assert_pass(self.audit())

    def test_extension_container_collision_is_lossless(self):
        original = copy.deepcopy(self.result)
        extension = {key: self.result.pop(key) for key in DEFAULT_KEYS}
        self.result["paper_card"] = "Original card string."
        self.result["structured_notes"] = "Original container string."
        self.result["_structured_notes"] = extension
        self.case["output_contract"] = {"summary": "string", "paper_card": "string", "structured_notes": "string"}
        self.case_path.write_text(json.dumps(self.case), encoding="utf-8")
        self.write_result(self.result)
        self.assert_pass(self.audit())
        self.assertEqual(self.result["structured_notes"], "Original container string.")
        self.result = original

    def test_nullable_original_field_with_actual_null_uses_extension(self):
        extension = {key: self.result.pop(key) for key in DEFAULT_KEYS}
        self.result["paper_card"] = None
        self.result["structured_notes"] = extension
        self.case["output_contract"] = {"summary": "string", "paper_card": {"type": ["object", "null"]}}
        self.case_path.write_text(json.dumps(self.case), encoding="utf-8")
        self.write_result(self.result)
        self.assert_pass(self.audit())
        self.assertIsNone(self.result["paper_card"])

    def test_empty_claim_text_and_missing_knowledge_fields_fail(self):
        original = copy.deepcopy(self.result)
        mutations = (
            lambda value: value["paper_card"]["data_and_materials"][0].update(text=""),
            lambda value: value["knowledge_points"][0].pop("term"),
            lambda value: value["knowledge_points"][0].update(statement=""),
            lambda value: value["knowledge_points"][0].update(status="uncertain"),
        )
        for mutate in mutations:
            self.result = copy.deepcopy(original)
            mutate(self.result)
            self.write_result(self.result)
            self.assertNotEqual(self.audit().returncode, 0)
        self.result = original

    def test_empty_shell_notes_fail(self):
        self.notes_path.write_text("\n\n".join(HEADINGS), encoding="utf-8")
        self.assertNotEqual(self.audit().returncode, 0)

    def test_bad_section_path_fails_audit_without_render_crash(self):
        self.result["sources"][0]["section_path"] = [{"not": "a string"}]
        self.write_result(self.result)
        self.assertNotEqual(self.audit().returncode, 0)

    def test_bad_merge_block_has_no_traceback(self):
        second = self.root / "bad-index.json"
        data = json.loads(self.index.read_text(encoding="utf-8"))
        data["blocks"][0] = "not an object"
        second.write_text(json.dumps(data), encoding="utf-8")
        completed = self.run_cli("merge-index", "--inputs", str(second), "--output", str(self.root / "bad-merge.json"))
        self.assertNotEqual(completed.returncode, 0)
        self.assertNotIn("Traceback", completed.stderr)

    def test_relink_populates_supports_from_anchors(self):
        for source in self.result["sources"]:
            source["supports"] = []
        self.write_result(self.result)
        completed = self.run_cli("relink", "--case", str(self.case_path), "--result", str(self.result_path), "--output", str(self.result_path))
        self.assert_pass(completed)
        self.result = json.loads(self.result_path.read_text(encoding="utf-8"))
        self.assertTrue(all(source["supports"] for source in self.result["sources"]))
        self.write_result(self.result)
        self.assert_pass(self.audit())

    def test_text_evidence_fallback_without_index(self):
        mapping = {}
        for source in self.result["sources"]:
            mapping[source["block_id"]] = source["evidence_id"]
            source["block_id"] = None
            source["pdf_page"] = 1
        def replace_anchors(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key == "anchors" and isinstance(item, list):
                        value[key] = [mapping.get(anchor, anchor) for anchor in item]
                    else:
                        replace_anchors(item)
            elif isinstance(value, list):
                for item in value:
                    replace_anchors(item)
        replace_anchors(self.result["paper_card"])
        replace_anchors(self.result["section_notes"])
        replace_anchors(self.result["knowledge_points"])
        self.result["source_index"] = None
        self.write_result(self.result)
        self.assert_pass(self.audit(use_index=False))

    def test_core_first_success_without_knowledge_or_extended_card(self):
        self.convert_to_core_first()
        completed = self.audit()
        self.assert_pass(completed)
        report = json.loads(completed.stdout)
        self.assertEqual(report["counts"]["knowledge_points"], 0)
        self.assertEqual(report["counts"]["sections"], 3)
        text = self.notes_path.read_text(encoding="utf-8")
        self.assertNotIn("## 知识点清单", text)
        self.assertNotIn("## 运行与变更", text)

    def test_core_first_relink_supports_lightweight_sections(self):
        self.convert_to_core_first()
        result = json.loads(self.result_path.read_text(encoding="utf-8"))
        supports = {claim for source in result["sources"] for claim in source["supports"]}
        for section in result["section_notes"]:
            self.assertIn(section["section_id"], supports)
        self.assert_pass(self.audit())

    def test_lightweight_summary_requires_text_and_anchors(self):
        self.convert_to_core_first()
        baseline = copy.deepcopy(self.result)
        for mutation in (
            lambda value: value["section_notes"][0].update(summary=""),
            lambda value: value["section_notes"][0].update(anchors=[]),
            lambda value: value["section_notes"][0].pop("anchors"),
        ):
            self.result = copy.deepcopy(baseline)
            mutation(self.result)
            self.write_result(self.result)
            self.assertNotEqual(self.audit().returncode, 0)

    def test_manual_core_notes_need_not_repeat_internal_claim_ids(self):
        self.convert_to_core_first()
        text = self.notes_path.read_text(encoding="utf-8")
        claim_ids = ["Q1", "D1", "M1", "F1", "C1", "L1"] + [section["section_id"] for section in self.result["section_notes"]]
        for claim_id in claim_ids:
            text = text.replace(claim_id, "")
        self.notes_path.write_text(text, encoding="utf-8")
        saved = json.loads(self.result_path.read_text(encoding="utf-8"))
        saved["notes_markdown"] = text
        self.result_path.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
        self.assert_pass(self.audit())

    def test_success_still_requires_core_scientific_fields(self):
        self.convert_to_core_first()
        self.result["paper_card"]["main_findings"] = []
        self.write_result(self.result)
        completed = self.audit()
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("main_findings", completed.stdout)

    def test_render_embeds_exact_inline_markdown_by_default(self):
        saved = json.loads(self.result_path.read_text(encoding="utf-8"))
        notes = self.notes_path.read_text(encoding="utf-8")
        self.assertEqual(saved["notes_path"], "notes.md")
        self.assertEqual(saved["notes_markdown"], notes)
        self.assertIn("## 论文卡片", saved["notes_markdown"])
        self.assert_pass(self.audit())

    def test_explicit_path_contract_preserves_path(self):
        self.case["output_contract"]["notes_markdown"] = {"type": "string", "description": "Path to the Markdown notes file"}
        self.case_path.write_text(json.dumps(self.case), encoding="utf-8")
        self.write_result(self.result)
        saved = json.loads(self.result_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["notes_markdown"], "notes.md")
        self.assertEqual(saved["notes_path"], "notes.md")
        self.assert_pass(self.audit())

    def test_inline_contract_rejects_path_only_and_mismatched_content(self):
        self.case["output_contract"]["notes_markdown"] = {"type": "string", "description": "Complete Markdown content of the notes"}
        self.case_path.write_text(json.dumps(self.case), encoding="utf-8")
        self.write_result(self.result)
        baseline = json.loads(self.result_path.read_text(encoding="utf-8"))
        for invalid in ("notes.md", baseline["notes_markdown"] + "\nUnsynchronized sentence.\n"):
            candidate = copy.deepcopy(baseline)
            candidate["notes_markdown"] = invalid
            self.result_path.write_text(json.dumps(candidate, ensure_ascii=False), encoding="utf-8")
            completed = self.audit()
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("inline notes_markdown", completed.stdout)

    def test_legacy_path_without_notes_path_remains_readable(self):
        saved = json.loads(self.result_path.read_text(encoding="utf-8"))
        saved["notes_markdown"] = "notes.md"
        saved.pop("notes_path", None)
        self.result_path.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
        completed = self.audit()
        self.assert_pass(completed)
        self.assertIn("legacy notes_markdown path", completed.stdout)

    def test_numeric_coverage_warning_for_overbroad_quote(self):
        finding_source = self.result["sources"][2]
        finding_source["quote"] = "External validity was not tested."
        self.write_result(self.result)
        completed = self.audit()
        self.assert_pass(completed)
        self.assertIn("numeric tokens not visible", completed.stdout)
        self.assertIn("paper_card.main_findings", completed.stdout)

    def test_missing_material_returns_honest_not_determinable(self):
        self.result["paper_card"] = {"metadata": {}, **{key: [] for key in ("research_question", "research_gap", "data_and_materials", "methods_and_conditions", "main_findings", "conclusions", "author_limitations", "inferred_limitations", "reproducibility")}}
        self.result["section_notes"] = []
        self.result["knowledge_points"] = []
        self.result["sources"] = []
        self.result["source_index"] = None
        self.result["status"] = "not_determinable"
        self.result["status_reason"] = "The referenced paper was not supplied; no scientific fields were inferred."
        self.result["uncertainties"] = [{"item_id": "document", "reason": "Missing source material.", "handoff": "Provide the paper PDF or readable text."}]
        self.write_result(self.result)
        self.assert_pass(self.audit(use_index=False))


if __name__ == "__main__":
    unittest.main()

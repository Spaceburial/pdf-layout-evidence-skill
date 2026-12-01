import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_ROOT = ROOT / "literature-translation" / "scripts"
TEST_ROOT = ROOT / "test-runs" / "v3"
sys.path.insert(0, str(SCRIPT_ROOT))
import translation_io as IO
import translation_audit as AUDIT
import compare_runs as COMPARE


class TranslationV3Tests(unittest.TestCase):
    def setUp(self):
        self.root = TEST_ROOT / self._testMethodName
        if self.root.exists():
            if self.root.parent != TEST_ROOT:
                raise RuntimeError("unsafe test cleanup path")
            shutil.rmtree(self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.case = self.root / "case.json"
        self.case.write_text(json.dumps({"case_id": "SYNTH", "output_contract": {}}), encoding="utf-8")

    def prepare(self, text, name="paper.txt"):
        source = self.root / name
        source.write_text(text, encoding="utf-8")
        work = self.root / "work"
        self.assertEqual(IO.main(["prepare", "--case", str(self.case), "--source", str(source), "--output-dir", str(work)]), 0)
        return source, work

    def test_reference_initials_and_literal_supplementary_marker(self):
        _, work = self.prepare("References\n\n[1] Smith, J. A. Example. Phys. Rev. Lett. 1, 2 (2020).\n\n[S1] Supplementary reference.")
        segments = IO.read_jsonl(work / "segments.jsonl")
        blocks = IO.read_json(work / "source-map.json")["blocks"]
        self.assertEqual([item["kind"] for item in segments], ["heading", "reference", "reference"])
        self.assertEqual(IO.marker_ids(segments[1]["source"], "S"), ["S1"])
        self.assertEqual(IO.marker_ids(segments[2]["source"], "S"), ["S1"])
        self.assertIn(r"\[S1]", segments[2]["source"])
        self.assertEqual(AUDIT.normalized_text(segments[2]["source"]), blocks[2]["text"])
        source = self.root / "paper.txt"
        info = [{"path": str(source.resolve()), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]
        errors, _, _ = AUDIT.audit_source_map(IO.read_json(work / "source-map.json"), segments, IO.read_json(work / "result-base.json")["coverage"], "SYNTH", info)
        self.assertEqual(errors, [])

    def test_escaped_supplementary_citation_is_preserved(self):
        value = {"id": "P0001", "source": r"[S1] See \[S1], \[S1,S2], and \[S3–S4].", "translation": r"[T1] 见 \[S1]、\[S1,S2] 和 \[S3–S4]。", "alignment": {"S1": ["T1"]}, "status": "translated", "rationale": "保留补充引文"}
        errors, _, _ = AUDIT.audit_segments([value], [])
        self.assertNotIn("citations", {item["check"] for item in errors})
        value["translation"] = "[T1] 未保留引文。"
        errors, _, _ = AUDIT.audit_segments([value], [])
        self.assertIn("citations", {item["check"] for item in errors})

    def test_verified_cross_page_dehyphenation_and_hard_hyphen(self):
        _, work = self.prepare("Experi-\fmental\n\nTemperature-\ndependent")
        segments_path = work / "segments.jsonl"
        base_path = work / "result-base.json"
        segments = IO.read_jsonl(segments_path)
        self.assertIn("Temperature- dependent", segments[2]["source"])
        self.assertEqual(IO.main(["merge", "--segments", str(segments_path), "--result-base", str(base_path), "--segment-id", "P0001", "--segment-id", "P0002", "--boundary-action", "dehyphenate", "--verified"]), 0)
        merged = IO.read_jsonl(segments_path)
        self.assertEqual(merged[0]["source"], "[S1] Experimental")
        self.assertEqual(merged[0]["boundary_operations"][0]["action"], "dehyphenate")
        source_map = IO.read_json(work / "source-map.json")
        source = self.root / "paper.txt"
        info = [{"path": str(source.resolve()), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]
        errors, _, _ = AUDIT.audit_source_map(source_map, merged, IO.read_json(base_path)["coverage"], "SYNTH", info)
        self.assertEqual(errors, [])

    def test_nondefault_boundary_requires_verification(self):
        _, work = self.prepare("Experi-\fmental")
        path = work / "segments.jsonl"
        before = path.read_bytes()
        code = IO.main(["merge", "--segments", str(path), "--result-base", str(work / "result-base.json"), "--segment-id", "P0001", "--segment-id", "P0002", "--boundary-action", "dehyphenate"])
        self.assertEqual(code, 1)
        self.assertEqual(path.read_bytes(), before)

    def test_unrelated_glossary_does_not_invalidate_review(self):
        value = {"id": "P0001", "source": "[S1] Alpha occurs.", "translation": "[T1] 甲发生。", "alignment": {"S1": ["T1"]}}
        alpha = {"source_term": "alpha", "target_term": "甲", "aliases": [], "sense": "测试", "status": "locked", "source_ids": ["P0001"], "rationale": "合成"}
        original = {"entries": [alpha], "changes": []}
        old_hash = IO.review_hash(value, original)
        unrelated = dict(alpha, source_term="gamma", target_term="丙", source_ids=["P9999"])
        with_unrelated = {"entries": [alpha, unrelated], "changes": [{"source_term": "gamma", "old_target": "丙", "new_target": "丁", "reason": "无关段", "updated_segment_ids": ["P9999"]}]}
        self.assertEqual(IO.review_hash(value, with_unrelated), old_hash)
        self.assertEqual(AUDIT.review_hash(value, with_unrelated), old_hash)
        changed = {"entries": [dict(alpha, target_term="阿尔法")], "changes": []}
        self.assertNotEqual(IO.review_hash(value, changed), old_hash)

    def test_zero_text_page_requires_then_accepts_visual_resolution(self):
        source, work = self.prepare("Page one body.\f\fPage three body.")
        base_path = work / "result-base.json"
        base = IO.read_json(base_path)
        self.assertEqual(base["coverage"]["pages_in_scope"], [1, 2, 3])
        self.assertEqual(IO.read_json(work / "source-map.json")["page_ledger"][1]["status"], "no_text_layer")
        glossary_path = work / "glossary.json"
        segments_path = work / "segments.jsonl"
        prepared = IO.read_jsonl(segments_path)
        IO.atomic_json(work / "batch.json", {"items": [{"id": item["id"], "translation": "[T1] 正文。", "rationale": "合成"} for item in prepared]})
        self.assertEqual(IO.main(["apply", "--segments", str(segments_path), "--batch", str(work / "batch.json"), "--result-base", str(base_path)]), 0)
        base = IO.read_json(base_path)
        base["coverage"]["reading_order_checked"] = True
        IO.atomic_json(base_path, base)
        self.assertEqual(IO.main(["review", "--segments", str(segments_path), "--glossary", str(glossary_path), "--result-base", str(base_path), "--all-translated", "--checks", *sorted(AUDIT.REVIEW_CHECKS), "--complete"]), 0)
        args = ["--case", str(self.case), "--segments", str(segments_path), "--glossary", str(glossary_path), "--result-base", str(base_path), "--source-map", str(work / "source-map.json"), "--source", str(source), "--output-dir", str(self.root / "final")]
        self.assertEqual(AUDIT.main(args), 0)
        result = IO.read_json(self.root / "final" / "result.json")
        self.assertEqual(result["status"], "partial")
        self.assertTrue(any("页面" in item for item in result["uncertainty"]))
        base = IO.read_json(base_path)
        base["coverage"]["page_reviews"][0].update({"resolved": True, "resolution": "blank_page", "evidence": "已渲染第2页并确认为空白"})
        for exclusion in base["coverage"]["excluded_blocks"]:
            if exclusion.get("pages") == [2]:
                exclusion.update({"exclusion_type": "blank_page", "verified": True})
        IO.atomic_json(base_path, base)
        self.assertEqual(AUDIT.main(args), 0)
        self.assertEqual(IO.read_json(self.root / "final" / "result.json")["status"], "success")

    def test_table_like_rows_are_preserved(self):
        _, work = self.prepare("Results\n\nSample  Value\nA  5\nB  10\n\nBody text.")
        segments = IO.read_jsonl(work / "segments.jsonl")
        self.assertEqual(segments[1]["kind"], "table")
        self.assertIn("Sample Value\nA 5\nB 10", segments[1]["source"])

    def test_successive_merge_preserves_boundary_history(self):
        _, work = self.prepare("Experi-\fmental results.\fNext paragraph.")
        segments_path = work / "segments.jsonl"
        base_path = work / "result-base.json"
        self.assertEqual(IO.main(["merge", "--segments", str(segments_path), "--result-base", str(base_path), "--segment-id", "P0001", "--segment-id", "P0002", "--boundary-action", "dehyphenate", "--verified"]), 0)
        self.assertEqual(IO.main(["merge", "--segments", str(segments_path), "--result-base", str(base_path), "--segment-id", "P0001", "--segment-id", "P0003"]), 0)
        merged = IO.read_jsonl(segments_path)
        self.assertEqual(len(merged[0]["source_block_ids"]), 3)
        self.assertEqual(len(merged[0]["boundary_operations"]), 2)
        self.assertEqual([item["action"] for item in merged[0]["boundary_operations"]], ["dehyphenate", "space"])
        source = self.root / "paper.txt"
        info = [{"path": str(source.resolve()), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]
        errors, _, _ = AUDIT.audit_source_map(IO.read_json(work / "source-map.json"), merged, IO.read_json(base_path)["coverage"], "SYNTH", info)
        self.assertEqual(errors, [])

    def test_ocr_resolution_cannot_leave_unresolved_page_exclusion(self):
        _, work = self.prepare("Page one body.\f\fPage three body.")
        segments = IO.read_jsonl(work / "segments.jsonl")
        base = IO.read_json(work / "result-base.json")
        base["coverage"]["page_reviews"][0].update({"resolved": True, "resolution": "ocr_text_added", "evidence": "声称已OCR"})
        source = self.root / "paper.txt"
        info = [{"path": str(source.resolve()), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]
        errors, _, _ = AUDIT.audit_source_map(IO.read_json(work / "source-map.json"), segments, base["coverage"], "SYNTH", info)
        self.assertTrue(any("OCR" in item["message"] and "源块" in item["message"] for item in errors))
        recovered = self.root / "recovered.txt"
        recovered.write_text("Recovered OCR body.", encoding="utf-8")
        recovered_work = self.root / "recovered-work"
        self.assertEqual(IO.main(["prepare", "--case", str(self.case), "--source", str(recovered), "--output-dir", str(recovered_work)]), 0)
        recovered_base = IO.read_json(recovered_work / "result-base.json")
        recovered_base["coverage"]["page_reviews"] = [{"document_id": "D001", "page": 1, "resolved": True, "resolution": "ocr_text_added", "evidence": "OCR文本已重准备"}]
        recovered_base["coverage"]["excluded_blocks"].append({"document_id": "D001", "pages": [1], "reason": "旧未解决状态", "exclusion_type": "unresolved_page", "verified": False})
        recovered_info = [{"path": str(recovered.resolve()), "sha256": hashlib.sha256(recovered.read_bytes()).hexdigest()}]
        errors, _, _ = AUDIT.audit_source_map(IO.read_json(recovered_work / "source-map.json"), IO.read_jsonl(recovered_work / "segments.jsonl"), recovered_base["coverage"], "SYNTH", recovered_info)
        self.assertTrue(any("OCR" in item["message"] and "排除" in item["message"] for item in errors))

    def test_internal_sentence_marker_is_not_counted_as_s1_term(self):
        value = {"id": "P0001", "source": "[S1] The S1 state is stable.", "translation": "[T1] S1 状态稳定。", "alignment": {"S1": ["T1"]}, "status": "translated", "rationale": "保留状态名称"}
        entries = [{"source_term": "S1", "target_term": "S1", "aliases": [], "sense": "激发态", "status": "locked", "source_ids": ["P0001"], "rationale": "合成光化学"}]
        errors, _, _ = AUDIT.audit_segments([value], entries)
        self.assertNotIn("terminology", {item["check"] for item in errors})
        other = {"id": "P0002", "source": "[S1] Another state is discussed.", "translation": "[T1] 讨论另一状态。", "alignment": {"S1": ["T1"]}}
        glossary = {"entries": entries, "changes": []}
        self.assertEqual(IO.relevant_glossary(other, glossary)["entries"], [])
        self.assertEqual(AUDIT.relevant_glossary(other, glossary)["entries"], [])

    def test_comparison_rejects_missing_or_duplicate_source_entries(self):
        baseline = {"case_id": "SYNTH", "sources": [{"path": "a.pdf", "sha256": "a"}, {"path": "extra.pdf"}], "audit_summary": {}, "coverage": {}}
        candidate = {"case_id": "SYNTH", "sources": [{"path": "a.pdf", "sha256": "a"}], "audit_summary": {}, "coverage": {}}
        self.assertFalse(COMPARE.compare(baseline, candidate)["fair_input_match"])
        baseline["sources"] = [{"path": "a.pdf", "sha256": "a"}, {"path": "a-copy.pdf", "sha256": "a"}]
        self.assertFalse(COMPARE.compare(baseline, candidate)["fair_input_match"])

    def test_comparison_requires_same_source_and_preserves_missing(self):
        baseline = {"case_id": "SYNTH", "sources": [{"sha256": "a"}], "audit_summary": {"segments_translated": 0, "errors": 2}, "coverage": {}}
        candidate = {"case_id": "SYNTH", "sources": [{"sha256": "a"}], "audit_summary": {"segments_translated": 1, "errors": 0}, "coverage": {}, "elapsed_seconds": 12.0}
        report = COMPARE.compare(baseline, candidate)
        self.assertTrue(report["fair_input_match"])
        self.assertEqual(report["deltas_candidate_minus_baseline"]["segments_translated"], 1)
        self.assertEqual(report["deltas_candidate_minus_baseline"]["errors"], -2)
        self.assertIsNone(report["deltas_candidate_minus_baseline"]["elapsed_seconds"])
        self.assertIsNone(report["semantic_accuracy"])
        candidate["sources"] = [{"sha256": "b"}]
        self.assertFalse(COMPARE.compare(baseline, candidate)["fair_input_match"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

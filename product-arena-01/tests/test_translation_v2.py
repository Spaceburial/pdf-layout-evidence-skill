import hashlib
import importlib.util
import json
import shutil
import unittest
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
TEST_ROOT = WORKSPACE / "test-runs" / "v2"
TEST_ROOT.mkdir(parents=True, exist_ok=True)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


AUDIT = load("translation_audit_v2_tests", WORKSPACE / "literature-translation" / "scripts" / "translation_audit.py")
IO = load("translation_io_v2_tests", WORKSPACE / "literature-translation" / "scripts" / "translation_io.py")


def segment(source="[S1] ATP and ATP.", translation="[T1] ATP"):
    return {
        "id": "P0001", "kind": "paragraph", "document_id": "D001",
        "source_block_ids": ["D001-B0001"], "locator": {"pages": [1]},
        "source": source, "translation": translation,
        "alignment": {"S1": ["T1"]}, "status": "translated",
        "rationale": "合成测试", "uncertainty": [],
    }


def make_map(texts):
    blocks = []
    for index, text in enumerate(texts, 1):
        blocks.append({
            "id": f"D001-B{index:04d}", "document_id": "D001", "order_index": index,
            "pages": [index], "in_scope": True, "raw_text": text, "text": text,
            "text_sha256": hashlib.sha256(AUDIT.normalized_text(text).encode("utf-8")).hexdigest(),
            "clean_operations": [],
        })
    return {"schema_version": "literature-translation-source-map/v2", "case_id": "SYNTH", "documents": [], "blocks": blocks}


class TranslationV2Tests(unittest.TestCase):
    def setUp(self):
        self.root = TEST_ROOT / self._testMethodName
        if self.root.exists():
            if self.root.parent != TEST_ROOT:
                raise RuntimeError("unsafe test cleanup path")
            shutil.rmtree(self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.case = self.root / "case.json"
        self.case.write_text(json.dumps({"case_id": "SYNTH", "output_contract": {}}), encoding="utf-8")

    def test_merge_and_verified_exclude_keep_source_closure(self):
        source = self.root / "layout.txt"
        source.write_text("Journal Header\fJournal Header\fFirst part.\n\nSecond part.", encoding="utf-8")
        work = self.root / "layout-work"
        self.assertEqual(IO.main(["prepare", "--case", str(self.case), "--source", str(source), "--output-dir", str(work)]), 0)
        segments_path = work / "segments.jsonl"
        base_path = work / "result-base.json"
        for block_id in ("D001-B0001", "D001-B0002"):
            self.assertEqual(IO.main(["exclude", "--segments", str(segments_path), "--source-map", str(work / "source-map.json"), "--result-base", str(base_path), "--source-block-id", block_id, "--exclusion-type", "repeated_header_footer", "--reason", "两页完全相同的运行页眉", "--verified"]), 0)
        self.assertEqual(IO.main(["merge", "--segments", str(segments_path), "--result-base", str(base_path), "--segment-id", "P0003", "--segment-id", "P0004"]), 0)
        merged = IO.read_jsonl(segments_path)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["source_block_ids"], ["D001-B0003", "D001-B0004"])
        self.assertEqual(IO.marker_ids(merged[0]["source"], "S"), ["S1", "S2"])
        source_info = [{"path": str(source.resolve()), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}]
        errors, _, _ = AUDIT.audit_source_map(IO.read_json(work / "source-map.json"), merged, IO.read_json(base_path)["coverage"], "SYNTH", source_info)
        self.assertEqual(errors, [])

    def test_merge_rejects_translated_segments(self):
        records = [segment(), segment("[S1] Second pending.", "")]
        records[1]["id"] = "P0002"
        records[1]["source_block_ids"] = ["D001-B0002"]
        records[1]["status"] = "pending"
        records[1]["translation"] = ""
        records[1]["alignment"] = {}
        records[1]["uncertainty"] = ["待翻译"]
        segments = self.root / "segments.jsonl"
        IO.atomic_jsonl(segments, records)
        base = self.root / "base.json"
        IO.atomic_json(base, {"coverage": {}, "semantic_review": {"reviewed_segment_ids": [], "reviewed_segment_hashes": {}}})
        before = segments.read_bytes()
        code = IO.main(["merge", "--segments", str(segments), "--result-base", str(base), "--segment-id", "P0001", "--segment-id", "P0002"])
        self.assertEqual(code, 1)
        self.assertEqual(segments.read_bytes(), before)

    def test_prepare_apply_review_finalize_end_to_end(self):
        source = self.root / "paper.txt"
        source.write_text("Results\n\nPhase separation occurs at 37 °C. ATP is present [1].", encoding="utf-8")
        work = self.root / "e2e-work"
        self.assertEqual(IO.main(["prepare", "--case", str(self.case), "--source", str(source), "--output-dir", str(work)]), 0)
        segments_path = work / "segments.jsonl"
        glossary_path = work / "glossary.json"
        base_path = work / "result-base.json"
        prepared = IO.read_jsonl(segments_path)
        paragraph_id = prepared[1]["id"]
        glossary = {
            "entries": [{"source_term": "phase separation", "target_term": "相分离", "aliases": [], "sense": "物理化学过程", "status": "locked", "source_ids": [paragraph_id], "rationale": "合成实验语境"}],
            "changes": [],
        }
        IO.atomic_json(glossary_path, glossary)
        batch = {"items": [
            {"id": prepared[0]["id"], "translation": "[T1] 结果", "rationale": "章节标题直译"},
            {"id": paragraph_id, "translation": "[T1] 相分离在 37 °C 下发生。[T2] 存在 ATP [1]。", "rationale": "锁定术语并保留数值、单位和引用"},
        ]}
        IO.atomic_json(work / "batch.json", batch)
        self.assertEqual(IO.main(["apply", "--segments", str(segments_path), "--batch", str(work / "batch.json"), "--result-base", str(base_path)]), 0)
        base = IO.read_json(base_path)
        base["coverage"]["reading_order_checked"] = True
        IO.atomic_json(base_path, base)
        self.assertEqual(IO.main(["review", "--segments", str(segments_path), "--glossary", str(glossary_path), "--result-base", str(base_path), "--all-translated", "--checks", *sorted(AUDIT.REVIEW_CHECKS), "--complete"]), 0)
        output = self.root / "final"
        code = AUDIT.main(["--case", str(self.case), "--segments", str(segments_path), "--glossary", str(glossary_path), "--result-base", str(base_path), "--source-map", str(work / "source-map.json"), "--source", str(source), "--output-dir", str(output)])
        self.assertEqual(code, 0)
        result = json.loads((output / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["audit_summary"]["source_blocks_expected"], 2)
        self.assertTrue(result["generation_id"])

    def test_prepare_text_builds_source_closure_and_preserves_math(self):
        source = self.root / "source.txt"
        source.write_text(
            "Results\n\nPhase sepa-\nration occurs at −5 °C. See Fig. 2. ATP and ATP.\n\n"
            "\\begin{equation}\nE=mc^2\n\\end{equation}\n",
            encoding="utf-8",
        )
        code = IO.main(["prepare", "--case", str(self.case), "--source", str(source), "--output-dir", str(self.root / "work")])
        self.assertEqual(code, 0)
        segments = IO.read_jsonl(self.root / "work" / "segments.jsonl")
        source_map = IO.read_json(self.root / "work" / "source-map.json")
        self.assertEqual(len(segments), 3)
        self.assertIn("sepa- ration", segments[1]["source"])
        self.assertEqual(len(segments[1]["source_block_ids"]), 1)
        self.assertIn("\nE=mc^2\n", segments[2]["source"])
        self.assertEqual(len(source_map["blocks"]), 3)

    def test_prepare_page_scope_marks_out_of_scope_blocks(self):
        source = self.root / "pages.txt"
        source.write_text("Page one body.\fPage two body.", encoding="utf-8")
        work = self.root / "scoped"
        self.assertEqual(IO.main(["prepare", "--case", str(self.case), "--source", str(source), "--pages", "2", "--output-dir", str(work)]), 0)
        segments = IO.read_jsonl(work / "segments.jsonl")
        source_map = IO.read_json(work / "source-map.json")
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0]["locator"]["pages"], [2])
        self.assertEqual(sum(block["in_scope"] for block in source_map["blocks"]), 1)

    def test_prepare_never_overwrites_existing_work(self):
        source = self.root / "source.txt"
        source.write_text("One body paragraph.", encoding="utf-8")
        work = self.root / "work"
        self.assertEqual(IO.main(["prepare", "--case", str(self.case), "--source", str(source), "--output-dir", str(work)]), 0)
        before = (work / "segments.jsonl").read_bytes()
        self.assertEqual(IO.main(["prepare", "--case", str(self.case), "--source", str(source), "--output-dir", str(work)]), 1)
        self.assertEqual((work / "segments.jsonl").read_bytes(), before)

    def test_apply_auto_alignment_and_review_hash_invalidation(self):
        records = [segment("[S1] Alpha occurs. [S2] Beta follows.", "[T1] 甲发生。[T2] 乙随后发生。")]
        segments = self.root / "segments.jsonl"
        IO.atomic_jsonl(segments, records)
        glossary = self.root / "glossary.json"
        IO.atomic_json(glossary, {"entries": [], "changes": []})
        base = self.root / "result-base.json"
        IO.atomic_json(base, {"case_id": "SYNTH", "semantic_review": {"completed": False, "reviewed_segment_ids": [], "reviewed_segment_hashes": {}, "checks": [], "not_applicable": []}})
        batch = self.root / "batch.json"
        IO.atomic_json(batch, {"items": [{"id": "P0001", "translation": "[T1] 甲发生。[T2] 乙随后发生。", "rationale": "保留顺序"}]})
        self.assertEqual(IO.main(["apply", "--segments", str(segments), "--batch", str(batch), "--result-base", str(base)]), 0)
        applied = IO.read_jsonl(segments)[0]
        self.assertEqual(applied["alignment"], {"S1": ["T1"], "S2": ["T2"]})
        self.assertEqual(IO.main(["review", "--segments", str(segments), "--glossary", str(glossary), "--result-base", str(base), "--all-translated", "--checks", *sorted(AUDIT.REVIEW_CHECKS), "--complete"]), 0)
        reviewed = IO.read_json(base)["semantic_review"]
        self.assertTrue(reviewed["completed"])
        self.assertEqual(reviewed["reviewed_segment_hashes"]["P0001"], AUDIT.review_hash(applied, IO.read_json(glossary)))
        IO.atomic_json(glossary, {"entries": [{"source_term": "alpha", "target_term": "甲", "aliases": [], "sense": "测试", "status": "locked", "source_ids": ["P0001"], "rationale": "合成"}], "changes": []})
        errors, _, _, _, _ = AUDIT.audit_coverage_and_review(IO.read_json(base), [applied], IO.read_json(glossary), None)
        self.assertTrue(any("旧复核已失效" in item["message"] for item in errors))

    def test_apply_rejects_unknown_id_without_modification(self):
        records = [segment()]
        segments = self.root / "segments.jsonl"
        IO.atomic_jsonl(segments, records)
        base = self.root / "base.json"
        IO.atomic_json(base, {"semantic_review": {"reviewed_segment_ids": [], "reviewed_segment_hashes": {}}})
        batch = self.root / "batch.json"
        IO.atomic_json(batch, [{"id": "UNKNOWN", "translation": "[T1] 无效", "rationale": "测试"}])
        before = segments.read_bytes()
        self.assertEqual(IO.main(["apply", "--segments", str(segments), "--batch", str(batch), "--result-base", str(base)]), 1)
        self.assertEqual(segments.read_bytes(), before)

    def test_unicode_minus_superscript_and_kda_are_protected(self):
        cases = [
            ("[S1] −5 °C.", "[T1] 5 °C.", "numbers"),
            ("[S1] 10⁻³ cells.", "[T1] 10³ 个细胞。", "superscripts"),
            ("[S1] The mass was 20 kDa.", "[T1] 质量为 20。", "units"),
            ("[S1] See \\cite{Smith2020}.", "[T1] 见 \\cite{Jones2021}。", "citations"),
        ]
        for source, translation, check in cases:
            with self.subTest(check=check):
                errors, _, _ = AUDIT.audit_segments([segment(source, translation)], [])
                self.assertIn(check, {item["check"] for item in errors})

    def test_number_and_unit_order_swap_is_rejected(self):
        value = segment("[S1] A was 5 mg and B was 10 mg.", "[T1] A 为 10 mg，B 为 5 mg。")
        errors, _, _ = AUDIT.audit_segments([value], [])
        checks = {item["check"] for item in errors}
        self.assertIn("number_order", checks)
        self.assertIn("unit_order", checks)

    def test_reviewed_order_exception_allows_real_reordering(self):
        value = segment("[S1] A was 5 mg and B was 10 mg.", "[T1] B 为 10 mg；A 为 5 mg。")
        value["order_exceptions"] = {
            "numbers": {"reason": "按 B、A 顺序重排且对象绑定不变", "reviewed": True},
            "units": {"reason": "按 B、A 顺序重排且对象绑定不变", "reviewed": True},
        }
        errors, _, _ = AUDIT.audit_segments([value], [])
        self.assertNotIn("number_order", {item["check"] for item in errors})
        self.assertNotIn("unit_order", {item["check"] for item in errors})

    def test_protected_occurrence_count_is_enforced(self):
        value = segment()
        value["protected"] = ["ATP"]
        errors, _, _ = AUDIT.audit_segments([value], [])
        self.assertTrue(any(item["check"] == "protected" and "次数" in item["message"] for item in errors))

    def test_polysemy_requires_and_uses_segment_sense(self):
        value = segment("[S1] The river bank eroded.", "[T1] 河岸被侵蚀。")
        entries = [
            {"source_term": "bank", "target_term": "河岸", "aliases": [], "sense": "river", "status": "locked", "source_ids": ["P0001"], "rationale": "河流语境"},
            {"source_term": "bank", "target_term": "银行", "aliases": [], "sense": "finance", "status": "locked", "source_ids": ["P0001"], "rationale": "金融语境"},
        ]
        _, warnings, unresolved = AUDIT.audit_segments([value], entries)
        self.assertIn("terminology_sense", {item["check"] for item in warnings})
        self.assertTrue(unresolved)
        value["term_senses"] = {"bank": "river"}
        errors, warnings, _ = AUDIT.audit_segments([value], entries)
        self.assertNotIn("terminology", {item["check"] for item in errors})
        self.assertNotIn("terminology_sense", {item["check"] for item in warnings})

    def test_repeated_term_requires_every_occurrence(self):
        value = segment("[S1] Phase separation and phase separation differ.", "[T1] 相分离与另一种过程不同。")
        entries = [{"source_term": "phase separation", "target_term": "相分离", "aliases": [], "sense": "物理过程", "status": "locked", "source_ids": ["P0001"], "rationale": "合成"}]
        errors, _, _ = AUDIT.audit_segments([value], entries)
        self.assertTrue(any(item["check"] == "terminology" and "2 次" in item["message"] for item in errors))

    def test_empty_shell_and_noncontinuous_markers_are_rejected(self):
        for value in (segment("[S1]", "[T1]"), segment("[S2] Actual text.", "[T2] 实际文本。")):
            errors, _, _ = AUDIT.audit_segments([value], [])
            self.assertIn("sentence_markers", {item["check"] for item in errors})

    def test_source_map_detects_missing_block_and_text_substitution(self):
        source_map = make_map(["First body.", "Second body."])
        first = segment("[S1] First body.", "[T1] 第一正文。")
        coverage = {"excluded_blocks": []}
        errors, _, _ = AUDIT.audit_source_map(source_map, [first], coverage, "SYNTH", [])
        self.assertTrue(any("D001-B0002" in item["message"] for item in errors))
        first["source"] = "[S1] Substituted body."
        errors, _, _ = AUDIT.audit_source_map(source_map, [first], coverage, "SYNTH", [])
        self.assertTrue(any("规范化文本不一致" in item["message"] for item in errors))

    def test_in_scope_exclusion_needs_hash_and_verification(self):
        source_map = make_map(["First body.", "Second body."])
        first = segment("[S1] First body.", "[T1] 第一正文。")
        excluded = {"source_block_id": "D001-B0002", "pages": [2], "reason": "声称是页眉", "text_sha256": source_map["blocks"][1]["text_sha256"]}
        errors, _, _ = AUDIT.audit_source_map(source_map, [first], {"excluded_blocks": [excluded]}, "SYNTH", [])
        self.assertTrue(any("exclusion_type" in item["message"] or "实际核实" in item["message"] for item in errors))

    def test_repeated_header_exclusion_uses_actual_duplicate_evidence(self):
        source_map = make_map(["Journal Header", "Journal Header", "Body text."])
        body = segment("[S1] Body text.", "[T1] 正文。")
        body["source_block_ids"] = ["D001-B0003"]
        body["locator"] = {"pages": [3]}
        exclusions = [{
            "source_block_id": f"D001-B{index:04d}", "pages": [index], "reason": "重复页眉",
            "text_sha256": source_map["blocks"][index - 1]["text_sha256"],
            "exclusion_type": "repeated_header_footer", "verified": True,
        } for index in (1, 2)]
        errors, _, _ = AUDIT.audit_source_map(source_map, [body], {"excluded_blocks": exclusions}, "SYNTH", [])
        self.assertEqual(errors, [])

    def test_early_partial_does_not_apply_final_review_gate_as_error(self):
        value = segment("[S1] Actual text.", "[T1] 实际文本。")
        base = {
            "coverage": {"scope": "测试", "expected_segments": 1, "pages_in_scope": [1], "excluded_blocks": [], "reading_order_checked": True},
            "semantic_review": {"completed": False, "reviewed_segment_ids": [], "reviewed_segment_hashes": {}, "checks": [], "not_applicable": []},
        }
        errors, warnings, unresolved, _, _ = AUDIT.audit_coverage_and_review(base, [value], {"entries": [], "changes": []}, None)
        self.assertFalse(any(item["check"] == "semantic_review" for item in errors))
        self.assertTrue(any(item["check"] == "semantic_review" for item in warnings))
        self.assertTrue(unresolved)

    def test_review_rejects_unknown_ids_overlap_and_stale_hash(self):
        value = segment("[S1] Actual text.", "[T1] 实际文本。")
        glossary = {"entries": [], "changes": []}
        base = {
            "coverage": {"scope": "测试", "expected_segments": 1, "pages_in_scope": [1], "excluded_blocks": [], "reading_order_checked": True},
            "semantic_review": {"completed": True, "reviewed_segment_ids": ["P0001", "UNKNOWN"], "reviewed_segment_hashes": {"P0001": "stale"}, "checks": sorted(AUDIT.REVIEW_CHECKS), "not_applicable": ["negation"]},
        }
        errors, _, _, _, _ = AUDIT.audit_coverage_and_review(base, [value], glossary, None)
        messages = " ".join(item["message"] for item in errors)
        self.assertIn("UNKNOWN", messages)
        self.assertIn("旧复核已失效", messages)
        self.assertIn("不得重叠", messages)

    def test_draft_is_editable_but_not_final(self):
        value = segment("[S1] Actual text.", "[T1] 草稿文本。")
        value["status"] = "draft"
        value["rationale"] = ""
        errors, _, _ = AUDIT.audit_segments([value], [])
        self.assertFalse(any(item["check"] == "rationale" for item in errors))
        rendered = AUDIT.render_bilingual("SYNTH", "partial", [], [value], [], [])
        self.assertIn("草稿（尚未复核，不作为最终译文）", rendered)
        self.assertNotIn("Target / 正式译文", rendered)

    def test_nonexistent_requested_page_is_rejected(self):
        source = self.root / "pages.txt"
        source.write_text("Page one body.\fPage two body.", encoding="utf-8")
        code = IO.main(["prepare", "--case", str(self.case), "--source", str(source), "--pages", "1,99", "--output-dir", str(self.root / "bad-pages")])
        self.assertEqual(code, 1)
        self.assertFalse((self.root / "bad-pages" / "source-map.json").exists())

    def test_root_additional_properties_is_checked_on_final_result(self):
        source = self.root / "source.txt"
        source.write_text("Actual text.", encoding="utf-8")
        value = segment("[S1] Actual text.", "[T1] 实际文本。")
        glossary = {"entries": [], "changes": []}
        base = {
            "case_id": "SYNTH",
            "coverage": {"scope": "测试", "expected_segments": 1, "pages_in_scope": [1], "excluded_blocks": [], "reading_order_checked": True},
            "semantic_review": {"completed": True, "reviewed_segment_ids": ["P0001"], "reviewed_segment_hashes": {"P0001": AUDIT.review_hash(value, glossary)}, "checks": sorted(AUDIT.REVIEW_CHECKS), "not_applicable": []},
        }
        properties = {name: {} for name in ("case_id", "translation", "glossary", "status", "sources", "uncertainty", "change_records")}
        case = self.root / "strict-case.json"
        case.write_text(json.dumps({"case_id": "SYNTH", "output_contract": {"type": "object", "properties": properties, "additionalProperties": False}}), encoding="utf-8")
        IO.atomic_jsonl(self.root / "segments.jsonl", [value])
        IO.atomic_json(self.root / "glossary.json", glossary)
        IO.atomic_json(self.root / "base.json", base)
        IO.atomic_json(self.root / "map.json", make_map(["Actual text."]))
        code = AUDIT.main(["--case", str(case), "--segments", str(self.root / "segments.jsonl"), "--glossary", str(self.root / "glossary.json"), "--result-base", str(self.root / "base.json"), "--source-map", str(self.root / "map.json"), "--source", str(source), "--output-dir", str(self.root / "strict-output")])
        self.assertEqual(code, 2)
        result = json.loads((self.root / "strict-output" / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "partial")
        self.assertTrue(any("additionalProperties" in item for item in result["uncertainty"]))

    def test_apply_persists_protection_sense_and_order_fields(self):
        value = segment("[S1] Preserve @@KEEP@@ exactly.", "[T1] 旧译文。")
        segments = self.root / "segments.jsonl"
        IO.atomic_jsonl(segments, [value])
        base = self.root / "base.json"
        IO.atomic_json(base, {"semantic_review": {"reviewed_segment_ids": [], "reviewed_segment_hashes": {}}})
        batch = self.root / "batch.json"
        IO.atomic_json(batch, [{"id": "P0001", "translation": "[T1] 完整保留 @@KEEP@@。", "rationale": "保护特殊标记", "protected": ["@@KEEP@@"], "term_senses": {"bank": "river"}, "order_exceptions": {"numbers": {"reason": "无实际重排", "reviewed": True}}}])
        self.assertEqual(IO.main(["apply", "--segments", str(segments), "--batch", str(batch), "--result-base", str(base)]), 0)
        applied = IO.read_jsonl(segments)[0]
        self.assertEqual(applied["protected"], ["@@KEEP@@"])
        self.assertEqual(applied["term_senses"], {"bank": "river"})
        self.assertIn("numbers", applied["order_exceptions"])
        errors, _, _ = AUDIT.audit_segments([applied], [])
        self.assertFalse(any(item["check"] == "protected" for item in errors))

    def test_apply_rejects_empty_alignment_without_checkpoint_damage(self):
        value = segment("[S1] First sentence. [S2] Second sentence.", "[T1] 旧译文一。[T2] 旧译文二。")
        value["alignment"] = {"S1": ["T1"], "S2": ["T2"]}
        segments = self.root / "segments.jsonl"
        IO.atomic_jsonl(segments, [value])
        base = self.root / "base.json"
        IO.atomic_json(base, {"semantic_review": {"reviewed_segment_ids": [], "reviewed_segment_hashes": {}}})
        batch = self.root / "batch.json"
        IO.atomic_json(batch, [{"id": "P0001", "translation": "[T1] 仅一句。", "rationale": "测试", "alignment": {}}])
        before = segments.read_bytes()
        self.assertEqual(IO.main(["apply", "--segments", str(segments), "--batch", str(batch), "--result-base", str(base)]), 1)
        self.assertEqual(segments.read_bytes(), before)

    def test_malformed_term_waiver_returns_error_without_crash(self):
        value = segment("[S1] ATP is present.", "[T1] 存在 ATP。")
        entries = [{"source_term": "ATP", "target_term": "三磷酸腺苷", "aliases": [], "sense": "分子", "status": "locked", "source_ids": ["P0001"], "rationale": "合成"}]
        value["term_exceptions"] = [{"source_term": "ATP", "reason": "保留缩写", "occurrences": "1", "reviewed": True}]
        errors, _, _ = AUDIT.audit_segments([value], entries)
        self.assertTrue(any(item["check"] == "term_exceptions" for item in errors))
        self.assertTrue(any(item["check"] == "terminology" for item in errors))

    def test_pending_blocks_are_assigned_not_translated(self):
        source_map = make_map(["Actual text."])
        value = segment("[S1] Actual text.", "")
        value["status"] = "pending"
        value["alignment"] = {}
        value["rationale"] = ""
        value["uncertainty"] = ["待翻译"]
        coverage = {"excluded_blocks": []}
        errors, _, _ = AUDIT.audit_source_map(source_map, [value], coverage, "SYNTH", [])
        self.assertEqual(errors, [])
        self.assertEqual(coverage["assigned_source_blocks"], 1)
        self.assertEqual(coverage["translated_source_blocks"], 0)

    def test_contract_min_items_and_unsupported_ref_are_explicit(self):
        errors = []
        AUDIT.validate_contract_value([], {"type": "array", "minItems": 1}, "translation", errors)
        AUDIT.validate_contract_value("x", {"$ref": "#/$defs/status"}, "status", errors)
        messages = " ".join(item["message"] for item in errors)
        self.assertIn("minItems", messages)
        self.assertIn("尚未支持", messages)


if __name__ == "__main__":
    unittest.main(verbosity=2)

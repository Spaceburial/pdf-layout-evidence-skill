import contextlib
import hashlib
import importlib.util
import io
import json
import os
import unittest
from pathlib import Path


WORKSPACE = Path(__file__).resolve().parents[1]
TEST_TEMP_ROOT = WORKSPACE / "test-runs"
TEST_TEMP_ROOT.mkdir(exist_ok=True)
SCRIPT = WORKSPACE / "literature-translation" / "scripts" / "translation_audit.py"
SPEC = importlib.util.spec_from_file_location("translation_audit_under_test", SCRIPT)
AUDIT = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(AUDIT)


class TranslationAuditTests(unittest.TestCase):
    def setUp(self):
        self.root = TEST_TEMP_ROOT / self._testMethodName
        self.root.mkdir(parents=True, exist_ok=True)
        self.source = self.root / "synthetic-source.txt"
        self.source.write_text(
            "Phase separation occurs at 37 °C, but only when ATP is present [1].\n"
            "Condensates did not form without ATP. The relationship is $E=mc^2$ (Eq. (2)).\n",
            encoding="utf-8",
            newline="\n",
        )
        self.case_data = {
            "case_id": "SYNTH-001",
            "output_contract": {
                "type": "object",
                "properties": {
                    "case_id": {"type": "string"},
                    "task_summary": {"type": "string"},
                    "translation": {"type": "array"},
                    "glossary": {"type": "array"},
                    "status": {"type": "string"},
                    "sources": {"type": "array"},
                    "uncertainty": {"type": "array"},
                    "change_records": {"type": "array"},
                },
            },
        }
        self.segments = [
            {
                "id": "P0001",
                "kind": "paragraph",
                "document_id": "D001",
                "source_block_ids": ["D001-B0001"],
                "locator": {"pages": [1], "section": "Results", "paragraph": 1},
                "source": "[S1] Phase separation occurs at 37 °C, but only when ATP is present [1].",
                "translation": "[T1] 相分离在 37 °C 下发生，但仅在存在 ATP 时发生 [1]。",
                "alignment": {"S1": ["T1"]},
                "status": "translated",
                "rationale": "相分离采用锁定译名；only 的限定作用域完整保留。",
                "uncertainty": [],
                "protected": ["[1]"],
            },
            {
                "id": "P0002",
                "kind": "paragraph",
                "document_id": "D001",
                "source_block_ids": ["D001-B0002"],
                "locator": {"pages": [1, 2], "section": "Results", "paragraph": 2},
                "source": "[S1] Condensates did not form without ATP. [S2] The relationship is $E=mc^2$ (Eq. (2)).",
                "translation": "[T1] 没有 ATP 时，凝聚体并未形成。[T2] 该关系为 $E=mc^2$（式 (2)）。",
                "alignment": {"S1": ["T1"], "S2": ["T2"]},
                "status": "translated",
                "rationale": "凝聚体按细胞生物学语境改译并回填；否定与公式保持不变。",
                "uncertainty": [],
                "protected": ["$E=mc^2$"],
            },
        ]
        self.glossary = {
            "entries": [
                {
                    "source_term": "phase separation",
                    "target_term": "相分离",
                    "aliases": [],
                    "sense": "物理化学过程",
                    "status": "locked",
                    "source_ids": ["P0001"],
                    "rationale": "依据实验语境确定，不用“相位分离”。",
                },
                {
                    "source_term": "condensate",
                    "target_term": "凝聚体",
                    "aliases": ["condensates"],
                    "sense": "生物分子凝聚体",
                    "status": "locked",
                    "source_ids": ["P0002"],
                    "rationale": "依据细胞生物学语境确定。",
                },
            ],
            "changes": [
                {
                    "source_term": "condensate",
                    "old_target": "冷凝物",
                    "new_target": "凝聚体",
                    "reason": "细胞生物学语境指生物分子凝聚体。",
                    "updated_segment_ids": ["P0002"],
                }
            ],
        }
        self.base = {
            "case_id": "SYNTH-001",
            "task_summary": "合成双语句级对照测试",
            "coverage": {
                "scope": "合成示例的全部两段",
                "expected_segments": 2,
                "pages_in_scope": [1, 2],
                "excluded_blocks": [],
                "reading_order_checked": True,
            },
            "semantic_review": {
                "completed": True,
                "reviewed_segment_ids": ["P0001", "P0002"],
                "reviewed_segment_hashes": {},
                "checks": sorted(AUDIT.REVIEW_CHECKS),
                "not_applicable": [],
            },
        }

    def write_fixture(self, name="case"):
        directory = self.root / name
        directory.mkdir(exist_ok=True)
        case_path = directory / "case.json"
        segments_path = directory / "segments.jsonl"
        glossary_path = directory / "glossary.json"
        base_path = directory / "result-base.json"
        case_path.write_text(json.dumps(self.case_data, ensure_ascii=False), encoding="utf-8", newline="\n")
        segments_path.write_text(
            "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in self.segments),
            encoding="utf-8",
            newline="\n",
        )
        glossary_path.write_text(json.dumps(self.glossary, ensure_ascii=False), encoding="utf-8", newline="\n")
        base_path.write_text(json.dumps(self.base, ensure_ascii=False), encoding="utf-8", newline="\n")
        review = self.base.get("semantic_review", {})
        if review.get("completed"):
            translated = [item for item in self.segments if item.get("status") == "translated" and isinstance(item.get("id"), str)]
            hashes = {item["id"]: AUDIT.review_hash(item, self.glossary) for item in translated}
            review["reviewed_segment_ids"] = sorted(hashes)
            review["reviewed_segment_hashes"] = hashes
            base_path.write_text(json.dumps(self.base, ensure_ascii=False), encoding="utf-8", newline="\n")
        source_texts = [
            "Phase separation occurs at 37 °C, but only when ATP is present [1].",
            "Condensates did not form without ATP. The relationship is $E=mc^2$ (Eq. (2)).",
        ]
        blocks = []
        for index, (segment, text) in enumerate(zip(self.segments, source_texts), 1):
            blocks.append({
                "id": f"D001-B{index:04d}",
                "document_id": "D001",
                "order_index": index,
                "pages": segment["locator"]["pages"],
                "in_scope": True,
                "raw_text": text,
                "text": text,
                "text_sha256": hashlib.sha256(AUDIT.normalized_text(text).encode("utf-8")).hexdigest(),
                "clean_operations": [],
            })
        source_map = {
            "schema_version": "literature-translation-source-map/v2",
            "case_id": "SYNTH-001",
            "documents": [{"document_id": "D001", "path": str(self.source.resolve()), "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest()}],
            "blocks": blocks,
        }
        (directory / "source-map.json").write_text(json.dumps(source_map, ensure_ascii=False), encoding="utf-8", newline="\n")
        return directory, case_path, segments_path, glossary_path, base_path

    def run_audit(self, fixture_name="case", cwd=None, source=None):
        directory, case, segments, glossary, base = self.write_fixture(fixture_name)
        output = directory / "output"
        arguments = [
            "--case", str(case),
            "--segments", str(segments),
            "--glossary", str(glossary),
            "--result-base", str(base),
            "--source-map", str(directory / "source-map.json"),
            "--source", str(source or self.source),
            "--output-dir", str(output),
        ]
        stdout = io.StringIO()
        stderr = io.StringIO()
        previous = Path.cwd()
        try:
            if cwd is not None:
                os.chdir(cwd)
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = AUDIT.main(arguments)
        finally:
            os.chdir(previous)
        result = None
        result_path = output / "result.json"
        if result_path.exists():
            result = json.loads(result_path.read_text(encoding="utf-8"))
        return code, output, result, stdout.getvalue(), stderr.getvalue()

    def test_complete_cross_page_translation_success(self):
        code, output, result, _, errors = self.run_audit()
        self.assertEqual(code, 0, errors)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["case_id"], "SYNTH-001")
        self.assertEqual(len(result["translation"]), 2)
        self.assertEqual(result["translation"][1]["locator"]["pages"], [1, 2])
        self.assertEqual(result["audit_summary"]["errors"], 0)
        self.assertTrue(all((output / name).is_file() for name in ("bilingual.md", "translation.json", "audit.json", "result.json")))
        expected_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.assertEqual(result["sources"][0]["sha256"], expected_hash)
        bilingual = (output / "bilingual.md").read_text(encoding="utf-8")
        self.assertIn("S1 → T1", bilingual)
        self.assertIn("pp. 1, 2", bilingual)
        self.assertIn("相分离", bilingual)

    def test_number_and_unit_change_is_rejected(self):
        self.segments[0]["translation"] = self.segments[0]["translation"].replace("37 °C", "38 °C")
        code, output, result, _, _ = self.run_audit("bad-number")
        self.assertEqual(code, 2)
        self.assertEqual(result["status"], "partial")
        audit = json.loads((output / "audit.json").read_text(encoding="utf-8"))
        checks = {item["check"] for item in audit["errors"]}
        self.assertIn("numbers", checks)
        self.assertIn("units", checks)

    def test_unlocked_glossary_usage_is_rejected(self):
        self.segments[0]["translation"] = self.segments[0]["translation"].replace("相分离", "分相")
        code, output, _, _, _ = self.run_audit("bad-term")
        self.assertEqual(code, 2)
        audit = json.loads((output / "audit.json").read_text(encoding="utf-8"))
        self.assertIn("terminology", {item["check"] for item in audit["errors"]})

    def test_unreadable_segment_remains_honest_partial(self):
        self.segments[1]["status"] = "untranslated"
        self.segments[1]["translation"] = ""
        self.segments[1]["alignment"] = {}
        self.segments[1]["rationale"] = ""
        self.segments[1]["uncertainty"] = ["第 2 页扫描模糊，无法可靠辨认公式。"]
        code, output, result, _, errors = self.run_audit("partial")
        self.assertEqual(code, 0, errors)
        self.assertEqual(result["status"], "partial")
        self.assertTrue(any("P0002" in item for item in result["uncertainty"]))
        self.assertIn("**无法可靠翻译**", (output / "bilingual.md").read_text(encoding="utf-8"))

    def test_missing_original_contract_field_is_rejected(self):
        del self.base["task_summary"]
        code, output, result, _, _ = self.run_audit("missing-contract")
        self.assertEqual(code, 2)
        self.assertEqual(result["status"], "partial")
        audit = json.loads((output / "audit.json").read_text(encoding="utf-8"))
        self.assertTrue(any("task_summary" in item["message"] for item in audit["errors"]))

    def test_missing_source_fails_with_handoff_result(self):
        code, output, result, _, errors = self.run_audit("missing-source", source=self.root / "missing.pdf")
        self.assertEqual(code, 1)
        self.assertIsNotNone(result)
        self.assertEqual(result["status"], "unable_to_determine")
        self.assertEqual(result["case_id"], "SYNTH-001")
        self.assertTrue((output / "audit.json").is_file())
        self.assertIn("不存在", errors)

    def test_absolute_paths_work_from_unrelated_directory(self):
        unrelated = self.root / "unrelated"
        unrelated.mkdir(exist_ok=True)
        code, _, result, _, errors = self.run_audit("other-cwd", cwd=unrelated)
        self.assertEqual(code, 0, errors)
        self.assertEqual(result["status"], "success")

    def test_duplicate_segment_id_is_rejected(self):
        self.segments[1]["id"] = "P0001"
        code, output, _, _, _ = self.run_audit("duplicate-id")
        self.assertEqual(code, 2)
        audit = json.loads((output / "audit.json").read_text(encoding="utf-8"))
        self.assertIn("segment_id", {item["check"] for item in audit["errors"]})
    def test_many_to_one_alignment_is_allowed(self):
        self.segments[1]["translation"] = "[T1] 没有 ATP 时，凝聚体并未形成；该关系为 $E=mc^2$（式 (2)）。"
        self.segments[1]["alignment"] = {"S1": ["T1"], "S2": ["T1"]}
        code, _, result, _, errors = self.run_audit("many-to-one")
        self.assertEqual(code, 0, errors)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["audit_summary"]["target_sentences"], 2)

    def test_reviewed_term_exception_allows_success(self):
        self.glossary["entries"].append({
            "source_term": "ATP",
            "target_term": "三磷酸腺苷",
            "aliases": [],
            "sense": "腺苷三磷酸",
            "status": "locked",
            "source_ids": ["P0001", "P0002"],
            "rationale": "首次展开后按原文保留缩写。",
        })
        for segment in self.segments:
            segment["term_exceptions"] = [{
                "source_term": "ATP",
                "reason": "本段按原文仅保留缩写，语义不变。",
                "reviewed": True,
            }]
        code, _, result, _, errors = self.run_audit("reviewed-exception")
        self.assertEqual(code, 0, errors)
        self.assertEqual(result["status"], "success")

    def test_unreviewed_term_exception_prevents_success(self):
        self.glossary["entries"].append({
            "source_term": "ATP",
            "target_term": "三磷酸腺苷",
            "aliases": [],
            "sense": "腺苷三磷酸",
            "status": "locked",
            "source_ids": ["P0001"],
            "rationale": "测试未复核例外。",
        })
        for segment in self.segments:
            segment["term_exceptions"] = [{
                "source_term": "ATP",
                "reason": "仅保留缩写。",
                "reviewed": False,
            }]
        code, _, result, _, errors = self.run_audit("unreviewed-exception")
        self.assertEqual(code, 0, errors)
        self.assertEqual(result["status"], "partial")
        self.assertTrue(any("尚未复核" in item for item in result["uncertainty"]))

    def test_unit_whitespace_and_word_prefix_are_not_errors(self):
        errors = []
        AUDIT.audit_token_family(
            "P0001", "units", "37 °C", "37°C", AUDIT.UNIT_RE.findall, errors, normalize=True
        )
        self.assertEqual(errors, [])
        self.assertEqual(AUDIT.UNIT_RE.findall("5 mice"), [])

    def test_equation_environment_and_superscript_are_checked(self):
        segment = {
            "id": "P0001",
            "kind": "paragraph",
            "locator": {"pages": [1]},
            "source": "[S1] The result¹ is \\begin{equation}a+b\\end{equation}.",
            "translation": "[T1] 结果为。",
            "alignment": {"S1": ["T1"]},
            "status": "translated",
            "rationale": "合成缺陷测试。",
            "uncertainty": [],
        }
        errors, _, _ = AUDIT.audit_segments([segment], [])
        checks = {item["check"] for item in errors}
        self.assertIn("math", checks)
        self.assertIn("superscripts", checks)

    def test_malformed_types_return_audit_errors_without_crashing(self):
        self.segments[0]["kind"] = []
        self.segments[0]["uncertainty"] = [123]
        self.segments[1]["status"] = []
        self.segments[1]["alignment"] = {"S1": [1], "S2": ["T2"]}
        self.glossary["entries"][0]["status"] = []
        code, _, result, _, _ = self.run_audit("malformed-types")
        self.assertEqual(code, 2)
        self.assertIsNotNone(result)
        self.assertEqual(result["status"], "partial")

    def test_base_cannot_override_derived_main_results(self):
        self.base["translation"] = []
        self.base["glossary"] = []
        self.base["sources"] = []
        code, _, result, _, errors = self.run_audit("base-conflict")
        self.assertEqual(code, 0, errors)
        self.assertEqual(len(result["translation"]), 2)
        self.assertEqual(len(result["glossary"]), 2)
        self.assertTrue(result["sources"][0]["sha256"])

    def test_missing_coverage_prevents_success(self):
        del self.base["coverage"]
        code, _, result, _, errors = self.run_audit("missing-coverage")
        self.assertEqual(code, 0, errors)
        self.assertEqual(result["status"], "partial")
        self.assertTrue(any("coverage" in item for item in result["uncertainty"]))

    def test_nested_contract_items_and_literal_fields_name(self):
        errors = []
        AUDIT.validate_contract_value(
            ["text"], {"type": "array", "items": {"type": "object"}}, "uncertainty", errors
        )
        self.assertTrue(errors)
        fields = AUDIT.parse_contract({"fields": {"type": "array"}})
        self.assertEqual(set(fields), {"fields"})

    def test_all_untranslated_without_reason_is_not_unable_to_determine(self):
        for segment in self.segments:
            segment["status"] = "untranslated"
            segment["translation"] = ""
            segment["alignment"] = {}
            segment["rationale"] = ""
            segment["uncertainty"] = []
        code, _, result, _, errors = self.run_audit("untranslated-no-reason")
        self.assertEqual(code, 0, errors)
        self.assertEqual(result["status"], "partial")
        self.assertTrue(result["audit_summary"]["warnings"] >= 2)
    def test_contract_checks_actual_audit_summary(self):
        self.base["audit_summary"] = "stale"
        self.case_data["output_contract"]["properties"]["audit_summary"] = {
            "type": "object",
            "required": ["errors", "warnings"],
            "properties": {"errors": {"type": "integer"}, "warnings": {"type": "integer"}},
        }
        code, _, result, _, errors = self.run_audit("actual-audit-summary")
        self.assertEqual(code, 0, errors)
        self.assertEqual(result["status"], "success")
        self.assertIsInstance(result["audit_summary"]["errors"], int)

    def test_untranslated_draft_is_not_presented_as_final(self):
        self.segments[1]["status"] = "untranslated"
        self.segments[1]["uncertainty"] = ["公式图像模糊，草稿尚未核验。"]
        code, output, result, _, _ = self.run_audit("untranslated-draft")
        self.assertEqual(code, 2)
        self.assertEqual(result["status"], "partial")
        bilingual = (output / "bilingual.md").read_text(encoding="utf-8")
        self.assertIn("**无法可靠翻译**", bilingual)
        self.assertNotIn("[T2] 该关系为", bilingual)

    def test_invalid_locator_pages_return_errors_without_crashing(self):
        self.segments[1]["locator"]["pages"] = None
        code, _, result, _, _ = self.run_audit("invalid-pages")
        self.assertEqual(code, 2)
        self.assertIsNotNone(result)
        self.assertEqual(result["status"], "partial")

    def test_unhashable_segment_id_returns_errors_without_crashing(self):
        self.segments[1]["id"] = []
        code, _, result, _, _ = self.run_audit("unhashable-id")
        self.assertEqual(code, 2)
        self.assertIsNotNone(result)
        self.assertEqual(result["status"], "partial")


if __name__ == "__main__":
    unittest.main(verbosity=2)

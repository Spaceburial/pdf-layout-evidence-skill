#!/usr/bin/env python3
"""Local regression tests; all PDF content and expected values are synthetic."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "pdf-layout-evidence"
PARSER = SKILL / "scripts" / "parse_pdf.py"
CONTRACT = SKILL / "scripts" / "result_contract.py"
REGION_RENDERER = SKILL / "scripts" / "render_regions.py"
FIXTURES = ROOT / "tests" / "fixtures"
OUTPUTS = ROOT / "tests" / "outputs"


def run(command: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, PYTHONUTF8="1")
    return subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class PdfSkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        made = run([sys.executable, str(ROOT / "tests" / "make_fixtures.py")])
        if made.returncode:
            raise RuntimeError(made.stderr)
        cls.synthetic_pdf = FIXTURES / "synthetic-two-column.pdf"
        cls.synthetic_out = OUTPUTS / "regression-synthetic"
        with tempfile.TemporaryDirectory(prefix="pdf-skill-unrelated-") as unrelated:
            cls.parsed = run([
                sys.executable, str(PARSER), "--pdf", str(cls.synthetic_pdf),
                "--output-dir", str(cls.synthetic_out), "--work-dir", str(ROOT / "tests" / "work" / "regression-synthetic"),
                "--render-pages", "1",
            ], cwd=Path(unrelated))
        cls.document = load(cls.synthetic_out / "document.json")

    def test_positive_layout_and_evidence(self):
        self.assertEqual(self.parsed.returncode, 0, self.parsed.stderr)
        page = self.document["pages"][0]
        by_id = {block["id"]: block for block in page["blocks"]}
        text = "\n".join(by_id[block_id]["text"] for block_id in page["reading_order"])
        positions = [text.index(marker) for marker in ("L1", "L2", "L3", "R1", "R2", "R3")]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("1 Introduction", [section["title"] for section in self.document["sections"]])
        self.assertIn("2 Methods", [section["title"] for section in self.document["sections"]])
        for block in page["blocks"]:
            self.assertEqual(block["source"]["page"], 1)
            self.assertEqual(len(block["source"]["bbox"]), 4)
        self.assertTrue((self.synthetic_out / "previews" / "page-0001.png").is_file())

    def test_table_and_special_characters(self):
        tables = self.document["table_candidates"]
        self.assertEqual(len(tables), 1)
        actual = [[cell["text"] for cell in row["cells"]] for row in tables[0]["rows"]]
        self.assertEqual(actual, [["Sample", "Alpha", "Beta"], ["S1", "1.0", "2.0"], ["S2", "3.0", "4.0"]])
        equations = self.document["equation_candidates"]
        self.assertEqual(len(equations), 1)
        self.assertIn("α + β = γ", equations[0]["raw_text"])
        self.assertEqual(equations[0]["label"], "1")

    def test_contract_init_success_and_missing_field(self):
        result_path = self.synthetic_out / "result.json"
        initialized = run([sys.executable, str(CONTRACT), "init", "--case", str(FIXTURES / "case.json"),
                           "--document", str(self.synthetic_out / "document.json"), "--result", str(result_path)])
        self.assertEqual(initialized.returncode, 0, initialized.stderr)
        result = load(result_path)
        self.assertEqual(result["case_id"], "synthetic-layout-001")
        self.assertIsNone(result["document"])
        self.assertEqual(result["status"], "partial")
        placeholder = load(result_path)
        placeholder["document"] = {"path": "document.json"}
        placeholder["tables"] = []
        placeholder["status"] = "success"
        save(result_path, placeholder)
        rejected = run([sys.executable, str(CONTRACT), "check", "--case", str(FIXTURES / "case.json"),
                        "--result", str(result_path), "--report", str(self.synthetic_out / "validation-placeholder.json")])
        self.assertEqual(rejected.returncode, 1)
        self.assertIn("unfinished_case", rejected.stdout)
        save(result_path, result)
        result["document"] = {"path": "document.json", "sha256": self.document["source"]["sha256"]}
        result["tables"] = self.document["table_candidates"]
        result["status"] = "success"
        result["uncertainty"] = []
        result["changes"].append({"action": "synthetic_test_finalized"})
        populated_sources = result["sources"]
        result["sources"] = []
        save(result_path, result)
        empty_sources = run([sys.executable, str(CONTRACT), "check", "--case", str(FIXTURES / "case.json"),
                             "--result", str(result_path), "--report", str(self.synthetic_out / "validation-empty-sources.json")])
        self.assertEqual(empty_sources.returncode, 1)
        self.assertIn("at least one source", empty_sources.stdout)
        result["sources"] = populated_sources
        save(result_path, result)
        checked = run([sys.executable, str(CONTRACT), "check", "--case", str(FIXTURES / "case.json"),
                       "--result", str(result_path), "--report", str(self.synthetic_out / "validation.json")])
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        del result["tables"]
        save(result_path, result)
        failed = run([sys.executable, str(CONTRACT), "check", "--case", str(FIXTURES / "case.json"),
                      "--result", str(result_path), "--report", str(self.synthetic_out / "validation-missing.json")])
        self.assertEqual(failed.returncode, 1)

    def test_targeted_region_preview_and_missing_region(self):
        table_id = self.document["table_candidates"][0]["id"]
        out = OUTPUTS / "region-crop"
        completed = run([sys.executable, str(REGION_RENDERER), "--document", str(self.synthetic_out / "document.json"),
                         "--pdf", str(self.synthetic_pdf), "--output-dir", str(out), "--region", table_id])
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = load(out / "region_previews.json")
        self.assertEqual(report["status"], "success")
        record = report["regions"][0]
        self.assertEqual(record["kind"], "table")
        self.assertEqual(record["source_sha256"], self.document["source"]["sha256"])
        self.assertEqual(record["dpi"], 300)
        image_path = Path(record["path"])
        self.assertTrue(image_path.is_file())
        image = plt.imread(image_path)
        self.assertLessEqual(abs(image.shape[1] - record["crop_pixels"]["width"]), 2)
        self.assertLessEqual(abs(image.shape[0] - record["crop_pixels"]["height"]), 2)
        missing_out = OUTPUTS / "region-crop-missing"
        missing = run([sys.executable, str(REGION_RENDERER), "--document", str(self.synthetic_out / "document.json"),
                       "--pdf", str(self.synthetic_pdf), "--output-dir", str(missing_out), "--region", "not-a-region"])
        self.assertEqual(missing.returncode, 1)
        self.assertEqual(load(missing_out / "region_previews.json")["status"], "failed")

    def test_undetermined_instead_of_fabrication(self):
        result_path = self.synthetic_out / "undetermined.json"
        result = {
            "case_id": "synthetic-layout-001", "document": None, "tables": None,
            "status": "undetermined", "sources": [],
            "uncertainty": [{"type": "insufficient_information", "message": "No readable source content was supplied."}],
            "changes": [{"action": "marked_undetermined"}],
        }
        save(result_path, result)
        checked = run([sys.executable, str(CONTRACT), "check", "--case", str(FIXTURES / "case.json"),
                       "--result", str(result_path), "--report", str(self.synthetic_out / "validation-undetermined.json")])
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertIn("valid", checked.stdout)

    def test_missing_pdf_fails_nonzero_with_record(self):
        out = OUTPUTS / "missing"
        completed = run([sys.executable, str(PARSER), "--pdf", str(FIXTURES / "does-not-exist.pdf"),
                         "--output-dir", str(out), "--work-dir", str(ROOT / "tests" / "work" / "missing")])
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(load(out / "document.json")["status"], "failed")

    def test_image_only_pdf_and_ocr_unavailable_path(self):
        source_image = self.synthetic_out / "previews" / "page-0001.png"
        scanned_pdf = FIXTURES / "synthetic-image-only.pdf"
        image = plt.imread(source_image)
        height, width = image.shape[:2]
        figure = plt.figure(figsize=(width / 180, height / 180), dpi=180)
        axis = figure.add_axes([0, 0, 1, 1])
        axis.imshow(image)
        axis.axis("off")
        figure.savefig(scanned_pdf, dpi=180)
        plt.close(figure)
        out = OUTPUTS / "image-only"
        completed = run([sys.executable, str(PARSER), "--pdf", str(scanned_pdf), "--output-dir", str(out),
                         "--work-dir", str(ROOT / "tests" / "work" / "image-only"), "--ocr", "auto"])
        self.assertEqual(completed.returncode, 0, completed.stderr)
        document = load(out / "document.json")
        self.assertEqual(document["pages"][0]["native_word_count"], 0)
        if shutil.which("tesseract"):
            self.assertIn(document["pages"][0]["ocr"]["status"], {"success", "empty", "failed"})
        else:
            self.assertEqual(document["pages"][0]["ocr"]["status"], "unavailable")
            self.assertEqual(document["status"], "partial")
        self.assertTrue(document["uncertainty"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "nanopublication-evidence"
DEVELOPMENT = ROOT.parent / "development"
SCRIPT = ROOT / "scripts" / "nanopub_prepare.py"
SPEC = importlib.util.spec_from_file_location("nanopub_prepare", SCRIPT)
PREPARE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PREPARE)


class NanopubPrepareTests(unittest.TestCase):
    def test_text_preparation_and_offsets(self):
        output = DEVELOPMENT / "prepare-text"
        command = [
            sys.executable,
            str(SCRIPT),
            "--source", "S001=" + str(ROOT / "examples" / "synthetic_source.txt"),
            "--output-dir", str(output),
        ]
        completed = subprocess.run(command, cwd=DEVELOPMENT, capture_output=True, text=True)
        self.assertEqual(0, completed.returncode, completed.stderr)
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual("success", manifest["status"])
        self.assertEqual(1, len(manifest["sources"]))
        record = manifest["sources"][0]
        original = (ROOT / "examples" / "synthetic_source.txt").read_bytes()
        self.assertEqual(hashlib.sha256(original).hexdigest(), record["content_sha256"])
        self.assertEqual(hashlib.sha256(original).hexdigest(), record["extracted_text_sha256"])
        extracted = (output / "S001.txt").read_bytes()
        text = extracted.decode("utf-8")
        index = json.loads((output / "S001.blocks.json").read_text(encoding="utf-8"))
        self.assertEqual(4, len(index["blocks"]))
        self.assertEqual(1, len(index["pages"]))
        for block in index["blocks"]:
            self.assertEqual(block["text"], text[block["char_start"]:block["char_end"]])
            self.assertEqual(hashlib.sha256(block["text"].encode("utf-8")).hexdigest(), block["text_sha256"])

    def test_missing_source_returns_nonzero_and_honest_manifest(self):
        output = DEVELOPMENT / "prepare-missing"
        completed = subprocess.run([
            sys.executable,
            str(SCRIPT),
            "--source", "S404=" + str(DEVELOPMENT / "does-not-exist.pdf"),
            "--output-dir", str(output),
        ], cwd=DEVELOPMENT, capture_output=True, text=True)
        self.assertEqual(1, completed.returncode)
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual("partial", manifest["status"])
        self.assertEqual([], manifest["sources"])
        self.assertEqual("source_preparation_failed", manifest["errors"][0]["code"])

    def test_page_index_preserves_blank_page_and_offsets(self):
        text = "First paragraph.\n\nSecond line.\f\fThird page."
        pages, blocks = PREPARE.index_text("S001", text)
        self.assertEqual(3, len(pages))
        self.assertFalse(pages[1]["text_present"])
        self.assertEqual(0, pages[1]["block_count"])
        self.assertEqual(3, len(blocks))
        for block in blocks:
            self.assertEqual(block["text"], text[block["char_start"]:block["char_end"]])

    def test_whitespace_equivalent_duplicate_id_is_rejected(self):
        output = DEVELOPMENT / "prepare-duplicate"
        source = ROOT / "examples" / "synthetic_source.txt"
        completed = subprocess.run([
            sys.executable,
            str(SCRIPT),
            "--source", "S001=" + str(source),
            "--source", "S001 =" + str(source),
            "--output-dir", str(output),
        ], cwd=DEVELOPMENT, capture_output=True, text=True)
        self.assertEqual(1, completed.returncode)
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(1, len(manifest["sources"]))
        self.assertIn("Duplicate normalized source ID", manifest["errors"][-1]["message"])

    def test_empty_extraction_is_an_explicit_failure(self):
        output = DEVELOPMENT / "prepare-empty"
        output.mkdir(parents=True, exist_ok=True)
        empty = output / "empty.txt"
        empty.write_bytes(b"")
        completed = subprocess.run([
            sys.executable,
            str(SCRIPT),
            "--source", "S000=" + str(empty),
            "--output-dir", str(output),
        ], cwd=DEVELOPMENT, capture_output=True, text=True)
        self.assertEqual(1, completed.returncode)
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual([], manifest["sources"])
        self.assertIn("No text was extracted", manifest["errors"][0]["message"])

    def test_blank_page_is_partial_even_with_zero_exit(self):
        output = DEVELOPMENT / "prepare-blank-page"
        output.mkdir(parents=True, exist_ok=True)
        source = output / "blank-page.txt"
        source.write_bytes("Alpha evidence.\n\f \n\f".encode("utf-8"))
        completed = subprocess.run([
            sys.executable,
            str(SCRIPT),
            "--source", "SBLANK=" + str(source),
            "--output-dir", str(output),
        ], cwd=DEVELOPMENT, capture_output=True, text=True)
        self.assertEqual(0, completed.returncode, completed.stderr)
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual("partial", manifest["status"])
        self.assertEqual([2], manifest["sources"][0]["blank_or_image_only_pages"])
        self.assertEqual("page_requires_visual_or_ocr_review", manifest["errors"][0]["code"])

    def test_unsafe_source_id_is_rejected(self):
        with self.assertRaises(ValueError):
            PREPARE.parse_source("../escape=" + str(ROOT / "examples" / "synthetic_source.txt"))

    def test_real_pdf_preparation_separates_original_and_text_hashes(self):
        output = DEVELOPMENT / "prepare-pdf"
        output.mkdir(parents=True, exist_ok=True)
        os.environ["MPLCONFIGDIR"] = str(DEVELOPMENT / "mplconfig")
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        pdf = output / "synthetic.pdf"
        figure = plt.figure(figsize=(6, 3))
        figure.text(0.1, 0.7, "SYNTHETIC FIXTURE - NOT A REAL PUBLICATION", fontsize=10)
        figure.text(0.1, 0.45, "PX-7 achieved an efficiency of 18.4% under L1.", fontsize=12)
        figure.savefig(pdf, format="pdf")
        plt.close(figure)
        completed = subprocess.run([
            sys.executable,
            str(SCRIPT),
            "--source", "SPDF=" + str(pdf),
            "--output-dir", str(output),
        ], cwd=DEVELOPMENT, capture_output=True, text=True)
        self.assertEqual(0, completed.returncode, completed.stderr)
        manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
        record = manifest["sources"][0]
        extracted = (output / "SPDF.txt").read_bytes()
        self.assertEqual(hashlib.sha256(pdf.read_bytes()).hexdigest(), record["content_sha256"])
        self.assertEqual(hashlib.sha256(extracted).hexdigest(), record["extracted_text_sha256"])
        self.assertNotEqual(record["content_sha256"], record["extracted_text_sha256"])
        self.assertIn("18.4%", extracted.decode("utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

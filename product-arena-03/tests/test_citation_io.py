#!/usr/bin/env python3
"""Synthetic citation_io tests; no official cases or external records are used."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "reference-citation-manager" / "scripts" / "citation_io.py"
AUDIT_SCRIPT = ROOT / "reference-citation-manager" / "scripts" / "citation_audit.py"
RUNTIME = ROOT / "tests" / "runtime" / "citation-io"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


MODULE = load_module("citation_io", SCRIPT)
AUDIT = load_module("citation_audit_for_io_tests", AUDIT_SCRIPT)


def dump(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class CitationIOTests(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.root = RUNTIME / self.id().rsplit(".", 1)[-1]
        self.root.mkdir(parents=True, exist_ok=True)
        for child in self.root.iterdir():
            if child.is_symlink() or child.is_file():
                child.unlink()
            elif child.is_dir():
                shutil.rmtree(child)

    def invoke(self, arguments: list[str]) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = MODULE.main(arguments)
        return code, stdout.getvalue(), stderr.getvalue()

    def convert(self, source_name: str, data: bytes, target: str, *, require_lossless: bool = False,
                output_name: str | None = None, from_format: str = "auto") -> tuple[int, Path, Path, dict | None]:
        source = self.root / source_name
        source.write_bytes(data)
        output = self.root / (output_name or f"converted.{target}")
        report = self.root / "conversion-report.json"
        arguments = ["convert", "--input", str(source), "--from", from_format,
                     "--output", str(output), "--to", target, "--report", str(report)]
        if require_lossless:
            arguments.append("--require-lossless")
        code, _, _ = self.invoke(arguments)
        return code, output, report, load(report) if report.exists() else None

    def basic_library(self, entries: list[tuple[str, str, str]] | None = None) -> bytes:
        entries = entries if entries is not None else [("one", "First library title", "10.1234/first")]
        chunks = []
        for key, title, doi in entries:
            chunks.append(f"@article{{{key},\n  title={{{title}}},\n  author={{Doe, Jane}},\n  year={{2024}},\n  doi={{{doi}}}\n}}\n")
        return "\n".join(chunks).encode("utf-8")

    def import_fixture(self, manuscript: bytes, library: bytes | None = None, *, name: str = "manuscript.md"):
        case = self.root / "case.json"
        source = self.root / name
        library_path = self.root / ("library.ris" if (library or b"").startswith((b"TY", b"\xef\xbb\xbfTY")) else "library.bib")
        dump(case, {"case_id": "synthetic-I/O-实例"})
        source.write_bytes(manuscript)
        library_path.write_bytes(library if library is not None else self.basic_library())
        workspace = self.root / "workspace.json"
        report = self.root / "import-report.json"
        code, stdout, stderr = self.invoke([
            "import", "--case", str(case), "--manuscript", str(source), "--library", str(library_path),
            "--output", str(workspace), "--report", str(report),
        ])
        self.assertEqual(code, 0, stderr)
        return source, library_path, workspace, load(workspace), load(report)

    def renumbered(self, workspace: dict) -> dict:
        prepared = AUDIT.prepare(workspace)
        for occurrence in prepared["citation_occurrences"]:
            occurrence["is_citation"] = True
        return AUDIT.renumber(prepared)

    def apply_fixture(self, source: Path, workspace_data: dict):
        workspace = self.root / "renumbered.json"
        output = self.root / "revised.md"
        report = self.root / "apply-report.json"
        final = self.root / "final.json"
        dump(workspace, workspace_data)
        code, stdout, stderr = self.invoke([
            "apply", "--workspace", str(workspace), "--output", str(output),
            "--report", str(report), "--final-workspace", str(final),
        ])
        return code, output, report, final, stderr

    def test_bibtex_nested_braces_quotes_comments_and_author_order(self) -> None:
        source = b"""% synthetic comment
@article{KeepKey,
  title={The {Nested {Brace}} Title}, % comment between fields
  author={Doe, Jane and {ACME Research}},
  year=\"2024\",
  journal={Synthetic Journal}
}
@comment{This synthetic directive is not a reference record.}
"""
        code, output, _, report = self.convert("nested.bib", source, "csl-json", require_lossless=True)
        self.assertEqual(code, 0, report)
        record = load(output)[0]
        self.assertEqual(record["id"], "KeepKey")
        self.assertEqual(record["title"], "The {Nested {Brace}} Title")
        self.assertEqual(record["author"], [{"family": "Doe", "given": "Jane"}, {"literal": "ACME Research"}])
        self.assertEqual(record["issued"], {"date-parts": [[2024]]})
        self.assertEqual(report["status"], "pass")

    def test_ris_bom_crlf_repeated_authors_continuations_unknown_tags(self) -> None:
        source = (b"\xef\xbb\xbfTY  - JOUR\r\nAU  - Doe, Jane\r\nAU  - ACME Consortium\r\n"
                  b"TI  - A long\r\n continued title\r\nPY  - 2023\r\n"
                  b"ZZ  - first\r\nZZ  - second\r\nER  - \r\n")
        code, output, _, report = self.convert("authors.ris", source, "csl-json", require_lossless=True)
        self.assertEqual(code, 2)
        record = load(output)[0]
        self.assertEqual(record["author"], [{"literal": "Doe, Jane"}, {"literal": "ACME Consortium"}])
        self.assertEqual(record["title"], "A long\n continued title")
        unknown = [field for field in report["records"][0]["unmapped_fields"] if field["source_field"] == "ZZ"]
        self.assertEqual([field["source_values"][0] for field in unknown], ["first", "second"])
        self.assertIn("TY  - JOUR", report["records"][0]["raw_record"])
        self.assertEqual(report["input"]["encoding"], "utf-8-sig")

    def test_csl_literal_structured_authors_and_publication_date(self) -> None:
        source = [{
            "id": "csl-1", "type": "article-journal", "title": "Synthetic",
            "author": [{"literal": "Team X"}, {"family": "Li", "given": "Ming"}],
            "issued": {"date-parts": [[2020, 5, 2]]}, "accessed": {"date-parts": [[2026, 1, 1]]},
        }]
        code, output, _, report = self.convert("authors.json", json.dumps(source).encode(), "csl-json")
        self.assertEqual(code, 0)
        record = load(output)[0]
        self.assertEqual(record["author"], source[0]["author"])
        self.assertEqual(record["issued"], {"date-parts": [[2020, 5, 2]]})
        code_bib, bib_output, _, report_bib = self.convert(
            "authors-dates.json", json.dumps(source).encode(), "bibtex", require_lossless=True)
        self.assertEqual(code_bib, 2)
        self.assertIn("year = {2020}", bib_output.read_text(encoding="utf-8"))
        self.assertNotIn("year = {2026}", bib_output.read_text(encoding="utf-8"))
        self.assertTrue(any("accessed" in warning for warning in report_bib["warnings"]))

    def test_deterministic_repeat_conversion_and_hashes(self) -> None:
        data = self.basic_library([("stable", "Same input", "10.1234/stable")])
        code1, output1, _, report1 = self.convert("repeat.bib", data, "csl-json", output_name="one.json")
        code2, output2, _, report2 = self.convert("repeat.bib", data, "csl-json", output_name="two.json")
        self.assertEqual((code1, code2), (0, 0))
        self.assertEqual(output1.read_bytes(), output2.read_bytes())
        self.assertEqual(load(output1)[0]["id"], "stable")
        self.assertEqual(report1["output"]["sha256"], report2["output"]["sha256"])
        self.assertEqual(hashlib.sha256(output1.read_bytes()).hexdigest(), report1["output"]["sha256"])

    def test_exact_duplicate_ris_records_get_deterministic_suffix(self) -> None:
        ris = b"TY  - JOUR\r\nTI  - Same\r\nPY  - 2024\r\nER  - \r\n\r\nTY  - JOUR\r\nTI  - Same\r\nPY  - 2024\r\nER  - \r\n"
        code, output, _, _ = self.convert("duplicates.ris", ris, "csl-json", require_lossless=True)
        self.assertEqual(code, 0)
        first, second = load(output)
        self.assertTrue(first["id"].startswith("ref-"))
        self.assertEqual(second["id"], first["id"] + "-2")

    def test_duplicate_bibtex_keys_are_not_preserved_as_unique_ids(self) -> None:
        data = (b"@article{Dup,title={One}}\n@article{Dup,title={Two}}\n")
        code, output, _, _ = self.convert("duplicate-keys.bib", data, "csl-json")
        self.assertEqual(code, 0)
        ids = [record["id"] for record in load(output)]
        self.assertNotIn("Dup", ids)
        self.assertEqual(len(set(ids)), 2)

    def test_article_number_never_becomes_page_range(self) -> None:
        data = json.dumps([{"id": "article-number", "type": "article-journal",
                            "title": "Numbered", "article-number": "12345"}]).encode()
        code, bib, _, _ = self.convert("article-number.json", data, "bibtex", require_lossless=True)
        self.assertEqual(code, 0)
        text = bib.read_text(encoding="utf-8")
        self.assertIn("eid = {12345}", text)
        self.assertNotIn("pages", text)
        code, ris, _, _ = self.convert("article-number.json", data, "ris", require_lossless=True)
        self.assertEqual(code, 0)
        self.assertIn("C7  - 12345", ris.read_text(encoding="utf-8"))
        self.assertNotIn("SP  -", ris.read_text(encoding="utf-8"))

    def test_lossless_exit_zero_two_and_output_presence(self) -> None:
        clean = b"TY  - JOUR\nAU  - Doe, Jane\nTI  - Clean\nPY  - 2024\nER  - \n"
        code, output, report_path, report = self.convert("clean.ris", clean, "bibtex", require_lossless=True)
        self.assertEqual(code, 0)
        self.assertTrue(output.is_file())
        self.assertEqual(report["status"], "pass")
        dirty = clean.replace(b"PY  - 2024", b"PY  - 2024\nN1  - Unrepresented note")
        code, output, _, report = self.convert("dirty.ris", dirty, "bibtex", require_lossless=True)
        self.assertEqual(code, 2)
        self.assertTrue(output.is_file())
        self.assertEqual(report["status"], "pass_with_warnings")
        self.assertEqual(report["counts"]["records_with_unmapped_fields"], 1)

    def test_parse_error_exit_one_and_no_target_output(self) -> None:
        code, output, report, _ = self.convert("broken.bib", b"@article{broken,title={unterminated}", "ris")
        self.assertEqual(code, 1)
        self.assertFalse(output.exists())
        self.assertFalse(report.exists())

    def test_auto_extension_content_validation_and_input_overwrite_rejection(self) -> None:
        code, output, _, _ = self.convert("wrong.bib", b"TY  - JOUR\nTI  - Not BibTeX\nER  -\n", "ris")
        self.assertEqual(code, 1)
        self.assertFalse(output.exists())
        source = self.root / "same.bib"
        source.write_bytes(b"@article{key,title={Keep}}\n")
        original = source.read_bytes()
        code, _, _ = self.invoke(["convert", "--input", str(source), "--from", "auto", "--output", str(source),
                                  "--to", "ris", "--report", str(self.root / "same-report.json")])
        self.assertEqual(code, 1)
        self.assertEqual(source.read_bytes(), original)

    def test_markdown_fenced_code_is_excluded_without_candidate_classification(self) -> None:
        manuscript = ("# Intro\n\nClaim [1].\n\n```python\nvalues = [1, 2]\n```\n\n"
                      "## References\n[1] Visible reference\n").encode()
        _, _, _, workspace, _ = self.import_fixture(manuscript, b"@misc{key,title={Unbound}}\n")
        code = next(block for block in workspace["blocks"] if block["kind"] == "code")
        self.assertFalse(code["parse_numeric_citations"])
        self.assertIn("fenced code", code["exclusion_reason"])
        self.assertNotIn("citation_occurrences", workspace)
        self.assertEqual(workspace["citation_links"], [])
        self.assertEqual(workspace["case_id"], "synthetic-I/O-实例")

    def test_reference_heading_inside_terminal_fenced_code_is_not_bibliography(self) -> None:
        manuscript = ("# Code only\n\n```text\nReferences\n[1] not a visible bibliography\n```\n").encode()
        _, _, _, workspace, report = self.import_fixture(manuscript, b"@misc{key,title={Unbound}}\n")
        self.assertEqual(workspace["references"], [])
        self.assertEqual(workspace["bibliography_entries"], [])
        self.assertIsNone(workspace["io_manifest"]["bibliography"])
        self.assertEqual(len(workspace["blocks"]), 2)
        self.assertEqual(workspace["blocks"][1]["kind"], "code")
        self.assertTrue(any("no terminal numeric bibliography" in warning for warning in report["warnings"]))

    def test_apply_preserves_validated_v1_exclusion_spans(self) -> None:
        text = "Claim [2,1]; array[2-1]\n\nReferences\n[1] One\n[2] Two\n"
        source, _, _, workspace, _ = self.import_fixture(text.encode())
        block = workspace["blocks"][0]
        start = block["text"].index("[2-1]")
        block["exclude_spans"] = [{"start": start, "end": start + 5, "reason": "array notation"}]
        prepared = AUDIT.prepare(workspace)
        self.assertEqual(len(prepared["citation_occurrences"]), 1)
        prepared["citation_occurrences"][0]["is_citation"] = True
        changed = AUDIT.renumber(prepared)
        code, output, _, final_path, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 0, stderr)
        self.assertIn("Claim [1, 2]; array[2-1]", output.read_text(encoding="utf-8"))
        final = load(final_path)
        self.assertEqual(final["blocks"][0]["exclude_spans"][0]["reason"], "array notation")
        reprepared = AUDIT.prepare(final)
        self.assertEqual(len(reprepared["citation_occurrences"]), 1)

    def test_numeric_bibliography_styles_spans_stable_ids_and_unverified(self) -> None:
        for style, prefix in (("bracket", "[{n}] "), ("fullwidth_bracket", "［{n}］ "), ("dot", "{n}. ")):
            with self.subTest(style=style):
                self.setUp()
                text = "Body [1].\n\n参考文献\n" + prefix.format(n=1) + "Visible exact text  \n"
                _, _, _, workspace, _ = self.import_fixture(text.encode(), name=f"{style}.txt")
                entry = workspace["bibliography_entries"][0]
                reference = workspace["references"][0]
                expected = "ref-" + hashlib.sha256(b"Visible exact text  ").hexdigest()
                self.assertEqual(reference["reference_id"], expected)
                self.assertEqual(entry["formatted_text"], "Visible exact text  ")
                self.assertEqual(reference["number"], 1)
                self.assertTrue(reference["in_bibliography"])
                self.assertEqual(reference["verification"]["status"], "unverified")
                self.assertEqual(reference["title"], "")
                self.assertEqual(workspace["io_manifest"]["bibliography"]["prefix_style"], style)
                origin = entry["origin"]
                self.assertEqual(text[origin["start"]:origin["end"]], origin["original_text"])

    def test_unique_exact_normalized_doi_binds_and_enriches_with_provenance(self) -> None:
        manuscript = b"Claim [1].\n\nReferences\n[1] DOI: 10.1234/ABC\n"
        library = self.basic_library([("bound", "Safely parsed title", "https://doi.org/10.1234/abc")])
        _, _, _, workspace, report = self.import_fixture(manuscript, library)
        reference = workspace["references"][0]
        self.assertEqual(reference["title"], "Safely parsed title")
        self.assertEqual(reference["authors"], [{"family": "Doe", "given": "Jane"}])
        self.assertEqual(reference["verification"]["status"], "unverified")
        self.assertEqual(reference["doi"], "10.1234/abc")
        self.assertEqual(workspace["library_records"][0]["binding_status"], "bound")
        self.assertEqual(workspace["library_records"][0]["bound_reference_id"], reference["reference_id"])
        self.assertEqual(report["counts"]["bound_records"], 1)

    def test_ambiguous_or_title_only_library_match_never_binds(self) -> None:
        manuscript = b"Claim [1].\n\nReferences\n[1] Same title but no identifier\n"
        library = self.basic_library([("a", "Same title but no identifier", "10.1234/same"),
                                      ("b", "Other", "https://doi.org/10.1234/SAME")])
        _, _, _, workspace, report = self.import_fixture(manuscript, library)
        self.assertEqual(workspace["references"][0]["title"], "")
        self.assertTrue(all(record["binding_status"] == "unresolved" for record in workspace["library_records"]))
        self.assertEqual(report["counts"]["bound_records"], 0)

    def test_citation_swap_and_bibliography_reorder_apply(self) -> None:
        manuscript = b"Alpha [2], beta [1].\n\nReferences\n[1] First visible\n[2] Second visible\n"
        library = self.basic_library([("unbound", "No DOI binding", "10.1234/other")])
        source, _, _, workspace, _ = self.import_fixture(manuscript, library)
        changed = self.renumbered(workspace)
        code, output, report_path, final_path, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 0, stderr)
        text = output.read_text(encoding="utf-8")
        self.assertIn("Alpha [1], beta [2].", text)
        self.assertLess(text.index("[1] Second visible"), text.index("[2] First visible"))
        self.assertEqual(load(report_path)["verification"]["visible_bibliography_match"], True)
        final = load(final_path)
        self.assertEqual([entry["number"] for entry in final["bibliography_entries"]], [1, 2])
        self.assertNotIn("citation_occurrences", final)

    def test_crlf_bom_and_non_target_bytes_preserved(self) -> None:
        text = "Intro [2] then [1].\r\n\r\nReferences\r\n［1］ One\r\n［2］ Two\r\n"
        source, _, _, workspace, _ = self.import_fixture(b"\xef\xbb\xbf" + text.encode(), name="crlf.txt")
        changed = self.renumbered(workspace)
        workspace_path = self.root / "renumbered.json"
        dump(workspace_path, changed)
        output = self.root / "revised.txt"
        code, _, _ = self.invoke(["apply", "--workspace", str(workspace_path), "--output", str(output),
                                  "--report", str(self.root / "apply.json"),
                                  "--final-workspace", str(self.root / "final.json")])
        self.assertEqual(code, 0)
        raw = output.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotRegex(raw, rb"(?<!\r)\n")
        self.assertIn("［1］ Two\r\n［2］ One\r\n", raw.decode("utf-8-sig"))
        final = load(self.root / "final.json")
        self.assertEqual(final["io_manifest"]["source"]["encoding"], "utf-8-sig")
        self.assertEqual(final["io_manifest"]["source"]["newline"], "crlf")
        self.assertEqual(final["source_artifact"]["sha256"], hashlib.sha256(raw).hexdigest())

    def test_stale_source_hash_rejected_without_output(self) -> None:
        source, _, _, workspace, _ = self.import_fixture(b"Body [1].\n\nReferences\n[1] One\n")
        changed = self.renumbered(workspace)
        source.write_bytes(source.read_bytes() + b"stale\n")
        code, output, report, final, _ = self.apply_fixture(source, changed)
        self.assertEqual(code, 1)
        self.assertFalse(output.exists())
        self.assertFalse(final.exists())
        self.assertEqual(load(report)["status"], "fail")
        self.assertIn("SHA-256", load(report)["errors"][0]["message"])

    def test_stale_and_out_of_range_spans_rejected(self) -> None:
        source, _, _, workspace, _ = self.import_fixture(b"Body [1].\n\nReferences\n[1] One\n")
        changed = self.renumbered(workspace)
        changed["blocks"][0]["origin"]["start"] += 1
        code, output, _, final, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 1)
        self.assertIn("stale", stderr)
        self.assertFalse(output.exists())
        self.assertFalse(final.exists())

        self.setUp()
        source, _, _, workspace, _ = self.import_fixture(b"Body [1].\n\nReferences\n[1] One\n")
        changed = self.renumbered(workspace)
        changed["bibliography_entries"][0]["origin"]["end"] = 100000
        code, output, _, _, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 1)
        self.assertIn("out-of-range", stderr)
        self.assertFalse(output.exists())

    def test_overlapping_body_spans_rejected(self) -> None:
        source, _, _, workspace, _ = self.import_fixture(b"First [1].\n\nSecond paragraph.\n\nReferences\n[1] One\n")
        changed = self.renumbered(workspace)
        changed["blocks"][1]["origin"] = dict(changed["blocks"][0]["origin"])
        code, output, _, _, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 1)
        self.assertIn("overlapping", stderr)
        self.assertFalse(output.exists())

    def test_no_output_promotion_when_fresh_verification_fails(self) -> None:
        source, _, _, workspace, _ = self.import_fixture(b"Body [1].\n\nReferences\n[1] One\n")
        changed = self.renumbered(workspace)
        changed["blocks"][0]["text"] = "```\n[1]\n```"
        code, output, report, final, _ = self.apply_fixture(source, changed)
        output.write_text("sentinel must survive failed verification", encoding="utf-8")
        # Re-run because the first failure quite correctly did not create output.
        code, output, report, final, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 1)
        self.assertEqual(output.read_text(encoding="utf-8"), "sentinel must survive failed verification")
        self.assertFalse(final.exists())
        self.assertFalse(load(report)["verification"]["output_promoted"])

    def test_final_reextraction_hash_and_no_blind_link_carry(self) -> None:
        source, _, _, workspace, _ = self.import_fixture(b"Body [1].\n\nReferences\n[1] One\n")
        changed = self.renumbered(workspace)
        changed["citation_links"] = [{"occurrence_id": "stale@0", "claim": "must not carry", "assessments": []}]
        code, output, _, final_path, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 0, stderr)
        final = load(final_path)
        self.assertEqual(final["source_artifact"]["path"], str(output.resolve()))
        self.assertEqual(final["source_artifact"]["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())
        self.assertEqual(final["citation_links"], [])
        self.assertNotIn("citation_occurrences", final)
        for block in final["blocks"]:
            self.assertEqual(block["origin"]["path"], str(output.resolve()))

    def test_unrelated_cwd_cli_invocation(self) -> None:
        case = self.root / "case.json"
        manuscript = self.root / "absolute.md"
        library = self.root / "library.bib"
        output = self.root / "workspace.json"
        report = self.root / "report.json"
        dump(case, {"case_id": "absolute-paths"})
        manuscript.write_text("Body [1].\n\nReferences\n[1] One\n", encoding="utf-8")
        library.write_bytes(self.basic_library())
        unrelated = ROOT / "tests" / "runtime" / "unrelated"
        unrelated.mkdir(parents=True, exist_ok=True)
        environment = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
        completed = subprocess.run([
            sys.executable, str(SCRIPT), "import", "--case", str(case), "--manuscript", str(manuscript),
            "--library", str(library), "--output", str(output), "--report", str(report),
        ], cwd=unrelated, env=environment, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(load(output)["case_id"], "absolute-paths")

    def test_non_utf8_and_unsupported_manuscript_fail_cleanly(self) -> None:
        case = self.root / "case.json"
        dump(case, {"case_id": "bad-encoding"})
        manuscript = self.root / "bad.md"
        manuscript.write_bytes(b"\xff\xfe")
        library = self.root / "library.bib"
        library.write_bytes(self.basic_library())
        output = self.root / "never.json"
        code, _, stderr = self.invoke(["import", "--case", str(case), "--manuscript", str(manuscript),
                                       "--library", str(library), "--output", str(output),
                                       "--report", str(self.root / "report.json")])
        self.assertEqual(code, 1)
        self.assertIn("UTF-8", stderr)
        self.assertFalse(output.exists())
        manuscript.write_bytes(b"Body\n")
        other = self.root / "bad.docx"
        other.write_bytes(b"Body\n")
        code, _, stderr = self.invoke(["import", "--case", str(case), "--manuscript", str(other),
                                       "--library", str(library), "--output", str(output),
                                       "--report", str(self.root / "report.json")])
        self.assertEqual(code, 1)
        self.assertIn(".txt", stderr)

    def test_failure_report_never_overwrites_protected_inputs(self) -> None:
        for role in ("workspace", "manuscript", "library", "case"):
            with self.subTest(role=role):
                self.setUp()
                source, library, _, workspace, _ = self.import_fixture(
                    b"Body [1].\n\nReferences\n[1] One\n")
                changed = self.renumbered(workspace)
                apply_workspace = self.root / "renumbered.json"
                dump(apply_workspace, changed)
                protected = {
                    "workspace": apply_workspace, "manuscript": source,
                    "library": library, "case": self.root / "case.json",
                }
                original_bytes = {name: path.read_bytes() for name, path in protected.items()}
                report = protected[role]
                if role == "manuscript":
                    report = source.parent / "alias-directory" / ".." / source.name
                output, final = self.root / "revised.md", self.root / "final.json"
                code, _, stderr = self.invoke([
                    "apply", "--workspace", str(apply_workspace), "--output", str(output),
                    "--report", str(report), "--final-workspace", str(final),
                ])
                self.assertEqual(code, 1)
                self.assertIn("must differ", stderr)
                for name, path in protected.items():
                    self.assertEqual(path.read_bytes(), original_bytes[name], name)
                self.assertFalse(output.exists())
                self.assertFalse(final.exists())

    def test_ris_rejects_record_boundary_injection_and_decoded_lone_cr(self) -> None:
        injected = [{"id": "bad", "type": "document",
                     "title": "A\nER  - \nTY  - JOUR\nTI  - B"}]
        code, output, report_path, report = self.convert(
            "injection.json", json.dumps(injected).encode(), "ris", output_name="injected.ris")
        self.assertEqual(code, 1)
        self.assertFalse(output.exists())
        self.assertFalse(report_path.exists())
        self.assertIsNone(report)

        self.setUp()
        lone_cr = [{"id": "bad-cr", "type": "document", "title": "A\rB"}]
        code, output, report_path, report = self.convert(
            "lone-cr.json", json.dumps(lone_cr).encode(), "ris", output_name="lone-cr.ris")
        self.assertEqual(code, 1)
        self.assertFalse(output.exists())
        self.assertFalse(report_path.exists())
        self.assertIsNone(report)

    def test_ris_serializer_preserves_harmless_continuation(self) -> None:
        source = [{"id": "safe", "type": "document", "title": "A\n continued title"}]
        code, output, _, report = self.convert(
            "continuation.json", json.dumps(source).encode(), "ris", require_lossless=True)
        self.assertEqual(code, 0, report)
        self.assertIn("TI  - A\n continued title", output.read_text(encoding="utf-8"))
        reparsed = MODULE.parse_ris(output.read_text(encoding="utf-8"))
        self.assertEqual(len(reparsed), 1)
        self.assertEqual(reparsed[0]["title"], "A\n continued title")

    def test_bibtex_concatenation_is_preserved_with_lossless_warning(self) -> None:
        self.assertEqual(MODULE.decode_bib_value(r'"foo" # "bar"'),
                         (r'"foo" # "bar"', "expression"))
        self.assertEqual(MODULE.decode_bib_value(r'"foo # bar"'), ("foo # bar", "quoted"))
        self.assertEqual(MODULE.decode_bib_value(r'"foo \" # bar"'), (r'foo \" # bar', "quoted"))
        self.assertEqual(MODULE.decode_bib_value(r'{foo # bar}'), ("foo # bar", "braced"))
        source = b'''@string{known = "SHOULD NOT BE EVALUATED"}
@article{concat,
  title = "foo" # "bar",
  year = "2024"
}
@article{macro,
  title = known,
  year = {2024}
}
@article{quoted,
  title = "foo # bar",
  year = {2024}
}
'''
        code, output, _, report = self.convert(
            "concat.bib", source, "csl-json", require_lossless=True)
        self.assertEqual(code, 2)
        records = {record["id"]: record for record in load(output)}
        self.assertEqual(records["concat"]["title"], '"foo" # "bar"')
        self.assertEqual(records["macro"]["title"], "known")
        self.assertNotEqual(records["macro"]["title"], "SHOULD NOT BE EVALUATED")
        self.assertEqual(records["quoted"]["title"], "foo # bar")
        report_records = {record["record_id"]: record for record in report["records"]}
        for identifier in ("concat", "macro"):
            self.assertTrue(any(field["source_field"] == "title" and
                                "unexpanded macro or concatenation" in field["reason"]
                                for field in report_records[identifier]["unmapped_fields"]))
        self.assertEqual(report_records["quoted"]["unmapped_fields"], [])

    def test_duplicate_doi_alias_exclusion_end_to_end(self) -> None:
        manuscript = (b"Canonical [1]. Alias [2].\n\nReferences\n"
                      b"[1] Canonical DOI: 10.1234/shared\n"
                      b"[2] Alias DOI: https://doi.org/10.1234/SHARED\n")
        library = self.basic_library([("other", "Unbound", "10.1234/other")])
        source, _, _, workspace, _ = self.import_fixture(manuscript, library)
        canonical, alias = workspace["references"]
        self.assertEqual(canonical["doi"], alias["doi"])
        alias["canonical_id"] = canonical["reference_id"]
        alias["in_bibliography"] = False
        alias["number"] = None
        alias["merge_evidence"] = {
            "reason": "exact duplicate normalized DOI",
            "evidence": "Both synthetic visible entries contain 10.1234/shared after normalization.",
        }
        workspace["bibliography_entries"] = [
            entry for entry in workspace["bibliography_entries"]
            if entry["reference_id"] == canonical["reference_id"]
        ]
        workspace["blocks"][0]["text"] = "Canonical [1]. Alias [1]."
        changed = self.renumbered(workspace)
        code, output, _, final_path, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 0, stderr)
        self.assertIn("Canonical [1]. Alias [1].", output.read_text(encoding="utf-8"))
        self.assertNotIn("Alias DOI:", output.read_text(encoding="utf-8"))
        final = load(final_path)
        self.assertEqual(len(final["bibliography_entries"]), 1)
        self.assertEqual(final["bibliography_entries"][0]["reference_id"], canonical["reference_id"])
        carried_alias = next(ref for ref in final["references"]
                             if ref["reference_id"] == alias["reference_id"])
        self.assertEqual(carried_alias["canonical_id"], canonical["reference_id"])
        self.assertEqual(carried_alias["merge_evidence"], alias["merge_evidence"])
        self.assertFalse(carried_alias["in_bibliography"])
        self.assertIsNone(carried_alias["number"])

        prepared = AUDIT.prepare(final)
        for occurrence in prepared["citation_occurrences"]:
            occurrence["is_citation"] = True
        prepared["citation_links"] = [{
            "occurrence_id": occurrence["occurrence_id"], "claim": "Synthetic claim",
            "assessments": [{"reference_id": canonical["reference_id"],
                             "role": "synthetic citation", "support": "background",
                             "evidence": [{"path": str(output), "locator": "synthetic body",
                                           "quote": "Canonical"}]}],
        } for occurrence in prepared["citation_occurrences"]]
        audit = AUDIT.audit(prepared, verify_artifact=True)
        self.assertEqual(audit["summary"]["errors"], 0, audit["issues"])
        self.assertEqual(audit["summary"]["bibliography_records"], 1)
        self.assertEqual(audit["summary"]["alias_records"], 1)
        self.assertTrue(all(candidate["resolved"] for candidate in audit["duplicate_candidates"]))

    def test_nonvisible_excluded_reference_retains_library_binding(self) -> None:
        manuscript = (b"Keep [1]. Drop [2].\n\nReferences\n"
                      b"[1] DOI: 10.1234/keep\n[2] DOI: 10.1234/drop\n")
        library = self.basic_library([("drop", "Dropped library title", "10.1234/drop")])
        source, _, _, workspace, _ = self.import_fixture(manuscript, library)
        kept, excluded = workspace["references"]
        bound = next(record for record in workspace["library_records"]
                     if record["binding_status"] == "bound")
        self.assertEqual(bound["bound_reference_id"], excluded["reference_id"])
        excluded["in_bibliography"] = False
        excluded["number"] = None
        excluded["merge_evidence"] = {"reason": "reviewed exclusion", "evidence": "Synthetic exclusion test."}
        workspace["bibliography_entries"] = [workspace["bibliography_entries"][0]]
        workspace["blocks"][0]["text"] = "Keep [1]."
        changed = self.renumbered(workspace)
        code, _, _, final_path, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 0, stderr)
        final = load(final_path)
        carried = next(ref for ref in final["references"]
                       if ref["reference_id"] == excluded["reference_id"])
        self.assertFalse(carried["in_bibliography"])
        carried_binding = next(record for record in final["library_records"]
                               if record["library_record_id"] == bound["library_record_id"])
        self.assertEqual(carried_binding["binding_status"], "bound")
        self.assertEqual(carried_binding["bound_reference_id"], excluded["reference_id"])
        self.assertEqual(final["bibliography_entries"][0]["reference_id"], kept["reference_id"])

    def test_visible_bibliography_addition_is_rejected(self) -> None:
        source, _, _, workspace, _ = self.import_fixture(
            b"One [1]. Two [2].\n\nReferences\n[1] One\n[2] Two\n")
        changed = self.renumbered(workspace)
        changed["bibliography_entries"].append({
            "reference_id": "added-visible", "number": 3, "formatted_text": "Added",
            "origin": dict(changed["bibliography_entries"][0]["origin"]),
        })
        code, output, _, final, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 1)
        self.assertIn("adds an ID", stderr)
        self.assertFalse(output.exists())
        self.assertFalse(final.exists())

    def test_markdown_heading_sections_follow_revised_text(self) -> None:
        manuscript = b"# Result [2]\n\nBody [1].\n\nReferences\n[1] One\n[2] Two\n"
        source, _, _, workspace, _ = self.import_fixture(manuscript)
        changed = self.renumbered(workspace)
        self.assertEqual(changed["blocks"][0]["text"], "# Result [1]")
        self.assertEqual(changed["blocks"][0]["section"], "Result [2]")
        code, output, _, final_path, stderr = self.apply_fixture(source, changed)
        self.assertEqual(code, 0, stderr)
        self.assertIn("# Result [1]\n\nBody [2].", output.read_text(encoding="utf-8"))
        final = load(final_path)
        self.assertEqual([block["section"] for block in final["blocks"]], ["Result [1]", "Result [1]"])
        fresh = MODULE.extract_workspace(output, output.read_bytes(), final["case_id"], "markdown")
        MODULE.verify_fresh_against_renumbered(fresh, final)

    def test_exact_duplicate_visible_entries_fail_import_without_outputs(self) -> None:
        case = self.root / "case.json"
        source = self.root / "duplicates.md"
        library = self.root / "library.bib"
        dump(case, {"case_id": "duplicate-visible"})
        source.write_bytes(b"One [1]. Two [2].\n\nReferences\n[1] Identical\n[2] Identical\n")
        library.write_bytes(self.basic_library())
        workspace = self.root / "never-workspace.json"
        report = self.root / "never-report.json"
        code, _, stderr = self.invoke([
            "import", "--case", str(case), "--manuscript", str(source), "--library", str(library),
            "--output", str(workspace), "--report", str(report),
        ])
        self.assertEqual(code, 1)
        self.assertIn("exact duplicate visible bibliography entries", stderr)
        self.assertIn("manual dedup workflow", stderr)
        self.assertFalse(workspace.exists())
        self.assertFalse(report.exists())

    def test_bibtex_arxiv_aliases_match_or_conflict_without_overwrite(self) -> None:
        matching = (b"@article{match,arxiv={arXiv:1234.5678v2},"
                    b"eprint={1234.5678},archiveprefix={arXiv}}\n")
        code, output, _, report = self.convert(
            "arxiv-match.bib", matching, "csl-json", require_lossless=True)
        self.assertEqual(code, 0, report)
        self.assertEqual(load(output)[0]["arXiv"], "arXiv:1234.5678v2")
        self.assertTrue(any(field["source_field"] == "eprint" and field["target_field"] == "arxiv"
                            for field in report["records"][0]["mapped_fields"]))

        conflicting = (b"@article{conflict,arxiv={1234.5678},"
                       b"eprint={2101.00001},archiveprefix={arXiv}}\n")
        code, output, _, report = self.convert(
            "arxiv-conflict.bib", conflicting, "csl-json", require_lossless=True)
        self.assertEqual(code, 2)
        self.assertEqual(load(output)[0]["arXiv"], "1234.5678")
        self.assertTrue(any(field["source_field"] == "eprint" and "first arXiv value" in field["reason"]
                            for field in report["records"][0]["unmapped_fields"]))

    def test_ris_arxiv_aliases_match_or_conflict_without_overwrite(self) -> None:
        matching = (b"TY  - JOUR\nARXIV  - arXiv:1234.5678v1\nAR  - 1234.5678\nER  - \n")
        code, output, _, report = self.convert(
            "arxiv-match.ris", matching, "csl-json", require_lossless=True)
        self.assertEqual(code, 0, report)
        self.assertEqual(load(output)[0]["arXiv"], "arXiv:1234.5678v1")
        self.assertTrue(any(field["source_field"] == "AR" and field["target_field"] == "arxiv"
                            for field in report["records"][0]["mapped_fields"]))

        conflicting = b"TY  - JOUR\nARXIV  - 1234.5678\nAR  - 2101.00001\nER  - \n"
        code, output, _, report = self.convert(
            "arxiv-conflict.ris", conflicting, "csl-json", require_lossless=True)
        self.assertEqual(code, 2)
        self.assertEqual(load(output)[0]["arXiv"], "1234.5678")
        self.assertTrue(any(field["source_field"] == "AR" and "first arXiv value" in field["reason"]
                            for field in report["records"][0]["unmapped_fields"]))

    def test_post_promotion_failure_and_destination_preflight_are_truthful(self) -> None:
        source, _, _, workspace, _ = self.import_fixture(b"Body [1].\n\nReferences\n[1] One\n")
        changed = self.renumbered(workspace)
        final_directory = self.root / "final.json"
        final_directory.mkdir()
        code, output, report_path, final_path, _ = self.apply_fixture(source, changed)
        self.assertEqual(code, 1)
        self.assertFalse(output.exists())
        self.assertTrue(final_path.is_dir())
        failure = load(report_path)
        self.assertEqual(failure["status"], "fail")
        self.assertFalse(failure["verification"]["output_promoted"])
        self.assertFalse(failure["verification"]["final_workspace_written"])

        self.setUp()
        source, _, _, workspace, _ = self.import_fixture(b"Body [1].\n\nReferences\n[1] One\n")
        changed = self.renumbered(workspace)
        real_write = MODULE.write_json_atomic

        def fail_final_after_promotion(path: Path, data) -> None:
            if Path(path) == self.root / "final.json":
                Path(path).mkdir()
                raise OSError("synthetic post-promotion final-workspace failure")
            real_write(path, data)

        with mock.patch.object(MODULE, "write_json_atomic", new=fail_final_after_promotion):
            code, output, report_path, final_path, _ = self.apply_fixture(source, changed)
        self.assertEqual(code, 2)
        self.assertTrue(output.is_file())
        self.assertIn("Body [1].", output.read_text(encoding="utf-8"))
        self.assertTrue(final_path.is_dir())
        failure = load(report_path)
        self.assertEqual(failure["status"], "fail")
        self.assertTrue(failure["verification"]["output_promoted"])
        self.assertFalse(failure["verification"]["final_workspace_written"])
        self.assertEqual(failure["errors"][0]["code"], "post_promotion_failure")
    def test_bibtex_percent_fields_survive_serialize_reparse(self) -> None:
        source = [{
            "id": "pct", "type": "article-journal", "title": "100% effective",
            "container-title": "50% Synthetic Proceedings", "issued": {"date-parts": [[2024]]},
        }]
        code, output, _, report = self.convert(
            "percent.json", json.dumps(source).encode(), "bibtex", require_lossless=True)
        self.assertEqual(code, 0, report)
        text = output.read_text(encoding="utf-8")
        self.assertIn("100\\% effective", text)
        self.assertIn("50\\% Synthetic Proceedings", text)
        reparsed = MODULE.parse_bibtex(text)
        self.assertEqual(len(reparsed), 1)
        self.assertEqual(reparsed[0]["title"], "100\\% effective")

    def test_ris_rejects_all_unicode_splitlines_boundaries(self) -> None:
        for index, separator in enumerate(("\u2028", "\u2029", "\u0085", "\x0b", "\x1e")):
            with self.subTest(separator=repr(separator)):
                self.setUp()
                source = [{
                    "id": "unicode-lines", "type": "article-journal",
                    "title": "A" + separator + "ER  - " + separator + "TY  - JOUR",
                }]
                code, output, report, _ = self.convert(
                    f"unicode-{index}.json", json.dumps(source).encode(), "ris")
                self.assertEqual(code, 1)
                self.assertFalse(output.exists())
                self.assertFalse(report.exists())

    def test_bibtex_structured_author_and_delimiters_roundtrip(self) -> None:
        author = {"family": "Research and Development", "given": "Jane and John"}
        source = [{
            "id": "and-author", "type": "article-journal", "title": "Synthetic",
            "author": [author], "issued": {"date-parts": [[2024]]},
        }]
        code, output, _, report = self.convert(
            "and-author.json", json.dumps(source).encode(), "bibtex", require_lossless=True)
        self.assertEqual(code, 0, report)
        text = output.read_text(encoding="utf-8")
        self.assertIn("{Research and Development}, {Jane and John}", text)
        reparsed = MODULE.parse_bibtex(text)
        self.assertEqual(reparsed[0]["authors"], [author])


if __name__ == "__main__":
    unittest.main(verbosity=2)

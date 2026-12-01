#!/usr/bin/env python3
"""Synthetic regression tests for latex_audit.py; no official cases are used."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "latex-build-evidence" / "scripts" / "latex_audit.py"
SPEC = importlib.util.spec_from_file_location("latex_audit", SCRIPT)
latex_audit = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(latex_audit)


class LatexAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = ROOT / "test-work" / f"{self._testMethodName}-{uuid.uuid4().hex}"
        self.workspace.mkdir(parents=True)
        self.root = self.workspace / "project"
        self.root.mkdir()

    def tearDown(self) -> None:
        workspace = self.workspace.resolve()
        parent = (ROOT / "test-work").resolve()
        if workspace.parent == parent and workspace.name.startswith(self._testMethodName + "-"):
            shutil.rmtree(workspace)

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def run_audit(self, main: str = "main.tex", logs: list[str] | None = None,
                  baseline: Path | None = None, cwd: Path | None = None) -> tuple[subprocess.CompletedProcess, dict]:
        output = self.workspace / "audit.json"
        command = [sys.executable, str(SCRIPT), "--main", str(self.root / main),
                   "--project-root", str(self.root), "--output", str(output)]
        for log in logs or []:
            command.extend(["--log", str(self.root / log)])
        if baseline:
            command.extend(["--baseline", str(baseline)])
        result = subprocess.run(command, cwd=cwd or self.workspace, text=True,
                                encoding="utf-8", capture_output=True, check=False)
        report = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
        return result, report

    def codes(self, report: dict) -> set[str]:
        return {item["code"] for item in report.get("findings", [])}

    def test_positive_recursive_sources_and_bibliography(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\n\\input{sections/method}\nSee \\ref{eq:energy} and \\cite{demo}.\n\\bibliography{refs}\n\\bibliographystyle{plain}\n\\end{document}\n")
        self.write("sections/method.tex", "\\section{Method}\\label{sec:method}\n\\begin{equation}E=mc^2\\label{eq:energy}\\end{equation}\n")
        self.write("refs.bib", "@article{demo,\n  title={Synthetic entry},\n  author={A. Author},\n  year={2026}\n}\n")
        result, report = self.run_audit()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(report["summary"]["source_files"], 2)
        self.assertEqual(report["summary"]["bibliography_files"], 1)
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertNotIn("undefined_reference", self.codes(report))

    def test_broken_source_reports_all_expected_codes(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\n\\input{absent}\n\\label{eq:x}\\label{eq:x}\n\\ref{eq:missing}\\cite{missing}\n\\includegraphics{missing-figure}\n\\begin{align}\n\\end{equation}\n\\end{document}\n")
        result, report = self.run_audit()
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = {"missing_include", "duplicate_label", "undefined_reference", "undefined_citation",
                    "missing_bibliography_directive", "missing_graphic", "environment_mismatch"}
        self.assertTrue(expected.issubset(self.codes(report)), self.codes(report))

    def test_comments_escaped_percent_and_verbatim_are_not_parsed(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\newcommand{\\ratio}{50\\%}\n\\begin{document}\n% \\ref{bad}\n\\begin{verbatim}\n\\ref{also-bad}\n\\end{verbatim}\n\\verb|\\cite{not-real}|\nRatio is \\ratio.\n\\end{document}\n")
        result, report = self.run_audit()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(report["summary"]["errors"], 0, report["findings"])
        self.assertEqual(report["summary"]["references"], 0)
        self.assertEqual(report["summary"]["citations"], 0)

    def test_log_diagnostics_and_output_evidence(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}x\\end{document}\n")
        self.write("main.log", "This is XeTeX, Version 3.14159265\n./sections/chapter.tex:42: Undefined control sequence.\nLaTeX Warning: Reference `eq:bad' on page 1 undefined on input line 9.\nLaTeX Warning: Citation `badkey' on page 1 undefined on input line 10.\nOverfull \\hbox (17.5pt too wide) in paragraph at lines 30--31\nOverfull \\hbox (1.5pt too wide) in paragraph at lines 40--41\nLaTeX Warning: Label(s) may have changed. Rerun to get cross-references right.\nOutput written on main.pdf (2 pages, 12345 bytes).\n")
        result, report = self.run_audit(logs=["main.log"])
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = {"log_file_line_error", "log_undefined_reference", "log_undefined_citation",
                    "overfull_box_review", "overfull_box_minor", "rerun_required"}
        self.assertTrue(expected.issubset(self.codes(report)), self.codes(report))
        self.assertEqual(report["logs"][0]["output_written"]["pages"], 2)
        finding = next(f for f in report["findings"] if f["code"] == "log_file_line_error")
        self.assertEqual(finding["file"], "sections/chapter.tex")
        self.assertEqual(finding["line"], 42)

    def test_tex_bang_error_uses_nearby_line_marker(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}x\\end{document}\n")
        self.write("main.log", "! Missing $ inserted.\n<inserted text>\n                $\nl.17 \\(bad\n")
        _, report = self.run_audit(logs=["main.log"])
        finding = next(f for f in report["findings"] if f["code"] == "log_tex_error")
        self.assertEqual(finding["line"], 17)
        self.assertIsNone(finding["file"])

    def test_baseline_delta(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\\ref{old}\\end{document}\n")
        _, before = self.run_audit()
        baseline = self.workspace / "baseline.json"
        baseline.write_text(json.dumps(before), encoding="utf-8")
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\\ref{new}\\end{document}\n")
        result, after = self.run_audit(baseline=baseline)
        self.assertEqual(result.returncode, 0, result.stderr)
        comparison = after["comparison_to_baseline"]
        self.assertEqual(comparison["new_findings"][0]["key"], "new")
        self.assertEqual(comparison["resolved_findings"][0]["key"], "old")

    def test_external_document_reference_is_explicitly_unverified(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\usepackage{xr}\n\\externaldocument{supplement}\n\\begin{document}\\ref{external}\\end{document}\n")
        _, report = self.run_audit()
        self.assertIn("external_reference_unverified", self.codes(report))
        self.assertNotIn("undefined_reference", self.codes(report))

    def test_include_outside_project_is_not_read(self) -> None:
        outside = self.workspace / "secret.tex"
        outside.write_text("\\label{outside}", encoding="utf-8")
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\\input{../secret}\\end{document}\n")
        result, report = self.run_audit()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("path_outside_project", self.codes(report))
        self.assertEqual(report["summary"]["source_files"], 1)

    def test_biblatex_resources_and_multientry_citations(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\usepackage[backend=biber]{biblatex}\n\\addbibresource{refs.bib}\n\\begin{document}\\parencite[see][p. 2]{one,two}\\nocite{*}\n\\printbibliography\n\\end{document}\n")
        self.write("refs.bib", "@book{one,title={One}}\n@book{two,title={Two}}\n")
        _, report = self.run_audit()
        self.assertEqual(report["summary"]["citations"], 2)
        self.assertEqual(report["summary"]["errors"], 0, report["findings"])

    def test_missing_main_returns_nonzero(self) -> None:
        result, report = self.run_audit(main="absent.tex")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(report)
        self.assertIn("does not exist", result.stderr)

    def test_invalid_baseline_returns_nonzero(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}x\\end{document}\n")
        bad = self.workspace / "bad.json"
        bad.write_text("{}", encoding="utf-8")
        result, _ = self.run_audit(baseline=bad)
        self.assertNotEqual(result.returncode, 0)

    def test_unrelated_working_directory_and_utf8(self) -> None:
        unrelated = self.workspace / "unrelated"
        unrelated.mkdir()
        self.write("main.tex", "\\documentclass{ctexart}\n\\begin{document}材料来源\\label{sec:来源}\\ref{sec:来源}\\end{document}\n")
        result, report = self.run_audit(cwd=unrelated)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertTrue(all(len(item["sha256"]) == 64 for item in report["sources"]))

    def test_duplicate_bib_key_is_an_error(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\\cite{x}\\bibliography{refs}\\end{document}\n")
        self.write("refs.bib", "@book{x,title={One}}\n@article{x,title={Two}}\n")
        _, report = self.run_audit()
        self.assertIn("duplicate_bib_key", self.codes(report))

    def test_nested_input_and_bibliography_resolve_from_build_root(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\\input{sections/chapter}\\ref{sec:shared}\\end{document}\n")
        self.write("sections/chapter.tex", "\\input{shared}\n\\cite{root-key}\n\\bibliography{refs}\n")
        self.write("shared.tex", "\\section{Shared}\\label{sec:shared}\n")
        self.write("refs.bib", "@book{root-key,title={Root}}\n")
        result, report = self.run_audit()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(report["summary"]["source_files"], 3)
        self.assertEqual(report["summary"]["errors"], 0, report["findings"])

    def test_graphicspath_is_honored(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\usepackage{graphicx}\n\\graphicspath{{figures/}{images/}}\n\\begin{document}\\includegraphics{plot}\\end{document}\n")
        self.write("figures/plot.pdf", "% synthetic existence fixture\n")
        _, report = self.run_audit()
        self.assertNotIn("missing_graphic", self.codes(report))

    def test_backend_logs_and_xetex_output(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}x\\end{document}\n")
        self.write("biber.blg", "INFO - Synthetic run\nERROR - Cannot find bibliography\nWARN - Invalid entry\n")
        self.write("bibtex.blg", "Warning--empty author in key\nI was expecting a `,' or a `}'---line 15 of refs.bib\n")
        self.write("main.log", "Output written on old.pdf (1 page, 100 bytes).\nOutput written on main.pdf (2 pages).\n")
        result, report = self.run_audit(logs=["biber.blg", "bibtex.blg", "main.log"])
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = {"biber_error", "biber_warning", "bibtex_warning", "bibtex_error"}
        self.assertTrue(expected.issubset(self.codes(report)), self.codes(report))
        error = next(f for f in report["findings"] if f["code"] == "bibtex_error")
        self.assertEqual((error["file"], error["line"]), ("refs.bib", 15))
        self.assertEqual(report["logs"][-1]["output_written"], {"target": "main.pdf", "pages": 2, "bytes": None})

    def test_include_cycle_is_reported(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\\input{a}\\end{document}\n")
        self.write("a.tex", "\\input{main}\n")
        _, report = self.run_audit()
        self.assertIn("include_cycle", self.codes(report))

    def test_bib_comment_cannot_supply_fake_entry(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\\cite{fake}\\cite{real}\\bibliography{refs}\\end{document}\n")
        self.write("refs.bib", "@comment{@article{fake,title={Fake}}}\n@string{demo = \"@book{also-fake,}\"}\n@book{real,title={Real {Value}}}\n")
        _, report = self.run_audit()
        self.assertIn("undefined_citation", self.codes(report))
        missing = [f for f in report["findings"] if f["code"] == "undefined_citation"]
        self.assertEqual([f["key"] for f in missing], ["fake"])

    def test_baseline_preserves_duplicate_multiplicity(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\\ref{x}\n\\ref{x}\\end{document}\n")
        _, before = self.run_audit()
        baseline = self.workspace / "baseline.json"
        baseline.write_text(json.dumps(before), encoding="utf-8")
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}\\ref{x}\\end{document}\n")
        _, after = self.run_audit(baseline=baseline)
        self.assertEqual(after["comparison_to_baseline"]["count_deltas"]["errors"], -1)
        self.assertEqual(after["comparison_to_baseline"]["resolved_findings"][0]["occurrences"], 1)

    def test_missing_log_is_operational_failure_with_partial_report(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}x\\end{document}\n")
        result, report = self.run_audit(logs=["absent.log"])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(report["audit_status"], "incomplete")
        self.assertIn("log_unreadable", self.codes(report))

    def test_output_collision_is_refused_without_changing_source(self) -> None:
        source = "\\documentclass{article}\n\\begin{document}x\\end{document}\n"
        main = self.write("main.tex", source)
        result = subprocess.run([sys.executable, str(SCRIPT), "--main", str(main), "--output", str(main)],
                                text=True, encoding="utf-8", capture_output=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(main.read_text(encoding="utf-8"), source)

    def test_nonfinite_threshold_is_rejected(self) -> None:
        self.write("main.tex", "\\documentclass{article}\n\\begin{document}x\\end{document}\n")
        output = self.workspace / "nan.json"
        result = subprocess.run([sys.executable, str(SCRIPT), "--main", str(self.root / "main.tex"),
                                 "--overfull-threshold", "nan", "--output", str(output)],
                                text=True, encoding="utf-8", capture_output=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(output.exists())

    def test_frontmatter_and_trigger_boundary(self) -> None:
        skill = ROOT / "latex-build-evidence" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: latex-build-evidence\ndescription:"))
        frontmatter = text.split("---", 2)[1]
        keys = [line.split(":", 1)[0] for line in frontmatter.splitlines() if line and not line.startswith((" ", "\t"))]
        self.assertEqual(keys, ["name", "description"])
        self.assertIn("Typst", text)
        self.assertIn("/app/output/result.json", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)

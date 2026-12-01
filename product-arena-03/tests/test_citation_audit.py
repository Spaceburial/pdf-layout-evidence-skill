#!/usr/bin/env python3
"""Local synthetic tests for citation_audit.py; no official cases are used."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "reference-citation-manager" / "scripts" / "citation_audit.py"
ARTIFACT = ROOT / "tests" / "runtime" / "synthetic-manuscript.txt"
SPEC = importlib.util.spec_from_file_location("citation_audit", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def artifact_binding() -> dict:
    return {
        "path": str(ARTIFACT),
        "sha256": hashlib.sha256(ARTIFACT.read_bytes()).hexdigest(),
        "extraction_method": "synthetic plain-text fixture",
    }


def reference(reference_id: str, number: int | None, title: str, doi: str, *, alias_of: str | None = None) -> dict:
    identifiers = {"doi": "match"} if doi else {}
    return {
        "reference_id": reference_id,
        "canonical_id": alias_of or reference_id,
        "number": number,
        "in_bibliography": alias_of is None and number is not None,
        "title": title,
        "authors": [f"Author {reference_id}"],
        "year": "2024",
        "doi": doi,
        "origin": {"path": "synthetic-library.json", "locator": f"record {reference_id}"},
        "verification": {
            "status": "verified",
            "source": "https://registry.invalid/synthetic-record",
            "checked_at": "2026-01-01T00:00:00Z",
            "record_locator": "synthetic response.message",
            "checked_fields": ["title", "authors", "year", "DOI"] if doi else ["title", "authors", "year"],
            "field_comparisons": {"title": "match", "authors": "match", "year": "match", **identifiers},
        },
        "merge_evidence": {"reason": "same normalized identifier", "evidence": "synthetic registry comparison"} if alias_of else None,
    }


def base_workspace() -> dict:
    return {
        "schema_version": "citation-workspace/v1",
        "case_id": "synthetic-test",
        "citation_mode": "numeric",
        "source_artifact": artifact_binding(),
        "numeric_style": {"sort": True, "collapse_ranges": False, "delimiter": ", "},
        "blocks": [
            {"block_id": "p1", "section": "1", "kind": "paragraph", "text": "甲[2,1]，乙[1]。", "parse_numeric_citations": True},
            {"block_id": "math", "section": "1", "kind": "equation", "text": "x=[0,1]", "parse_numeric_citations": False},
        ],
        "references": [
            reference("a", 1, "Synthetic A", "10.0000/a"),
            reference("b", 2, "Synthetic B", "10.0000/b"),
        ],
        "bibliography_entries": [
            {"reference_id": "a", "number": 1, "formatted_text": "Author a. Synthetic A. 2024."},
            {"reference_id": "b", "number": 2, "formatted_text": "Author b. Synthetic B. 2024."},
        ],
        "citation_links": [],
    }


def approve(data: dict) -> dict:
    prepared = MODULE.prepare(data)
    for occurrence in prepared["citation_occurrences"]:
        occurrence["is_citation"] = True
    data["citation_occurrences"] = prepared["citation_occurrences"]
    data["duplicate_candidates"] = prepared["duplicate_candidates"]
    return data


def add_valid_links(data: dict) -> None:
    approve(data)
    links = []
    for occurrence in data["citation_occurrences"]:
        assessments = []
        for number in occurrence["numbers"]:
            record = next(item for item in data["references"] if item["number"] == number)
            reference_id = record["reference_id"]
            assessments.append({
                "reference_id": reference_id,
                "role": f"synthetic evidence role for {reference_id}",
                "support": "direct",
                "evidence": [{
                    "path": f"{reference_id}.pdf",
                    "locator": "p. 1, synthetic paragraph",
                    "quote": f"synthetic support from {reference_id}",
                }],
            })
        links.append({
            "occurrence_id": occurrence["occurrence_id"],
            "claim": f"synthetic claim at {occurrence['occurrence_id']}",
            "assessments": assessments,
        })
    data["citation_links"] = links


def valid_renumbered() -> dict:
    data = base_workspace()
    add_valid_links(data)
    result = MODULE.renumber(data)
    result["source_artifact"] = artifact_binding()
    return result


class CitationAuditTests(unittest.TestCase):
    def test_prepare_extracts_candidates_and_ignores_disabled_math(self) -> None:
        prepared = MODULE.prepare(base_workspace())
        self.assertEqual([item["occurrence_id"] for item in prepared["citation_occurrences"]], ["p1@1", "p1@8"])
        self.assertEqual(prepared["citation_occurrences"][0]["numbers"], [2, 1])
        self.assertTrue(all(item["is_citation"] is None for item in prepared["citation_occurrences"]))

    def test_atomic_swap_and_stable_identity(self) -> None:
        result = valid_renumbered()
        self.assertEqual(result["blocks"][0]["text"], "甲[1, 2]，乙[2]。")
        self.assertEqual({item["reference_id"]: item["number"] for item in result["references"]}, {"a": 2, "b": 1})
        self.assertEqual([(item["reference_id"], item["number"]) for item in result["bibliography_entries"]], [("b", 1), ("a", 2)])
        self.assertEqual(MODULE.audit(result, verify_artifact=True)["status"], "pass")

    def test_repeat_renumber_preserves_text_and_links(self) -> None:
        once = valid_renumbered()
        twice = MODULE.renumber(once)
        self.assertEqual(twice["blocks"], once["blocks"])
        self.assertEqual(twice["citation_links"], once["citation_links"])
        twice["source_artifact"] = artifact_binding()
        self.assertEqual(MODULE.audit(twice)["status"], "pass")

    def test_fullwidth_ranges_and_sup_wrapper(self) -> None:
        data = base_workspace()
        data["blocks"] = [{"block_id": "p", "text": "<sup>［2,1］</sup> and [1-2]", "parse_numeric_citations": True}]
        data["numeric_style"]["collapse_ranges"] = True
        approve(data)
        result = MODULE.renumber(data)
        self.assertEqual(result["blocks"][0]["text"], "<sup>［1–2］</sup> and [1–2]")

    def test_pending_candidate_blocks_renumber(self) -> None:
        with self.assertRaisesRegex(MODULE.InputError, "unclassified"):
            MODULE.renumber(MODULE.prepare(base_workspace()))

    def test_mixed_inline_array_is_not_rewritten(self) -> None:
        data = base_workspace()
        data["blocks"] = [{"block_id": "p", "text": "Claim[2,1]; vector[2]", "parse_numeric_citations": True}]
        prepared = MODULE.prepare(data)
        prepared["citation_occurrences"][0]["is_citation"] = True
        prepared["citation_occurrences"][1]["is_citation"] = False
        result = MODULE.renumber(prepared)
        self.assertEqual(result["blocks"][0]["text"], "Claim[1, 2]; vector[2]")
        self.assertEqual(result["citation_occurrences"][1]["is_citation"], False)

    def test_inline_exclusion_span_handles_noncitation_range(self) -> None:
        data = base_workspace()
        text = "Claim[2,1]; array[2-1]"
        start = text.index("[2-1]")
        data["blocks"] = [{
            "block_id": "p", "text": text, "parse_numeric_citations": True,
            "exclude_spans": [{"start": start, "end": start + 5, "reason": "array notation"}],
        }]
        prepared = MODULE.prepare(data)
        self.assertEqual([item["marker"] for item in prepared["citation_occurrences"]], ["[2,1]"])
        prepared["citation_occurrences"][0]["is_citation"] = True
        result = MODULE.renumber(prepared)
        self.assertEqual(result["blocks"][0]["text"], "Claim[1, 2]; array[2-1]")
        self.assertEqual(result["blocks"][0]["exclude_spans"][0]["start"], result["blocks"][0]["text"].index("[2-1]"))

    def test_resolved_duplicate_alias_passes(self) -> None:
        data = valid_renumbered()
        data["references"].append(reference("a-copy", None, "Synthetic A", "https://doi.org/10.0000/A", alias_of="a"))
        report = MODULE.audit(data)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["summary"]["alias_records"], 1)
        self.assertTrue(any(item["basis"] == "doi" and item["resolved"] for item in report["duplicate_candidates"]))

    def test_unresolved_doi_duplicate_is_error(self) -> None:
        data = valid_renumbered()
        duplicate = reference("a-copy", None, "Synthetic A", "https://doi.org/10.0000/A")
        data["references"].append(duplicate)
        report = MODULE.audit(data)
        self.assertEqual(report["status"], "fail")
        self.assertIn("unresolved_duplicate_candidate", {item["code"] for item in report["issues"]})

    def test_same_pmid_and_arxiv_are_strong_candidates(self) -> None:
        for kind in ("pmid", "arxiv"):
            with self.subTest(kind=kind):
                data = valid_renumbered()
                original = data["references"][0]
                original["doi"] = ""
                original["verification"]["field_comparisons"].pop("doi")
                value = "12345678" if kind == "pmid" else "2401.12345v2"
                key = "pmid" if kind == "pmid" else "arxiv_id"
                original[key] = value
                original["verification"]["field_comparisons"][kind] = "match"
                duplicate = reference("other", None, "Different title", "")
                duplicate[key] = value
                data["references"].append(duplicate)
                report = MODULE.audit(data)
                self.assertTrue(any(item["basis"] == kind and not item["resolved"] for item in report["duplicate_candidates"]))
                self.assertEqual(report["status"], "fail")

    def test_doi_trailing_period_is_not_irreversibly_stripped(self) -> None:
        data = valid_renumbered()
        duplicate = reference("punctuated", None, "Different title", "10.0000/a.")
        data["references"].append(duplicate)
        candidates = MODULE.duplicate_candidates(data["references"])
        self.assertFalse(any(item["basis"] == "doi" for item in candidates))

    def test_title_candidate_is_only_warning(self) -> None:
        data = valid_renumbered()
        candidate = reference("candidate", None, "Synthetic A", "10.0000/different")
        candidate["authors"] = data["references"][0]["authors"]
        data["references"].append(candidate)
        report = MODULE.audit(data)
        self.assertEqual(report["status"], "pass_with_warnings")
        self.assertEqual(report["summary"]["errors"], 0)

    def test_dangerous_delimiter_is_rejected(self) -> None:
        data = base_workspace()
        approve(data)
        data["numeric_style"]["delimiter"] = "-"
        with self.assertRaisesRegex(MODULE.InputError, "delimiter"):
            MODULE.renumber(data)

    def test_per_source_roles_and_multiple_evidence_pass(self) -> None:
        data = valid_renumbered()
        first = data["citation_links"][0]
        first["assessments"][1]["support"] = "background"
        first["assessments"][1]["role"] = "distinct background role"
        first["assessments"][1]["evidence"].append({"path": "b.pdf", "locator": "p. 2", "quote": "additional synthetic passage"})
        self.assertEqual(MODULE.audit(data)["status"], "pass")

    def test_missing_claim_link_is_error(self) -> None:
        data = MODULE.renumber(approve(base_workspace()))
        data["source_artifact"] = artifact_binding()
        report = MODULE.audit(data)
        self.assertEqual(report["status"], "fail")
        self.assertIn("missing_claim_evidence_link", {item["code"] for item in report["issues"]})

    def test_unverified_is_explicit_warning(self) -> None:
        data = valid_renumbered()
        for item in data["references"]:
            item["verification"]["status"] = "unverified"
        for link in data["citation_links"]:
            for assessment in link["assessments"]:
                assessment["support"] = "unverified"
                assessment["evidence"] = []
        report = MODULE.audit(data)
        self.assertEqual(report["status"], "pass_with_warnings")
        self.assertGreaterEqual(report["summary"]["warnings"], 4)

    def test_stale_occurrences_are_detected(self) -> None:
        data = valid_renumbered()
        data["blocks"][0]["text"] = data["blocks"][0]["text"].replace("乙[2]", "乙[1]")
        report = MODULE.audit(data)
        self.assertIn("stale_occurrences", {item["code"] for item in report["issues"]})

    def test_metadata_mismatch_is_error(self) -> None:
        data = valid_renumbered()
        data["references"][0]["verification"]["status"] = "mismatch"
        self.assertIn("metadata_mismatch", {item["code"] for item in MODULE.audit(data)["issues"]})

    def test_verified_requires_timestamp_and_field_comparison(self) -> None:
        data = valid_renumbered()
        del data["references"][0]["verification"]["checked_at"]
        data["references"][0]["verification"]["field_comparisons"]["title"] = "unknown"
        codes = {item["code"] for item in MODULE.audit(data)["issues"]}
        self.assertIn("incomplete_verification_provenance", codes)
        self.assertIn("unverified_field_comparison", codes)

    def test_uncited_entry_is_error(self) -> None:
        data = base_workspace()
        data["references"].append(reference("orphan", 3, "Synthetic C", "10.0000/c"))
        data["bibliography_entries"].append({"reference_id": "orphan", "number": 3, "formatted_text": "Synthetic C"})
        approve(data)
        with self.assertRaises(MODULE.InputError):
            MODULE.renumber(data)

    def test_allowed_uncited_entry_cannot_create_gap(self) -> None:
        data = valid_renumbered()
        data["allow_uncited_bibliography"] = True
        data["references"].append(reference("orphan", 4, "Synthetic C", "10.0000/c"))
        data["bibliography_entries"].append({"reference_id": "orphan", "number": 4, "formatted_text": "Synthetic C"})
        self.assertIn("noncontiguous_bibliography", {item["code"] for item in MODULE.audit(data)["issues"]})

    def test_uncited_permission_must_be_boolean(self) -> None:
        data = valid_renumbered()
        data["allow_uncited_bibliography"] = "false"
        with self.assertRaisesRegex(MODULE.InputError, "boolean"):
            MODULE.audit(data)

    def test_visible_bibliography_number_mismatch_is_error(self) -> None:
        data = valid_renumbered()
        data["bibliography_entries"][0]["number"] = 99
        self.assertIn("visible_number_mismatch", {item["code"] for item in MODULE.audit(data)["issues"]})

    def test_visible_bibliography_order_is_enforced(self) -> None:
        data = valid_renumbered()
        data["bibliography_entries"].reverse()
        self.assertIn("visible_bibliography_order", {item["code"] for item in MODULE.audit(data)["issues"]})

    def test_invalid_supplied_identifier_cannot_disappear(self) -> None:
        data = valid_renumbered()
        data["references"][0]["doi"] = "not-a-doi"
        data["references"][0]["verification"]["field_comparisons"].pop("doi")
        codes = {item["code"] for item in MODULE.audit(data)["issues"]}
        self.assertIn("invalid_supplied_identifier", codes)
        self.assertIn("unverified_field_comparison", codes)

    def test_artifact_hash_mismatch_is_error(self) -> None:
        data = valid_renumbered()
        data["source_artifact"]["sha256"] = "0" * 64
        report = MODULE.audit(data, verify_artifact=True)
        self.assertIn("source_artifact_hash_mismatch", {item["code"] for item in report["issues"]})

    def test_non_numeric_mode_is_rejected(self) -> None:
        data = valid_renumbered()
        data["citation_mode"] = "author-date"
        with self.assertRaisesRegex(MODULE.InputError, "citation_mode"):
            MODULE.audit(data)

    def test_checked_fields_null_is_readable_input_error(self) -> None:
        data = valid_renumbered()
        data["references"][0]["verification"]["checked_fields"] = None
        with self.assertRaisesRegex(MODULE.InputError, "checked_fields"):
            MODULE.audit(data)

    def test_unknown_number_fails_renumber(self) -> None:
        data = base_workspace()
        data["blocks"][0]["text"] = "未知[9]"
        approve(data)
        with self.assertRaises(MODULE.InputError):
            MODULE.renumber(data)

    def test_descending_range_fails(self) -> None:
        data = base_workspace()
        data["blocks"][0]["text"] = "错误[2-1]"
        with self.assertRaises(MODULE.InputError):
            MODULE.prepare(data)

    def test_cli_unrelated_working_directory_and_require_pass(self) -> None:
        root = ROOT / "tests" / "runtime"
        data = MODULE.renumber(approve(base_workspace()))
        data["source_artifact"] = artifact_binding()
        source = root / "input.json"
        output = root / "audit.json"
        source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        unrelated = root / "unrelated"
        self.assertTrue(unrelated.is_dir())
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "audit", "--input", str(source), "--output", str(output), "--require-pass"],
            cwd=unrelated, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["status"], "fail")

    def test_cli_positive_and_fresh_audit(self) -> None:
        root = ROOT / "tests" / "runtime"
        source = root / "positive-input.json"
        output = root / "positive-audit.json"
        source.write_text(json.dumps(valid_renumbered(), ensure_ascii=False), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = MODULE.main(["audit", "--input", str(source), "--output", str(output), "--require-pass"])
        self.assertEqual(code, 0)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "pass")
        self.assertTrue(report["source_artifact"]["checked_against_file"])

    def test_missing_file_and_same_path_fail_without_output(self) -> None:
        root = ROOT / "tests" / "runtime"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            missing_code = MODULE.main(["prepare", "--input", str(root / "missing.json"), "--output", str(root / "missing-out.json")])
        self.assertEqual(missing_code, 1)
        source = root / "same.json"
        source.write_text(json.dumps(base_workspace(), ensure_ascii=False), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            same_code = MODULE.main(["prepare", "--input", str(source), "--output", str(source)])
        self.assertEqual(same_code, 1)

    def test_invalid_json_returns_one(self) -> None:
        root = ROOT / "tests" / "runtime"
        source = root / "bad.json"
        output = root / "invalid-out.json"
        source.write_text("{not json", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = MODULE.main(["prepare", "--input", str(source), "--output", str(output)])
        self.assertEqual(code, 1)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)

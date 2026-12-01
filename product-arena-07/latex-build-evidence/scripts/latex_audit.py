#!/usr/bin/env python3
"""Deterministic, non-editing LaTeX source and build-log audit.

The parser is deliberately heuristic: it does not expand macros or replace a TeX
engine. It preserves file/line evidence and source hashes for agent review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

SCHEMA = "latex-build-evidence-audit/v1"
MAX_REPORTED_FINDINGS = 400
TEXT_SUFFIXES = {".tex", ".bib"}
GRAPHIC_SUFFIXES = (".pdf", ".png", ".jpg", ".jpeg", ".eps")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def display_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def line_at(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def mask_chars(text: str, start: int, end: int) -> str:
    return text[:start] + "".join("\n" if c == "\n" else " " for c in text[start:end]) + text[end:]


def clean_tex(text: str) -> str:
    """Remove comments and verbatim-like contents while preserving line numbers."""
    masked = text
    environments = r"verbatim\*?|Verbatim|lstlisting|minted|comment|filecontents\*?"
    pattern = re.compile(r"\\begin\{(?P<env>" + environments + r")\}.*?\\end\{(?P=env)\}", re.S)
    previous = None
    while previous != masked:
        previous = masked
        masked = pattern.sub(lambda m: "".join("\n" if c == "\n" else " " for c in m.group(0)), masked)
    verb = re.compile(r"\\verb\*?(?P<delim>[^A-Za-z\s])(?P<body>[^\n]*?)(?P=delim)")
    masked = verb.sub(lambda m: " " * (m.end() - m.start()), masked)
    out: list[str] = []
    for line in masked.splitlines(keepends=True):
        cut = len(line)
        for i, char in enumerate(line):
            if char != "%":
                continue
            slashes = 0
            j = i - 1
            while j >= 0 and line[j] == "\\":
                slashes += 1
                j -= 1
            if slashes % 2 == 0:
                cut = i
                break
        suffix = line[cut:]
        newline = "\n" if suffix.endswith("\n") else ""
        out.append(line[:cut] + newline)
    return "".join(out)


def within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def normalize_fingerprint(finding: dict[str, Any]) -> str:
    message = re.sub(r"\d+(?:\.\d+)?", "<n>", str(finding.get("message", "")))
    return json.dumps(
        [finding.get("code"), finding.get("file"), finding.get("key"), message],
        ensure_ascii=False,
        sort_keys=True,
    )


def scan_bib_entries(text: str) -> tuple[list[tuple[str, int]], list[int]]:
    """Scan top-level BibTeX entries, skipping complete comment/string bodies."""
    entries: list[tuple[str, int]] = []
    malformed: list[int] = []
    position = 0
    while True:
        at = text.find("@", position)
        if at < 0:
            break
        header = re.match(r"@([A-Za-z]+)\s*([({])", text[at:])
        if not header:
            position = at + 1
            continue
        entry_type = header.group(1).lower()
        opener = header.group(2)
        body_start = at + header.end()
        braces = 0
        quoted = False
        end = None
        i = body_start
        while i < len(text):
            char = text[i]
            if char == "\\":
                i += 2
                continue
            if opener == "(" and char == '"' and braces == 0:
                quoted = not quoted
            elif not quoted:
                if char == "{":
                    braces += 1
                elif char == "}" and braces:
                    braces -= 1
                elif (opener == "{" and char == "}" and braces == 0) or (opener == "(" and char == ")" and braces == 0):
                    end = i
                    break
            i += 1
        if end is None:
            malformed.append(at)
            break
        body = text[body_start:end]
        if entry_type not in {"comment", "string", "preamble"}:
            key = re.match(r"\s*([^,\s{}()]+)\s*,", body)
            if key:
                entries.append((key.group(1), at))
            else:
                malformed.append(at)
        position = end + 1
    return entries, malformed


class Audit:
    def __init__(self, main: Path, root: Path, overfull_threshold: float) -> None:
        self.main = main.resolve()
        self.root = root.resolve()
        self.overfull_threshold = overfull_threshold
        self.sources: dict[Path, dict[str, Any]] = {}
        self.bibs: dict[Path, dict[str, Any]] = {}
        self.cleaned: dict[Path, str] = {}
        self.findings: list[dict[str, Any]] = []
        self.labels: dict[str, list[dict[str, Any]]] = {}
        self.references: list[dict[str, Any]] = []
        self.citations: list[dict[str, Any]] = []
        self.graphics: list[dict[str, Any]] = []
        self.graphicspaths: list[str] = []
        self.bib_keys: dict[str, list[dict[str, Any]]] = {}
        self.bib_directives = 0
        self.external_refs = False
        self.nocite_star = False
        self.operational_errors = 0
        self.logs: list[dict[str, Any]] = []

    def add(self, severity: str, code: str, message: str, *, file: Path | None = None,
            line: int | None = None, key: str | None = None, log_line: int | None = None,
            evidence: str | None = None) -> None:
        self.findings.append({
            "severity": severity,
            "code": code,
            "message": message,
            "file": display_path(file, self.root) if file else None,
            "line": line,
            "key": key,
            "log_line": log_line,
            "evidence": evidence,
        })

    def read_source(self, path: Path, chain: tuple[Path, ...] = ()) -> None:
        path = path.resolve()
        if path in chain:
            self.add("warning", "include_cycle", "Included file cycle was not followed again", file=path)
            return
        if path in self.sources:
            return
        if not within(path, self.root):
            self.add("error", "path_outside_project", "Refused to read a source outside the project root", file=path)
            return
        try:
            raw = path.read_bytes()
        except OSError as exc:
            self.operational_errors += 1
            self.add("error", "source_unreadable", str(exc), file=path)
            return
        encoding = "utf-8-sig"
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            encoding = "latin-1"
            text = raw.decode(encoding)
            self.add("warning", "non_utf8_source", "Source decoded as Latin-1; UTF-8 conversion needs review", file=path)
        rel = display_path(path, self.root)
        self.sources[path] = {"path": rel, "sha256": sha256(raw), "bytes": len(raw), "encoding": encoding}
        cleaned = clean_tex(text)
        self.cleaned[path] = cleaned
        self.scan_source(path, text, cleaned)
        include_pattern = re.compile(r"\\(?P<kind>input|include)\s*\{(?P<target>[^{}]+)\}")
        includes = [(m, m.group("target").strip()) for m in include_pattern.finditer(cleaned)]
        bare_input = re.compile(r"\\input\s+(?P<target>[^\s{}]+)")
        includes.extend((m, m.group("target").strip()) for m in bare_input.finditer(cleaned))
        for match, target in sorted(includes, key=lambda item: item[0].start()):
            original = Path(target)
            # TeX resolves ordinary input/include paths from the process working directory;
            # this Skill builds from the declared project root, not each child file's directory.
            candidate = original if original.is_absolute() else self.root / original
            if original.is_absolute():
                self.add("warning", "absolute_include", "Absolute include path reduces portability", file=path,
                         line=line_at(cleaned, match.start()), evidence=target)
            if not within(candidate, self.root):
                self.add("error", "path_outside_project", "Included path leaves the project root; it was not inspected", file=path,
                         line=line_at(cleaned, match.start()), evidence=target)
                continue
            candidates = [candidate] if candidate.suffix else [candidate.with_suffix(".tex"), candidate]
            existing = next((p for p in candidates if p.is_file()), None)
            if existing is None:
                self.add("error", "missing_include", "Included TeX file was not found from the project build directory", file=path,
                         line=line_at(cleaned, match.start()), evidence=target)
            else:
                self.read_source(existing, chain + (path,))

    def scan_source(self, path: Path, original: str, text: str) -> None:
        for match in re.finditer(r"\\externaldocument(?:\s*\[[^]]*\])?\s*\{[^{}]+\}", text):
            self.external_refs = True
        for match in re.finditer(r"\\label\s*\{([^{}]+)\}", text):
            key = match.group(1).strip()
            self.labels.setdefault(key, []).append({"file": display_path(path, self.root), "line": line_at(text, match.start())})
        ref_pattern = re.compile(
            r"\\(?:ref|eqref|pageref|autoref|nameref|vref|Vref|cref|Cref|labelcref|labelcpageref)\s*\{([^{}]+)\}"
        )
        for match in ref_pattern.finditer(text):
            for key in match.group(1).split(","):
                key = key.strip()
                if key:
                    self.references.append({"key": key, "file": path, "line": line_at(text, match.start())})
        cite_pattern = re.compile(
            r"\\(?i:[a-z]*cite[a-z]*|nocite)\*?(?:\s*\[[^]\n]*\]){0,2}\s*\{([^{}]+)\}"
        )
        for match in cite_pattern.finditer(text):
            for key in match.group(1).split(","):
                key = key.strip()
                if key == "*":
                    self.nocite_star = True
                elif key:
                    self.citations.append({"key": key, "file": path, "line": line_at(text, match.start())})
        stack: list[tuple[str, int]] = []
        for match in re.finditer(r"\\(?P<kind>begin|end)\s*\{(?P<env>[^{}]+)\}", text):
            env = match.group(2).strip()
            line = line_at(text, match.start())
            if match.group("kind") == "begin":
                stack.append((env, line))
            elif not stack:
                self.add("error", "unmatched_environment_end", f"Unexpected end of environment {env}", file=path, line=line, key=env)
            elif stack[-1][0] == env:
                stack.pop()
            else:
                expected = stack[-1][0]
                self.add("error", "environment_mismatch", f"Environment {env} closed while {expected} was open",
                         file=path, line=line, key=env, evidence=f"open {expected} at line {stack[-1][1]}")
                stack.pop()
        for env, line in stack:
            self.add("error", "unclosed_environment", f"Environment {env} has no matching end in this file",
                     file=path, line=line, key=env)
        for match in re.finditer(r"\\graphicspath\s*\{(?P<paths>(?:\s*\{[^{}]*\})+)\s*\}", text):
            for directory in re.findall(r"\{([^{}]*)\}", match.group("paths")):
                if directory not in self.graphicspaths:
                    self.graphicspaths.append(directory)
        graphics = re.compile(r"\\includegraphics\s*(?:\[[^]]*\])?\s*\{([^{}]+)\}")
        for match in graphics.finditer(text):
            self.graphics.append({
                "target": match.group(1).strip(), "file": path, "line": line_at(text, match.start()),
            })

    def check_graphics(self) -> None:
        for item in self.graphics:
            target = item["target"]
            path = item["file"]
            p = Path(target)
            if p.is_absolute():
                self.add("warning", "absolute_graphic", "Absolute graphics path reduces portability", file=path,
                         line=item["line"], evidence=target)
                directories = [""]
            else:
                directories = self.graphicspaths or [""]
            candidates: list[Path] = []
            outside = False
            for directory in directories:
                base = p if p.is_absolute() else self.root / directory / p
                if not within(base, self.root):
                    outside = True
                    continue
                candidates.extend([base] if base.suffix else [Path(str(base) + suffix) for suffix in GRAPHIC_SUFFIXES])
            if outside and not candidates:
                self.add("error", "graphic_outside_project", "Graphics path leaves the project root; it was not inspected", file=path,
                         line=item["line"], evidence=target)
                continue
            if not any(candidate.exists() for candidate in candidates):
                self.add("error", "missing_graphic", "Graphics file was not found from the project root or declared graphicspath",
                         file=path, line=item["line"], evidence=target)

    def read_bib(self, path: Path) -> None:
        path = path.resolve()
        if path in self.bibs:
            return
        try:
            raw = path.read_bytes()
        except OSError as exc:
            self.operational_errors += 1
            self.add("error", "bibliography_unreadable", str(exc), file=path)
            return
        encoding = "utf-8-sig"
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            encoding = "latin-1"
            text = raw.decode(encoding)
            self.add("warning", "non_utf8_bibliography", "Bibliography decoded as Latin-1; UTF-8 conversion needs review", file=path)
        self.bibs[path] = {"path": display_path(path, self.root), "sha256": sha256(raw), "bytes": len(raw), "encoding": encoding}
        entries, malformed = scan_bib_entries(text)
        for offset in malformed:
            self.add("error", "malformed_bibliography", "Malformed or unterminated BibTeX entry", file=path,
                     line=line_at(text, offset))
        for key, offset in entries:
            self.bib_keys.setdefault(key, []).append({"file": display_path(path, self.root), "line": line_at(text, offset)})

    def cross_check(self) -> None:
        for key, locations in self.labels.items():
            if len(locations) > 1:
                self.add("error", "duplicate_label", f"Label {key!r} is defined {len(locations)} times",
                         file=self.root / locations[1]["file"], line=locations[1]["line"], key=key,
                         evidence=json.dumps(locations, ensure_ascii=False))
        for key, locations in self.bib_keys.items():
            if len(locations) > 1:
                self.add("error", "duplicate_bib_key", f"Bib key {key!r} is defined {len(locations)} times",
                         file=self.root / locations[1]["file"], line=locations[1]["line"], key=key,
                         evidence=json.dumps(locations, ensure_ascii=False))
        for ref in self.references:
            if ref["key"] not in self.labels:
                code = "external_reference_unverified" if self.external_refs else "undefined_reference"
                severity = "warning" if self.external_refs else "error"
                self.add(severity, code, f"Reference {ref['key']!r} has no local label" +
                         ("; external-document resolution requires compilation" if self.external_refs else ""),
                         file=ref["file"], line=ref["line"], key=ref["key"])
        for cite in self.citations:
            if cite["key"] not in self.bib_keys:
                self.add("error", "undefined_citation", f"Citation {cite['key']!r} has no declared BibTeX entry",
                         file=cite["file"], line=cite["line"], key=cite["key"])
        if self.citations and not self.bib_directives:
            self.add("error", "missing_bibliography_directive", "Citations exist but no bibliography resource was declared")

    def parse_log(self, path: Path) -> None:
        path = path.resolve()
        try:
            raw = path.read_bytes()
        except OSError as exc:
            self.operational_errors += 1
            self.add("error", "log_unreadable", str(exc), file=path)
            return
        text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines()
        log_info: dict[str, Any] = {
            "path": display_path(path, self.root), "sha256": sha256(raw), "bytes": len(raw),
            "replacement_characters": text.count("\ufffd"), "output_written": None, "engine_banner": lines[0] if lines else None,
        }
        outputs = list(re.finditer(r"Output written on\s+(.+?)\s+\((\d+) pages?(?:,\s*(\d+) bytes)?\)", text))
        if outputs:
            output = outputs[-1]
            log_info["output_written"] = {
                "target": output.group(1), "pages": int(output.group(2)),
                "bytes": int(output.group(3)) if output.group(3) else None,
            }
        file_line = re.compile(r"^(?P<file>(?:[A-Za-z]:[\\/])?.+?):(?P<line>\d+):\s*(?P<message>.*)$")
        seen: set[tuple[Any, ...]] = set()

        def log_add(severity: str, code: str, message: str, index: int, *, source: str | None = None,
                    source_line: int | None = None, key: str | None = None) -> None:
            identity = (code, source, source_line, key, message)
            if identity in seen:
                return
            seen.add(identity)
            file = self.root / source if source and not Path(source).is_absolute() else Path(source) if source else None
            self.add(severity, code, message, file=file, line=source_line, key=key, log_line=index + 1, evidence=lines[index])

        for i, line in enumerate(lines):
            match = file_line.match(line)
            if match:
                log_add("error", "log_file_line_error", match.group("message"), i,
                        source=match.group("file"), source_line=int(match.group("line")))
            if line.startswith("!"):
                source_line = None
                if not match:
                    for following in lines[i + 1:i + 12]:
                        marker = re.search(r"\bl\.(\d+)", following)
                        if marker:
                            source_line = int(marker.group(1))
                            break
                log_add("error", "log_tex_error", line[1:].strip(), i,
                        source=match.group("file") if match else None,
                        source_line=int(match.group("line")) if match else source_line)
            if re.match(r"^(?:Emergency stop|Fatal error|latexmk: Failure)", line):
                log_add("error", "log_fatal", line, i)
            backend_location = re.search(r"(?:---)?line\s+(\d+)\s+of\s+(\S+)", line)
            backend_source = backend_location.group(2) if backend_location else None
            backend_line = int(backend_location.group(1)) if backend_location else None
            if re.search(r"\bERROR\s+-\s+", line):
                log_add("error", "biber_error", line, i, source=backend_source, source_line=backend_line)
            elif re.search(r"\bWARN\s+-\s+", line):
                log_add("warning", "biber_warning", line, i, source=backend_source, source_line=backend_line)
            if line.startswith("Warning--"):
                log_add("warning", "bibtex_warning", line, i, source=backend_source, source_line=backend_line)
            if re.match(r"^(?:I couldn't open|I found no|I was expecting|I couldn't|You're missing|Illegal,|Sorry,|Couldn't)", line):
                log_add("error", "bibtex_error", line, i, source=backend_source, source_line=backend_line)
            ref = re.search(r"LaTeX Warning: Reference\s+[`']([^']+)'.*?undefined", line)
            if ref:
                log_add("warning", "log_undefined_reference", line, i, key=ref.group(1))
            cite = re.search(r"LaTeX Warning: Citation\s+[`']([^']+)'.*?undefined", line)
            if cite:
                log_add("warning", "log_undefined_citation", line, i, key=cite.group(1))
            if re.search(r"(?:Label\(s\) may have changed|Rerun to get|Please \(re\)run|Please rerun)", line):
                log_add("warning", "rerun_required", line, i)
            overfull = re.search(r"Overfull \\([hv])box \(([\d.]+)pt too (?:wide|high)\)", line)
            if overfull:
                amount = float(overfull.group(2))
                source_line = None
                marker = re.search(r"(?:at lines?|detected at line)\s+(\d+)", line)
                if marker:
                    source_line = int(marker.group(1))
                code = "overfull_box_review" if amount >= self.overfull_threshold else "overfull_box_minor"
                log_add("warning" if amount >= self.overfull_threshold else "info", code, line, i, source_line=source_line)
            elif re.search(r"(?:LaTeX|Package\s+\w+|Class\s+\w+) Warning:", line) and not ref and not cite:
                log_add("warning", "log_warning", line, i)
            if "Missing character:" in line:
                log_add("warning", "missing_character", line, i)
        self.logs.append(log_info)

    def report(self) -> dict[str, Any]:
        counts = Counter(f["code"] for f in self.findings)
        severities = Counter(f["severity"] for f in self.findings)
        ordered = sorted(enumerate(self.findings), key=lambda item: ({"error": 0, "warning": 1, "info": 2}.get(item[1]["severity"], 3), item[0]))
        reported = [f for _, f in ordered[:MAX_REPORTED_FINDINGS]]
        return {
            "schema_version": SCHEMA,
            "audit_status": "incomplete" if self.operational_errors else "completed",
            "main": display_path(self.main, self.root),
            "project_root": self.root.as_posix(),
            "sources": sorted(self.sources.values(), key=lambda x: x["path"]),
            "bibliographies": sorted(self.bibs.values(), key=lambda x: x["path"]),
            "logs": self.logs,
            "summary": {
                "source_files": len(self.sources), "bibliography_files": len(self.bibs),
                "labels": len(self.labels), "references": len(self.references), "citations": len(self.citations),
                "errors": severities.get("error", 0), "warnings": severities.get("warning", 0), "info": severities.get("info", 0),
                "operational_errors": self.operational_errors,
                "by_code": dict(sorted(counts.items())),
            },
            "findings": reported,
            "findings_omitted": max(0, len(self.findings) - len(reported)),
            "limitations": [
                "Static parsing does not expand macros and cannot prove scientific or visual correctness.",
                "Log attribution is heuristic; inspect the cited source and complete log before editing.",
                "A written PDF or zero audit errors alone does not prove that the latest sources compile successfully.",
            ],
        }


def add_comparison(report: dict[str, Any], baseline_path: Path, current_findings: list[dict[str, Any]]) -> None:
    raw = baseline_path.read_bytes()
    baseline = json.loads(raw.decode("utf-8-sig"))
    if baseline.get("schema_version") != SCHEMA or not isinstance(baseline.get("findings"), list):
        raise ValueError("Baseline is not a compatible latex audit report")
    current_summary = report["summary"]
    baseline_summary = baseline.get("summary", {})
    keys = sorted((set(current_summary) & set(baseline_summary)) - {"by_code"})
    comparison: dict[str, Any] = {
        "path": baseline_path.resolve().as_posix(), "sha256": sha256(raw),
        "count_deltas": {k: current_summary[k] - baseline_summary[k] for k in keys
                         if isinstance(current_summary[k], int) and isinstance(baseline_summary[k], int)},
        "comparison_note": "Count and fingerprint changes are diagnostic evidence, not a platform score or proof of semantic improvement.",
    }
    if baseline.get("findings_omitted", 0):
        comparison.update({
            "finding_diff_status": "unavailable_baseline_truncated",
            "new_findings": None, "resolved_findings": None,
        })
    else:
        current_counter = Counter(normalize_fingerprint(f) for f in current_findings)
        baseline_counter = Counter(normalize_fingerprint(f) for f in baseline["findings"])
        current_examples = {normalize_fingerprint(f): f for f in current_findings}
        baseline_examples = {normalize_fingerprint(f): f for f in baseline["findings"]}
        new: list[dict[str, Any]] = []
        resolved: list[dict[str, Any]] = []
        for fingerprint in sorted((current_counter - baseline_counter).keys()):
            finding = dict(current_examples[fingerprint])
            finding["occurrences"] = (current_counter - baseline_counter)[fingerprint]
            new.append(finding)
        for fingerprint in sorted((baseline_counter - current_counter).keys()):
            finding = dict(baseline_examples[fingerprint])
            finding["occurrences"] = (baseline_counter - current_counter)[fingerprint]
            resolved.append(finding)
        comparison.update({
            "finding_diff_status": "completed", "new_findings": new[:100], "resolved_findings": resolved[:100],
            "new_findings_omitted": max(0, len(new) - 100), "resolved_findings_omitted": max(0, len(resolved) - 100),
        })
    report["comparison_to_baseline"] = comparison


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main", required=True, type=Path, help="Main .tex file")
    parser.add_argument("--project-root", type=Path, help="Allowed source root; defaults to main file's parent")
    parser.add_argument("--log", type=Path, action="append", default=[], help="Build .log/.blg file; repeatable")
    parser.add_argument("--baseline", type=Path, help="Earlier audit JSON for a diagnostic delta")
    parser.add_argument("--overfull-threshold", type=float, default=5.0, help="Points at which overfull boxes require review (default: 5)")
    parser.add_argument("--output", required=True, type=Path, help="Audit JSON destination")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    try:
        main_path = args.main.resolve()
        root = (args.project_root or args.main.parent).resolve()
        if not main_path.is_file():
            raise ValueError(f"Main TeX file does not exist: {main_path}")
        if not within(main_path, root):
            raise ValueError("Main TeX file must be inside the project root")
        if not math.isfinite(args.overfull_threshold) or args.overfull_threshold < 0:
            raise ValueError("Overfull threshold must be finite and nonnegative")
        audit = Audit(main_path, root, args.overfull_threshold)
        audit.read_source(main_path)
        # Bibliography directives in recursively loaded sources are scanned after all sources exist.
        for source, cleaned in list(audit.cleaned.items()):
            for pattern, suffix in ((r"\\bibliography\s*\{([^{}]+)\}", True), (r"\\addbibresource(?:\s*\[[^]]*\])?\s*\{([^{}]+)\}", False)):
                for match in re.finditer(pattern, cleaned):
                    audit.bib_directives += 1
                    for item in match.group(1).split(","):
                        target = item.strip()
                        if not target:
                            continue
                        candidate = Path(target) if Path(target).is_absolute() else root / target
                        if not within(candidate, root):
                            audit.add("error", "bibliography_outside_project", "Bibliography path leaves the project root; it was not inspected",
                                      file=source, line=line_at(cleaned, match.start()), evidence=target)
                            continue
                        candidates = [candidate.with_suffix(".bib")] if suffix and not candidate.suffix else [candidate]
                        existing = next((p for p in candidates if p.is_file()), None)
                        if existing is None:
                            audit.add("error", "missing_bibliography", "Bibliography file was not found from the project build directory", file=source,
                                      line=line_at(cleaned, match.start()), evidence=target)
                        else:
                            audit.read_bib(existing)
        audit.check_graphics()
        audit.cross_check()
        for log in args.log:
            audit.parse_log(log)
        report = audit.report()
        output_path = args.output.resolve()
        protected = {main_path, *audit.sources.keys(), *audit.bibs.keys(), *(log.resolve() for log in args.log)}
        if args.baseline:
            protected.add(args.baseline.resolve())
        if output_path in protected:
            raise ValueError("Output path must not overwrite a source, bibliography, log, main file, or baseline")
        if args.baseline:
            add_comparison(report, args.baseline, audit.findings)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(f".la-{os.getpid()}-{uuid.uuid4().hex[:8]}.tmp")
        with temporary.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, args.output)
        print(json.dumps({"audit_status": report["audit_status"], "output": output_path.as_posix(), "summary": report["summary"]}, ensure_ascii=False))
        return 2 if audit.operational_errors else 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"latex_audit: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

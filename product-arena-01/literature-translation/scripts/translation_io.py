#!/usr/bin/env python3
"""Prepare source blocks, apply translation deltas, and bind semantic reviews.

Standard library only. PDF extraction uses the declared pdftotext executable.
The source map proves coverage of extracted text, not perfect PDF visual reading.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = "literature-translation-source-map/v3"
LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "­": ""})
SENTENCE_RE = re.compile(r"(?<!\\)\[([ST]\d+)\]")
ABBREVIATIONS = re.compile(
    r"\b(?:Fig|Figs|Eq|Eqs|Dr|Prof|Mr|Mrs|Ms|No|Ref|Refs|Sec|Secs|vs|ca|approx|i\.e|e\.g|et al|Phys|Rev|Lett|Proc|Natl|Acad|Sci|Technol|Comput|Methods|Med|Res|Int|Vol|pp)\.",
    re.IGNORECASE,
)
INITIALS_RE = re.compile(r"(?<!\S)[A-Z]\.(?=\s|$)")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def atomic_json(path: Path, value: Any) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, 1):
            if line.strip():
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError(f"JSONL line {line_number} is not an object")
                records.append(value)
    if not records:
        raise ValueError("segment list is empty")
    return records


def atomic_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None:
    atomic_text(path, "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records))


def normalize_clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def source_content_text(text: str) -> str:
    without_markers = re.sub(r"(?<!\\)\[S\d+\]", "", text)
    without_markers = re.sub(r"\\(\[[ST]\d+(?:\s*(?:,|;|–|—|-)\s*[ST]?\d+)*\])", r"\1", without_markers)
    return re.sub(r"\s+", " ", without_markers).strip()


def relevant_glossary(segment: dict[str, Any], glossary: dict[str, Any]) -> dict[str, Any]:
    segment_id = segment.get("id")
    source = source_content_text(str(segment.get("source", "")))
    entries = []
    relevant_terms = set()
    for entry in glossary.get("entries", []):
        if not isinstance(entry, dict):
            continue
        source_ids = entry.get("source_ids", [])
        raw_aliases = entry.get("aliases", [])
        aliases = [entry.get("source_term", "")] + ([item for item in raw_aliases if isinstance(item, str)] if isinstance(raw_aliases, list) else [])
        occurs = any(alias and re.search(r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])", source, re.IGNORECASE) for alias in aliases)
        if (isinstance(source_ids, list) and segment_id in source_ids) or occurs:
            entries.append(entry)
            if isinstance(entry.get("source_term"), str):
                relevant_terms.add(entry["source_term"])
    changes = []
    for change in glossary.get("changes", []):
        if not isinstance(change, dict):
            continue
        updated = change.get("updated_segment_ids", [])
        if (isinstance(updated, list) and segment_id in updated) or change.get("source_term") in relevant_terms:
            changes.append(change)
    return {"entries": entries, "changes": changes}


def review_hash(segment: dict[str, Any], glossary: dict[str, Any]) -> str:
    payload = {
        "id": segment.get("id"),
        "source": segment.get("source"),
        "translation": segment.get("translation"),
        "alignment": segment.get("alignment"),
        "glossary": relevant_glossary(segment, glossary),
    }
    return sha256_bytes(canonical_json(payload).encode("utf-8"))


def parse_pages(value: str | None) -> set[int] | None:
    if not value:
        return None
    pages: set[int] = set()
    for part in value.split(","):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part.strip())
        if not match:
            raise ValueError("--pages must look like 1-3,7")
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start:
            raise ValueError("invalid page range")
        pages.update(range(start, end + 1))
    return pages


def extract_text(path: Path) -> tuple[str, str]:
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8-sig"), "direct UTF-8 text"
    executable = shutil.which("pdftotext")
    if not executable:
        raise RuntimeError("pdftotext is unavailable; use the declared OCR/text tool and prepare from its UTF-8 text output")
    completed = subprocess.run(
        [executable, "-enc", "UTF-8", str(path), "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("pdftotext failed: " + completed.stderr.decode("utf-8", "replace").strip())
    text = completed.stdout.decode("utf-8")
    if not text.strip():
        raise RuntimeError("PDF has no usable text layer; use declared OCR and rerun prepare on its UTF-8 output")
    return text, "pdftotext default reading order; visual/layout verification still required"


def table_like(text: str) -> bool:
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        return False
    structured = sum(bool(re.search(r"\S(?:\s{2,}|\|)\S", line)) for line in lines)
    return structured >= max(2, int((len(lines) + 1) / 2))


def classify_block(text: str, page: int, position: int, table_hint: bool = False, in_references: bool = False) -> str:
    stripped = text.strip()
    first = stripped.splitlines()[0].strip() if stripped.splitlines() else ""
    if table_hint:
        return "table"
    if in_references:
        return "reference"
    if page == 1 and position == 0 and len(stripped) < 500:
        return "title"
    if re.match(r"^(?:Figure|Fig\.?|Table|Scheme|图|表)\s*[A-Z]?\d+", first, re.IGNORECASE):
        return "caption"
    if "\\begin{" in stripped or (stripped.count("$") >= 2 and len(stripped) < 1000):
        return "equation"
    if len(stripped) < 180 and not re.search(r"[.!?。！？]$", stripped):
        return "heading"
    if re.match(r"^(?:\[\d+\]|\d+\.)\s+", first) and re.search(r"\b(?:doi|https?://|journal|vol\.|pp\.)\b", stripped, re.IGNORECASE):
        return "reference"
    return "paragraph"


def clean_lines(text: str, preserve_lines: bool = False) -> tuple[str, list[str]]:
    operations = []
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").translate(LIGATURES)
    if normalized != text:
        operations.append("normalized newlines, ligatures and soft hyphens")
    if "\\begin{" in normalized or "$$" in normalized:
        operations.append("preserved display-math line breaks")
        return normalized.strip(), operations
    if preserve_lines:
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in normalized.split("\n") if line.strip()]
        operations.append("preserved table-like row boundaries")
        return "\n".join(lines), operations
    dehyphenated, count = re.subn(r"([A-Za-z])-[ \t]*\n([a-z])", r"\1- \2", normalized)
    if count:
        operations.append(f"preserved {count} line-ending hyphen(s) without guessing lexical dehyphenation")
    joined = re.sub(r"[ \t]*\n[ \t]*", " ", dehyphenated)
    joined = re.sub(r"[ \t]+", " ", joined).strip()
    return joined, operations


def mark_sentences(text: str, kind: str) -> str:
    text = re.sub(r"(?<!\\)\[([ST]\d+(?:\s*(?:,|;|–|—|-)\s*[ST]?\d+)*)\]", r"\\[\1]", text)
    if kind in {"title", "heading", "table", "equation", "reference", "other"}:
        return "[S1] " + text
    placeholders: dict[str, str] = {}

    def protect(match: re.Match[str]) -> str:
        key = f"ABBRPLACEHOLDER{len(placeholders)}X"
        placeholders[key] = match.group(0)
        return key

    protected = ABBREVIATIONS.sub(protect, text)
    protected = INITIALS_RE.sub(protect, protected)
    parts = re.split(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])|(?<=[。！？])\s*", protected)
    restored = []
    for part in parts:
        value = part.strip()
        for key, original in placeholders.items():
            value = value.replace(key, original)
        if value:
            restored.append(value)
    if not restored:
        restored = [text]
    return " ".join(f"[S{index}] {part}" for index, part in enumerate(restored, 1))


def block_chunks(page_text: str) -> list[str]:
    chunks = [item.strip() for item in re.split(r"\n\s*\n", page_text.replace("\r\n", "\n")) if item.strip()]
    result = []
    for chunk in chunks:
        # Very long extraction blocks are split only at existing line boundaries;
        # no source characters are discarded. Agents may merge adjacent blocks.
        if len(chunk) <= 12000:
            result.append(chunk)
            continue
        lines = chunk.splitlines()
        current: list[str] = []
        size = 0
        for line in lines:
            if current and size + len(line) > 10000 and re.search(r"[.!?。！？]$", current[-1].strip()):
                result.append("\n".join(current).strip())
                current = []
                size = 0
            current.append(line)
            size += len(line) + 1
        if current:
            result.append("\n".join(current).strip())
    return result


def prepare(args: argparse.Namespace) -> None:
    output = args.output_dir.resolve()
    segments_path = output / "segments.jsonl"
    map_path = output / "source-map.json"
    if segments_path.exists() or map_path.exists():
        raise RuntimeError("prepare refuses to overwrite existing source-map.json or segments.jsonl; use a new work directory")
    case = read_json(args.case)
    case_id = case.get("case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("case.json requires a non-empty case_id")
    selected_pages = parse_pages(args.pages)
    documents = []
    all_blocks = []
    segments = []
    coverage_exclusions = []
    page_ledger = []
    page_reviews = []
    for document_index, source in enumerate(args.source, 1):
        document_id = f"D{document_index:03d}"
        raw_text, extraction = extract_text(source)
        raw_relative = Path("raw") / f"{document_id}.txt"
        atomic_text(output / raw_relative, raw_text)
        pages = raw_text.split("\f")
        if pages and not pages[-1].strip():
            pages.pop()
        available_pages = set(range(1, len(pages) + 1))
        missing_pages = sorted((selected_pages or set()) - available_pages)
        if missing_pages:
            raise ValueError(f"requested pages do not exist in {source}: {missing_pages}; available pages={len(pages)}")
        page_numbers = sorted(selected_pages or available_pages)
        documents.append({
            "document_id": document_id,
            "path": str(source.resolve()),
            "sha256": sha256_file(source),
            "raw_text_path": raw_relative.as_posix(),
            "raw_text_sha256": sha256_bytes(raw_text.encode("utf-8")),
            "page_count": len(pages),
            "extraction": extraction,
        })
        order = 0
        in_references = False
        for page_number, page_text in enumerate(pages, 1):
            page_block_count = 0
            page_char_count = 0
            for position, raw_block in enumerate(block_chunks(page_text)):
                order += 1
                table_hint = table_like(raw_block)
                clean, operations = clean_lines(raw_block, preserve_lines=table_hint)
                if not clean:
                    continue
                page_block_count += 1
                page_char_count += len(clean)
                block_id = f"{document_id}-B{order:04d}"
                in_scope = selected_pages is None or page_number in selected_pages
                block = {
                    "id": block_id,
                    "document_id": document_id,
                    "order_index": order,
                    "pages": [page_number],
                    "in_scope": in_scope,
                    "raw_text": raw_block,
                    "text": clean,
                    "text_sha256": sha256_bytes(normalize_clean_text(clean).encode("utf-8")),
                    "clean_operations": operations,
                }
                all_blocks.append(block)
                if not in_scope:
                    coverage_exclusions.append({
                        "source_block_id": block_id,
                        "pages": [page_number],
                        "text_sha256": block["text_sha256"],
                        "reason": "任务页码范围之外；由 prepare --pages 自动标记",
                    })
                    continue
                reference_heading = re.fullmatch(r"(?:\d+\.?\s*)?(?:References|Bibliography|参考文献)", clean, re.IGNORECASE)
                appendix_heading = re.fullmatch(r"(?:\d+\.?\s*)?(?:Appendix|Appendices|Supplementary(?:\s+Materials?)?|附录|补充材料)", clean, re.IGNORECASE)
                if reference_heading:
                    in_references = True
                elif appendix_heading:
                    in_references = False
                kind = "heading" if reference_heading or appendix_heading else classify_block(clean, page_number, position, table_hint, in_references)
                segment_id = f"P{len(segments) + 1:04d}"
                segments.append({
                    "id": segment_id,
                    "kind": kind,
                    "document_id": document_id,
                    "source_block_ids": [block_id],
                    "locator": {"pages": [page_number], "section": "References" if in_references and not reference_heading else "", "paragraph": len(segments) + 1},
                    "source": mark_sentences(clean, kind),
                    "translation": "",
                    "alignment": {},
                    "status": "pending",
                    "rationale": "",
                    "uncertainty": ["待翻译"],
                })
            if selected_pages is None or page_number in selected_pages:
                ledger_entry = {"document_id": document_id, "page": page_number, "blocks": page_block_count, "characters": page_char_count, "status": "text_extracted" if page_block_count else "no_text_layer"}
                page_ledger.append(ledger_entry)
                if page_block_count == 0:
                    page_reviews.append({"document_id": document_id, "page": page_number, "resolved": False, "reason": "任务内页面无文字层；需渲染确认空白、视觉内容或 OCR"})
                    coverage_exclusions.append({"document_id": document_id, "pages": [page_number], "reason": "无文字层，待页面核验", "exclusion_type": "unresolved_page", "verified": False})
        if not page_numbers:
            raise ValueError(f"no pages selected for {source}")
    if not segments:
        raise RuntimeError("no in-scope source blocks were prepared")
    source_map = {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "documents": documents,
        "blocks": all_blocks,
        "page_ledger": page_ledger,
        "coverage_limit": "Coverage is closed over extracted text blocks; visual PDF omissions still require page/layout review.",
    }
    atomic_json(map_path, source_map)
    atomic_jsonl(segments_path, segments)
    glossary_path = output / "glossary.json"
    if not glossary_path.exists():
        atomic_json(glossary_path, {"entries": [], "changes": []})
    pages_in_scope = sorted({entry["page"] for entry in page_ledger})
    base = {
        "case_id": case_id,
        "coverage": {
            "scope": "prepare 生成的任务范围内全部源块；如调整范围必须保留源块级排除依据",
            "expected_segments": len(segments),
            "pages_in_scope": pages_in_scope,
            "excluded_blocks": coverage_exclusions,
            "page_reviews": page_reviews,
            "reading_order_checked": False,
        },
        "semantic_review": {
            "completed": False,
            "reviewed_segment_ids": [],
            "reviewed_segment_hashes": {},
            "checks": [],
            "not_applicable": [],
        },
    }
    atomic_json(output / "result-base.json", base)
    print(json.dumps({"status": "prepared", "segments": len(segments), "source_blocks": len(all_blocks), "output_dir": str(output)}, ensure_ascii=False))


def marker_ids(text: str, prefix: str) -> list[str]:
    return [value for value in SENTENCE_RE.findall(text) if value.startswith(prefix)]


def apply(args: argparse.Namespace) -> None:
    segments = read_jsonl(args.segments)
    by_id = {item.get("id"): item for item in segments}
    batch = read_json(args.batch)
    items = batch.get("items") if isinstance(batch, dict) else batch
    if not isinstance(items, list) or not items:
        raise ValueError("batch must be a non-empty array or an object with items")
    base = read_json(args.result_base)
    seen = set()
    updates = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ValueError("each batch item requires a string id")
        segment_id = item["id"]
        if segment_id in seen or segment_id not in by_id:
            raise ValueError(f"unknown or duplicate segment id: {segment_id}")
        seen.add(segment_id)
        translation = item.get("translation", "")
        status = item.get("status", "translated")
        if not isinstance(translation, str) or status not in {"translated", "draft", "pending", "untranslated"}:
            raise ValueError(f"invalid translation/status for {segment_id}")
        rationale = item.get("rationale", "")
        uncertainty = item.get("uncertainty", [])
        if not isinstance(rationale, str) or not isinstance(uncertainty, list) or not all(isinstance(x, str) and x.strip() for x in uncertainty):
            raise ValueError(f"invalid rationale/uncertainty for {segment_id}")
        if status == "translated" and (not translation.strip() or not rationale.strip()):
            raise ValueError(f"translated segment requires translation and concise rationale: {segment_id}")
        if status in {"pending", "untranslated"} and (not uncertainty or translation.strip()):
            raise ValueError(f"pending/untranslated segment requires a reason and empty translation: {segment_id}")
        optional = {key: item.get(key) for key in ("protected", "term_exceptions", "term_senses", "order_exceptions")}
        if optional["protected"] is not None and (not isinstance(optional["protected"], list) or not all(isinstance(x, str) and x for x in optional["protected"])):
            raise ValueError(f"protected must be a non-empty-string array: {segment_id}")
        if optional["term_exceptions"] is not None and not isinstance(optional["term_exceptions"], list):
            raise ValueError(f"term_exceptions must be an array: {segment_id}")
        if optional["term_senses"] is not None and (not isinstance(optional["term_senses"], dict) or not all(isinstance(k, str) and isinstance(v, str) and k and v for k, v in optional["term_senses"].items())):
            raise ValueError(f"term_senses must map non-empty strings: {segment_id}")
        if optional["order_exceptions"] is not None and not isinstance(optional["order_exceptions"], dict):
            raise ValueError(f"order_exceptions must be an object: {segment_id}")
        source_markers = marker_ids(str(by_id[segment_id].get("source", "")), "S")
        if source_markers != [f"S{index}" for index in range(1, len(source_markers) + 1)]:
            raise ValueError(f"source markers must be continuous from S1: {segment_id}")
        target_markers = marker_ids(translation, "T")
        alignment = item.get("alignment")
        if translation.strip():
            if target_markers != [f"T{index}" for index in range(1, len(target_markers) + 1)]:
                raise ValueError(f"translation markers must be continuous from T1: {segment_id}")
            if alignment is None and len(source_markers) == len(target_markers):
                alignment = {source: [target] for source, target in zip(source_markers, target_markers)}
            if not isinstance(alignment, dict) or set(alignment) != set(source_markers):
                raise ValueError(f"alignment must explicitly cover every source sentence: {segment_id}")
            aligned = []
            for source_marker, targets in alignment.items():
                if not isinstance(targets, list) or not targets or not all(isinstance(target, str) for target in targets) or len(targets) != len(set(targets)):
                    raise ValueError(f"invalid target alignment for {segment_id}:{source_marker}")
                aligned.extend(targets)
            if set(aligned) != set(target_markers):
                raise ValueError(f"alignment must cover every target sentence exactly: {segment_id}")
        else:
            alignment = {}
        updates.append({"id": segment_id, "translation": translation, "status": status, "rationale": rationale, "uncertainty": uncertainty, "alignment": alignment, "optional": optional})
    for update in updates:
        segment = by_id[update["id"]]
        for key in ("translation", "status", "rationale", "uncertainty", "alignment"):
            segment[key] = update[key]
        for key, value in update["optional"].items():
            if value is not None:
                segment[key] = value
        invalidate_review(base, {update["id"]})
    atomic_jsonl(args.segments, segments)
    atomic_json(args.result_base, base)
    print(json.dumps({"status": "applied", "segments": len(updates)}, ensure_ascii=False))


def mark_reviewed(args: argparse.Namespace) -> None:
    segments = read_jsonl(args.segments)
    glossary = read_json(args.glossary)
    base = read_json(args.result_base)
    by_id = {item.get("id"): item for item in segments}
    ids = [item["id"] for item in segments if item.get("status") == "translated"] if args.all_translated else args.segment_id
    if not ids:
        raise ValueError("provide --segment-id or --all-translated")
    if len(set(ids)) != len(ids) or any(value not in by_id or by_id[value].get("status") != "translated" for value in ids):
        raise ValueError("review ids must be unique ids of translated segments")
    review = base.setdefault("semantic_review", {})
    hashes = review.setdefault("reviewed_segment_hashes", {})
    for segment_id in ids:
        hashes[segment_id] = review_hash(by_id[segment_id], glossary)
    review["reviewed_segment_ids"] = sorted(hashes)
    review["checks"] = args.checks
    review["not_applicable"] = args.not_applicable
    if args.complete:
        expected = {item["id"] for item in segments if item.get("status") == "translated"}
        if set(hashes) != expected:
            raise ValueError("cannot complete review until every translated segment has a current review hash")
        review["completed"] = True
    atomic_json(args.result_base, base)
    print(json.dumps({"status": "review_recorded", "reviewed_segments": len(hashes), "completed": review.get("completed") is True}, ensure_ascii=False))


def source_sentence_parts(text: str) -> list[str]:
    matches = [match for match in SENTENCE_RE.finditer(text) if match.group(1).startswith("S")]
    if not matches:
        return [normalize_clean_text(text)]
    parts = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        value = text[match.end():end].strip()
        if value:
            parts.append(value)
    return parts


def apply_source_boundary(left: str, right: str, action: str) -> tuple[str, bool]:
    left = left.strip()
    right = right.strip()
    if action == "space":
        return left + " " + right, True
    if action == "keep-hyphen":
        return left + right, True
    if action == "dehyphenate" and re.search(r"[A-Za-z]-$", left) and re.match(r"^[a-z]", right):
        return left[:-1] + right, True
    return left + " " + right, False


def invalidate_review(base: dict[str, Any], ids: set[str]) -> None:
    review = base.setdefault("semantic_review", {})
    hashes = review.setdefault("reviewed_segment_hashes", {})
    for segment_id in ids:
        hashes.pop(segment_id, None)
    review["reviewed_segment_ids"] = [value for value in review.get("reviewed_segment_ids", []) if value not in ids]
    review["completed"] = False


def merge(args: argparse.Namespace) -> None:
    segments = read_jsonl(args.segments)
    by_id = {item.get("id"): item for item in segments}
    if len(args.segment_id) < 2 or len(set(args.segment_id)) != len(args.segment_id) or any(value not in by_id for value in args.segment_id):
        raise ValueError("merge requires at least two unique, existing segment ids in reading order")
    selected = [by_id[value] for value in args.segment_id]
    if any(item.get("status") != "pending" for item in selected):
        raise ValueError("merge only handles pending segments; finish layout correction before translation")
    first = selected[0]
    boundary_actions = args.boundary_action or ["space"] * (len(selected) - 1)
    if len(boundary_actions) != len(selected) - 1:
        raise ValueError("provide exactly one --boundary-action per inter-segment boundary")
    if any(action != "space" for action in boundary_actions) and not args.verified:
        raise ValueError("keep-hyphen/dehyphenate boundaries require --verified after source/layout inspection")
    source_parts = source_sentence_parts(str(selected[0].get("source", "")))
    first_operations = selected[0].get("boundary_operations", [])
    if not isinstance(first_operations, list):
        raise ValueError("existing boundary_operations must be arrays")
    boundary_operations = list(first_operations)
    for index, item in enumerate(selected[1:], 1):
        next_parts = source_sentence_parts(str(item.get("source", "")))
        action = boundary_actions[index - 1]
        combined, valid = apply_source_boundary(source_parts[-1], next_parts[0], action)
        if not valid:
            raise ValueError(f"invalid {action} boundary before {item['id']}")
        if action == "space":
            source_parts.extend(next_parts)
        else:
            source_parts[-1] = combined
            source_parts.extend(next_parts[1:])
        boundary_operations.append({
            "left_block_id": selected[index - 1].get("source_block_ids", [None])[-1],
            "right_block_id": item.get("source_block_ids", [None])[0],
            "action": action,
            "verified": args.verified,
        })
        existing_operations = item.get("boundary_operations", [])
        if not isinstance(existing_operations, list):
            raise ValueError("existing boundary_operations must be arrays")
        boundary_operations.extend(existing_operations)
    merged = {
        "id": first["id"],
        "kind": first.get("kind") if len({item.get("kind") for item in selected}) == 1 else "paragraph",
        "document_id": first.get("document_id"),
        "source_block_ids": [block for item in selected for block in item.get("source_block_ids", [])],
        "boundary_operations": boundary_operations,
        "locator": {
            "pages": sorted({page for item in selected for page in item.get("locator", {}).get("pages", [])}),
            "section": first.get("locator", {}).get("section", ""),
            "paragraph": first.get("locator", {}).get("paragraph"),
        },
        "source": " ".join(f"[S{index}] {part}" for index, part in enumerate(source_parts, 1)),
        "translation": "", "alignment": {}, "status": "pending", "rationale": "", "uncertainty": ["待翻译"],
    }
    selected_ids = set(args.segment_id)
    output = []
    inserted = False
    for item in segments:
        if item.get("id") == first["id"]:
            output.append(merged)
            inserted = True
        elif item.get("id") not in selected_ids:
            output.append(item)
    if not inserted:
        raise ValueError("merge target not found")
    base = read_json(args.result_base)
    base.setdefault("coverage", {})["expected_segments"] = len(output)
    invalidate_review(base, selected_ids)
    atomic_jsonl(args.segments, output)
    atomic_json(args.result_base, base)
    print(json.dumps({"status": "merged", "kept_id": first["id"], "removed_ids": sorted(selected_ids - {first["id"]})}, ensure_ascii=False))


def exclude(args: argparse.Namespace) -> None:
    segments = read_jsonl(args.segments)
    source_map = read_json(args.source_map)
    blocks = {item.get("id"): item for item in source_map.get("blocks", []) if isinstance(item, dict)}
    block = blocks.get(args.source_block_id)
    if not block or block.get("in_scope") is not True:
        raise ValueError("exclude requires an in-scope source block")
    matching = [item for item in segments if args.source_block_id in item.get("source_block_ids", [])]
    if len(matching) != 1 or len(matching[0].get("source_block_ids", [])) != 1:
        raise ValueError("exclude requires exactly one single-block segment")
    if matching[0].get("status") != "pending":
        raise ValueError("exclude only removes a pending segment; never discard translated work")
    if not args.verified:
        raise ValueError("exclude requires --verified after actual source/layout inspection")
    base = read_json(args.result_base)
    coverage = base.setdefault("coverage", {})
    exclusions = coverage.setdefault("excluded_blocks", [])
    if args.source_block_id in {item.get("source_block_id") for item in exclusions if isinstance(item, dict)}:
        raise ValueError("source block is already excluded")
    exclusions.append({
        "source_block_id": args.source_block_id,
        "pages": block.get("pages", []),
        "text_sha256": block.get("text_sha256"),
        "reason": args.reason,
        "exclusion_type": args.exclusion_type,
        "verified": True,
    })
    output = [item for item in segments if item.get("id") != matching[0]["id"]]
    coverage["expected_segments"] = len(output)
    invalidate_review(base, {matching[0]["id"]})
    atomic_jsonl(args.segments, output)
    atomic_json(args.result_base, base)
    print(json.dumps({"status": "excluded", "source_block_id": args.source_block_id}, ensure_ascii=False))


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--case", required=True, type=Path)
    prepare_parser.add_argument("--source", required=True, action="append", type=Path)
    prepare_parser.add_argument("--pages")
    prepare_parser.add_argument("--output-dir", required=True, type=Path)
    prepare_parser.set_defaults(function=prepare)
    apply_parser = commands.add_parser("apply")
    apply_parser.add_argument("--segments", required=True, type=Path)
    apply_parser.add_argument("--batch", required=True, type=Path)
    apply_parser.add_argument("--result-base", required=True, type=Path)
    apply_parser.set_defaults(function=apply)
    review_parser = commands.add_parser("review")
    review_parser.add_argument("--segments", required=True, type=Path)
    review_parser.add_argument("--glossary", required=True, type=Path)
    review_parser.add_argument("--result-base", required=True, type=Path)
    review_parser.add_argument("--segment-id", action="append", default=[])
    review_parser.add_argument("--all-translated", action="store_true")
    review_parser.add_argument("--checks", nargs="+", required=True)
    review_parser.add_argument("--not-applicable", nargs="*", default=[])
    review_parser.add_argument("--complete", action="store_true")
    review_parser.set_defaults(function=mark_reviewed)
    merge_parser = commands.add_parser("merge")
    merge_parser.add_argument("--segments", required=True, type=Path)
    merge_parser.add_argument("--result-base", required=True, type=Path)
    merge_parser.add_argument("--segment-id", action="append", required=True)
    merge_parser.add_argument("--boundary-action", action="append", choices=["space", "keep-hyphen", "dehyphenate"])
    merge_parser.add_argument("--verified", action="store_true")
    merge_parser.set_defaults(function=merge)
    exclude_parser = commands.add_parser("exclude")
    exclude_parser.add_argument("--segments", required=True, type=Path)
    exclude_parser.add_argument("--source-map", required=True, type=Path)
    exclude_parser.add_argument("--result-base", required=True, type=Path)
    exclude_parser.add_argument("--source-block-id", required=True)
    exclude_parser.add_argument("--exclusion-type", required=True, choices=["repeated_header_footer", "duplicate", "non_text_decoration"])
    exclude_parser.add_argument("--reason", required=True)
    exclude_parser.add_argument("--verified", action="store_true")
    exclude_parser.set_defaults(function=exclude)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        args.function(args)
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(f"translation_io error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

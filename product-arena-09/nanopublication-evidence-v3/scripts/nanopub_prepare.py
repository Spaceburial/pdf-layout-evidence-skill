#!/usr/bin/env python3
"""Prepare traceable UTF-8 source text and page/block indexes.

Original-file SHA-256 and extracted-text SHA-256 are deliberately separate.
Scientific assertion selection and semantic support remain Agent responsibilities.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

SOURCE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
TEXT_SUFFIXES = {".txt", ".md", ".json", ".csv", ".xml", ".html"}


def atomic_write_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("wb") as handle:
        handle.write(content)
    temporary.replace(path)


def atomic_write_json(path: Path, value: Any) -> None:
    content = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    atomic_write_bytes(path, content)


def parse_source(argument: str) -> Tuple[str, Path]:
    if "=" not in argument:
        raise ValueError("Source must use SOURCE_ID=ORIGINAL_FILE_PATH syntax.")
    source_id, raw_path = argument.split("=", 1)
    source_id = source_id.strip()
    if not SOURCE_ID_RE.fullmatch(source_id):
        raise ValueError("Source ID must be 1–64 safe ASCII letters, digits, underscores, or hyphens.")
    path = Path(raw_path.strip())
    if not path.is_file():
        raise ValueError("Source file does not exist or is not a regular file: {}".format(path))
    return source_id, path


def trim_span(text: str, start: int, end: int) -> Tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def index_text(source_id: str, text: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    pages: List[Dict[str, Any]] = []
    blocks: List[Dict[str, Any]] = []
    parts = text.split("\f")
    page_total = len(parts) - 1 if text.endswith("\f") and parts else len(parts)
    if not text:
        page_total = 0
    absolute_page_start = 0
    for page_index in range(page_total):
        page_text = parts[page_index]
        page_start = absolute_page_start
        page_end = page_start + len(page_text)
        absolute_page_start = page_end + 1
        page_record: Dict[str, Any] = {
            "source_id": source_id,
            "page": page_index + 1,
            "char_start": page_start,
            "char_end": page_end,
            "text_present": bool(page_text.strip()),
            "block_count": 0,
        }
        line_start = 0
        block_start = None
        block_number = 0

        def emit_block(end: int) -> None:
            nonlocal block_start, block_number
            if block_start is None:
                return
            start, trimmed_end = trim_span(page_text, block_start, end)
            if trimmed_end > start:
                block_number += 1
                block_text = page_text[start:trimmed_end]
                blocks.append({
                    "source_id": source_id,
                    "source_block_id": "{}-P{:04d}-B{:04d}".format(source_id, page_index + 1, block_number),
                    "page": page_index + 1,
                    "char_start": page_start + start,
                    "char_end": page_start + trimmed_end,
                    "text_sha256": hashlib.sha256(block_text.encode("utf-8")).hexdigest(),
                    "text": block_text,
                })
            block_start = None

        for line in page_text.splitlines(keepends=True):
            if line.strip():
                if block_start is None:
                    block_start = line_start
            else:
                emit_block(line_start)
            line_start += len(line)
        emit_block(len(page_text))
        page_record["block_count"] = block_number
        pages.append(page_record)
    return pages, blocks


def extract_pdf(path: Path, timeout_seconds: float) -> bytes:
    executable = shutil.which("pdftotext")
    if executable is None:
        raise RuntimeError("pdftotext is unavailable; use the declared PDF/OCR tools directly and retain the failure as a partial-result limitation.")
    if timeout_seconds < 1:
        raise RuntimeError("Insufficient preparation budget remains for PDF extraction.")
    try:
        completed = subprocess.run(
            [executable, "-layout", "-enc", "UTF-8", str(path.resolve()), "-"],
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("pdftotext exceeded the remaining {:.1f}-second preparation budget.".format(timeout_seconds)) from exc
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace").strip()[:1000]
        raise RuntimeError("pdftotext failed with exit {}: {}".format(completed.returncode, detail))
    return completed.stdout


def prepare_one(source_id: str, path: Path, output_dir: Path, timeout_seconds: float) -> Dict[str, Any]:
    original_bytes = path.read_bytes()
    original_hash = hashlib.sha256(original_bytes).hexdigest()
    if path.suffix.casefold() == ".pdf":
        extracted_bytes = extract_pdf(path, timeout_seconds)
        method = "pdftotext-layout"
    elif path.suffix.casefold() in TEXT_SUFFIXES:
        extracted_bytes = original_bytes
        method = "utf-8-copy"
    else:
        raise RuntimeError("Unsupported source type {}; use an explicitly supported text format or PDF.".format(path.suffix))
    text = extracted_bytes.decode("utf-8")
    if not text.strip():
        raise RuntimeError("No text was extracted; use visual/OCR review and do not report the source as successfully text-prepared.")
    extracted_hash = hashlib.sha256(extracted_bytes).hexdigest()
    text_name = source_id + ".txt"
    blocks_name = source_id + ".blocks.json"
    atomic_write_bytes(output_dir / text_name, extracted_bytes)
    pages, blocks = index_text(source_id, text)
    atomic_write_json(output_dir / blocks_name, {
        "schema_version": "nanopub-source-blocks/v1",
        "source_id": source_id,
        "extracted_text_sha256": extracted_hash,
        "pages": pages,
        "blocks": blocks,
    })
    blank_pages = [page["page"] for page in pages if not page["text_present"]]
    return {
        "source_id": source_id,
        "title": None,
        "authors": [],
        "year": None,
        "version": None,
        "identifiers": {},
        "locator": str(path),
        "content_sha256": original_hash,
        "extracted_text_sha256": extracted_hash,
        "extraction_method": method,
        "text_file": text_name,
        "blocks_file": blocks_name,
        "page_count": len(pages),
        "blank_or_image_only_pages": blank_pages,
        "metadata_note": "Bibliographic fields are intentionally unfilled; populate them only from actual source metadata."
    }


def run(args: argparse.Namespace) -> int:
    if args.budget_seconds <= 0:
        print("budget-seconds must be positive.", file=sys.stderr)
        return 2
    output_dir: Path = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    manifest: Dict[str, Any] = {
        "schema_version": "nanopub-preparation/v1",
        "status": "success",
        "preparation_budget_seconds": args.budget_seconds,
        "sources": [],
        "errors": [],
    }
    seen = set()
    for argument in args.source:
        source_id = argument.split("=", 1)[0]
        try:
            parsed_id, path = parse_source(argument)
            if parsed_id in seen:
                raise ValueError("Duplicate normalized source ID: {}".format(parsed_id))
            seen.add(parsed_id)
            remaining = started + args.budget_seconds - time.monotonic()
            if remaining < 1:
                raise RuntimeError("The cumulative preparation budget is exhausted; preserve partial output and continue with targeted fallback review.")
            record = prepare_one(parsed_id, path, output_dir, min(120.0, remaining))
            manifest["sources"].append(record)
            for page in record["blank_or_image_only_pages"]:
                manifest["errors"].append({
                    "code": "page_requires_visual_or_ocr_review",
                    "source_id": parsed_id,
                    "page": page,
                    "message": "No text layer was extracted on this page; inspect it visually or with OCR before claiming coverage."
                })
        except (OSError, UnicodeError, RuntimeError, ValueError) as exc:
            manifest["errors"].append({"code": "source_preparation_failed", "source_argument": source_id, "message": str(exc)})
        if manifest["errors"]:
            manifest["status"] = "partial"
        atomic_write_json(output_dir / "manifest.json", manifest)
    print(json.dumps({
        "status": manifest["status"],
        "sources_prepared": len(manifest["sources"]),
        "issues": len(manifest["errors"]),
        "manifest": str(output_dir / "manifest.json"),
    }, ensure_ascii=False))
    return 1 if any(item["code"] == "source_preparation_failed" for item in manifest["errors"]) else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", action="append", required=True, help="Original source as SOURCE_ID=PATH; repeat for multiple sources.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Dedicated work directory for extracted text, block indexes, and manifest.")
    parser.add_argument("--budget-seconds", type=float, default=480.0, help="Cumulative preparation budget; each PDF receives at most 120 seconds and the official case budget is 900 seconds.")
    parser.set_defaults(handler=run)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())

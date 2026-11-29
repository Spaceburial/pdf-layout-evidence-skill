#!/usr/bin/env python3
"""Render hash-bound, high-resolution crops for selected PDF evidence regions."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def union_bbox(boxes: list[list[float]]) -> list[float]:
    return [min(box[0] for box in boxes), min(box[1] for box in boxes),
            max(box[2] for box in boxes), max(box[3] for box in boxes)]


def find_region(document: dict[str, Any], selector: str) -> dict[str, Any] | None:
    for page in document.get("pages", []):
        for block in page.get("blocks", []):
            if block.get("id") == selector:
                return {"selector": selector, "kind": "block", "page": page["page"],
                        "page_width": page["width"], "page_height": page["height"],
                        "bbox": block["source"]["bbox"]}
    for table in document.get("table_candidates", []):
        if selector not in {table.get("id"), table.get("label")}:
            continue
        source = table.get("source", {})
        page_number = source.get("page")
        page = next((item for item in document.get("pages", []) if item.get("page") == page_number), None)
        if page is None:
            return None
        boxes = [source["bbox"]] + [row["line_bbox"] for row in table.get("rows", []) if row.get("line_bbox")]
        if not boxes:
            return None
        return {"selector": selector, "kind": "table", "page": page_number,
                "page_width": page["width"], "page_height": page["height"],
                "bbox": union_bbox(boxes), "table_id": table.get("id")}
    return None


def render_region(pdf: Path, executable: str, output_dir: Path, region: dict[str, Any],
                  dpi: int, padding: float, timeout: int, source_sha256: str) -> dict[str, Any]:
    scale = dpi / 72.0
    padded = [region["bbox"][0] - padding, region["bbox"][1] - padding,
              region["bbox"][2] + padding, region["bbox"][3] + padding]
    clipped = [max(0.0, padded[0]), max(0.0, padded[1]),
               min(region["page_width"], padded[2]), min(region["page_height"], padded[3])]
    left = max(0, math.floor(clipped[0] * scale))
    top = max(0, math.floor(clipped[1] * scale))
    right = min(math.ceil(region["page_width"] * scale), math.ceil(clipped[2] * scale))
    bottom = min(math.ceil(region["page_height"] * scale), math.ceil(clipped[3] * scale))
    width, height = max(1, right - left), max(1, bottom - top)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "-", region["selector"]).strip("-") or "region"
    prefix = output_dir / f"page-{region['page']:04d}-{safe_name}"
    image = prefix.with_suffix(".png")
    command = [executable, "-f", str(region["page"]), "-l", str(region["page"]),
               "-r", str(dpi), "-x", str(left), "-y", str(top), "-W", str(width), "-H", str(height),
               "-png", "-singlefile", str(pdf), str(prefix)]
    completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout, check=False)
    success = completed.returncode == 0 and image.is_file() and image.stat().st_size > 0
    return {**region, "status": "success" if success else "failed",
            "requested_bbox": region["bbox"], "render_bbox": clipped, "dpi": dpi, "padding_points": padding,
            "crop_pixels": {"x": left, "y": top, "width": width, "height": height},
            "path": str(image) if success else None, "source_sha256": source_sha256,
            "error": None if success else (completed.stderr.strip() or "pdftoppm did not create a nonempty PNG")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--document", type=Path, required=True)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--region", action="append", required=True,
                        help="Block ID, table ID or exact table label; repeat for multiple regions")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--padding", type=float, default=12.0, help="Padding in PDF points")
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args(argv)
    report_path = args.output_dir / "region_previews.json"
    try:
        if args.dpi < 72 or args.dpi > 600 or args.padding < 0:
            raise ValueError("dpi must be within 72..600 and padding must be nonnegative")
        document = json.loads(args.document.read_text(encoding="utf-8-sig"))
        if not args.pdf.is_file():
            raise ValueError(f"PDF is missing: {args.pdf}")
        source_sha256 = sha256_file(args.pdf)
        expected = document.get("source", {}).get("sha256")
        if expected != source_sha256:
            raise ValueError(f"PDF SHA-256 does not match document.json: expected {expected}, actual {source_sha256}")
        executable = shutil.which("pdftoppm")
        if not executable:
            raise RuntimeError("pdftoppm is unavailable")
        args.output_dir.mkdir(parents=True, exist_ok=True)
        records = []
        for selector in dict.fromkeys(args.region):
            region = find_region(document, selector)
            if region is None:
                records.append({"selector": selector, "status": "failed", "path": None,
                                "source_sha256": source_sha256, "error": "Region ID or exact label not found"})
                continue
            records.append(render_region(args.pdf, executable, args.output_dir, region, args.dpi,
                                         args.padding, args.timeout, source_sha256))
        successes = sum(record["status"] == "success" for record in records)
        status = "success" if successes == len(records) else ("partial" if successes else "failed")
        report = {"status": status, "source": document.get("source"), "coordinate_system": document.get("coordinate_system"),
                  "created_at": utc_now(), "regions": records,
                  "note": "Crops support visual verification; they do not establish transcription or structure correctness by themselves."}
        write_json(report_path, report)
        print(json.dumps({"status": status, "regions": len(records), "succeeded": successes,
                          "report": str(report_path)}, ensure_ascii=False))
        return 0 if status == "success" else 1
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        report = {"status": "failed", "created_at": utc_now(), "regions": [],
                  "uncertainty": [{"type": "region_render_failure", "message": str(error)}]}
        write_json(report_path, report)
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Layout-aware, evidence-linked PDF extraction using declared runtime tools."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import math
import re
import shutil
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = "1.0"
SECTION_WORDS = {
    "abstract", "introduction", "background", "methods", "method", "materials and methods",
    "results", "discussion", "conclusion", "conclusions", "references", "acknowledgments",
    "acknowledgements", "appendix", "supplementary information", "related work", "experiments",
    "experimental setup", "evaluation", "analysis", "limitations", "future work", "data availability",
    "摘要", "引言", "方法", "结果", "讨论", "结论", "参考文献", "致谢", "附录", "相关工作",
    "实验", "实验设置", "评估", "分析", "局限性",
}
CAPTION_RE = re.compile(r"^\s*(figure|fig\.?|table|图|表)\s*([A-Za-z]?\d+[A-Za-z]?|[IVX]+)\b", re.I)
EQUATION_LABEL_RE = re.compile(r"(?:\(([0-9]+(?:[.=-][0-9]+)*[A-Za-z]?)\)|\[([0-9]+(?:\.[0-9]+)*)\])\s*$")
SECTION_NUMBER_RE = re.compile(r"^\s*(\d+(?:\.\d+)*)(?:\)|\s+)\s*\S")
ROMAN_SECTION_RE = re.compile(r"^\s*([IVX]+)[.)]\s+\S")
CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def write_json(path: Path, value: Any) -> None:
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def descendants(element: ET.Element, name: str) -> Iterable[ET.Element]:
    return (node for node in element.iter() if local_name(node.tag) == name)


def as_float(element: ET.Element, name: str, default: float = 0.0) -> float:
    try:
        return float(element.attrib.get(name, default))
    except (TypeError, ValueError):
        return default


def bbox_of(element: ET.Element) -> list[float]:
    return [
        as_float(element, "xMin"), as_float(element, "yMin"),
        as_float(element, "xMax"), as_float(element, "yMax"),
    ]


def union_bbox(boxes: list[list[float]]) -> list[float]:
    if not boxes:
        return [0.0, 0.0, 0.0, 0.0]
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def join_words(words: list[dict[str, Any]]) -> str:
    result = ""
    for word in words:
        token = str(word.get("text", ""))
        if not token:
            continue
        if not result:
            result = token
            continue
        no_space = (
            (CJK_RE.search(result[-1]) and CJK_RE.search(token[0]))
            or token[0] in ",.;:!?，。；：！？、)]}％%"
            or result[-1] in "([{（【"
        )
        result += ("" if no_space else " ") + token
    return result


def normalized_edge_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"\d+", "<n>", text)
    return re.sub(r"\s+", " ", text).strip(" .-|—–_")


def parse_bbox_xhtml(path: Path) -> list[dict[str, Any]]:
    root = ET.parse(path).getroot()
    pages: list[dict[str, Any]] = []
    for page_index, page_node in enumerate(descendants(root, "page"), start=1):
        page: dict[str, Any] = {
            "page": page_index,
            "width": as_float(page_node, "width"),
            "height": as_float(page_node, "height"),
            "blocks": [],
            "native_block_order": [],
            "reading_order": [],
            "peripheral_blocks": [],
            "ocr": {"status": "not_requested"},
        }
        for native_index, block_node in enumerate(descendants(page_node, "block")):
            lines: list[dict[str, Any]] = []
            for line_node in descendants(block_node, "line"):
                words: list[dict[str, Any]] = []
                for word_node in descendants(line_node, "word"):
                    token = "".join(word_node.itertext()).strip()
                    if token:
                        words.append({"text": token, "bbox": bbox_of(word_node)})
                if words:
                    lines.append({
                        "bbox": bbox_of(line_node) if "xMin" in line_node.attrib else union_bbox([w["bbox"] for w in words]),
                        "text": join_words(words),
                        "words": words,
                    })
            if not lines:
                continue
            block_id = f"p{page_index:04d}-b{native_index + 1:04d}"
            box = bbox_of(block_node) if "xMin" in block_node.attrib else union_bbox([line["bbox"] for line in lines])
            block = {
                "id": block_id,
                "page": page_index,
                "bbox": box,
                "native_index": native_index,
                "kind": "body",
                "text": "\n".join(line["text"] for line in lines),
                "lines": lines,
                "source": {
                    "page": page_index,
                    "bbox": box,
                    "coordinate_system": "PDF points; origin at top-left; [x0,y0,x1,y1]",
                    "extraction": "pdftotext -bbox-layout",
                },
                "uncertainty": [],
            }
            page["blocks"].append(block)
            page["native_block_order"].append(block_id)
        pages.append(page)
    return pages


def mark_repeated_periphery(pages: list[dict[str, Any]]) -> None:
    occurrences: dict[str, list[tuple[dict[str, Any], str]]] = {}
    threshold = max(2, math.ceil(len(pages) * 0.45))
    for page in pages:
        width, height = page["width"], page["height"]
        for block in page["blocks"]:
            x0, y0, x1, y1 = block["bbox"]
            edge = None
            if y1 <= height * 0.12:
                edge = "header"
            elif y0 >= height * 0.88:
                edge = "footer"
            normalized = normalized_edge_text(block["text"])
            if edge and normalized:
                occurrences.setdefault(normalized, []).append((block, edge))
                compact = normalized.replace("<n>", "").strip()
                if not compact or re.fullmatch(r"(?:page|第|页|\W)+", compact):
                    block["kind"] = edge
                if (edge == "header" and y1 <= height * 0.055) or (edge == "footer" and y0 >= height * 0.945):
                    block["kind"] = edge
                    block["uncertainty"].append("Classified from the extreme page edge; verify if this is a title or footnote rather than running furniture.")
    for entries in occurrences.values():
        if len(entries) >= threshold:
            for block, edge in entries:
                block["kind"] = edge
    for page in pages:
        page["peripheral_blocks"] = [b["id"] for b in page["blocks"] if b["kind"] in {"header", "footer"}]


def is_spanning(block: dict[str, Any], width: float) -> bool:
    x0, _, x1, _ = block["bbox"]
    return (x1 - x0 >= width * 0.58) and x0 <= width * 0.43 and x1 >= width * 0.57


def vertical_gutter(blocks: list[dict[str, Any]], width: float) -> tuple[float, float] | None:
    intervals = sorted((b["bbox"][0], b["bbox"][2]) for b in blocks)
    if len(intervals) < 2:
        return None
    covered_to = intervals[0][1]
    gaps: list[tuple[float, float]] = []
    for start, end in intervals[1:]:
        if start > covered_to:
            gaps.append((covered_to, start))
        covered_to = max(covered_to, end)
    central = [gap for gap in gaps if gap[1] - gap[0] >= max(10.0, width * 0.018)
               and gap[0] >= width * 0.20 and gap[1] <= width * 0.80]
    if not central:
        return None
    return max(central, key=lambda gap: gap[1] - gap[0])


def order_band(blocks: list[dict[str, Any]], width: float) -> list[dict[str, Any]]:
    if len(blocks) < 2:
        return blocks[:]
    gutter = vertical_gutter(blocks, width)
    if gutter:
        middle = (gutter[0] + gutter[1]) / 2
        left = [b for b in blocks if (b["bbox"][0] + b["bbox"][2]) / 2 < middle]
        right = [b for b in blocks if (b["bbox"][0] + b["bbox"][2]) / 2 >= middle]
        if left and right and not any(b["bbox"][0] < gutter[1] and b["bbox"][2] > gutter[0] for b in blocks):
            return order_band(left, width) + order_band(right, width)
    return sorted(blocks, key=lambda b: (round(b["bbox"][1], 1), b["bbox"][0], b["native_index"]))


def merge_heading_parts(page: dict[str, Any]) -> None:
    """Join same-baseline section numbers and titles while retaining both native IDs."""
    candidates = [b for b in page["blocks"] if b["kind"] == "body"]
    for number in candidates:
        flat = re.sub(r"\s+", " ", number["text"]).strip()
        if not re.fullmatch(r"(?:\d+(?:\.\d+)*|[IVX]+)[.)]?", flat):
            continue
        if number["bbox"][1] < page["height"] * 0.09 or number["bbox"][1] > page["height"] * 0.80:
            continue
        center_y = (number["bbox"][1] + number["bbox"][3]) / 2
        titles = []
        for title in candidates:
            if title is number or title["kind"] != "body" or len(title["lines"]) > 2:
                continue
            title_text = re.sub(r"\s+", " ", title["text"]).strip()
            title_center = (title["bbox"][1] + title["bbox"][3]) / 2
            gap = title["bbox"][0] - number["bbox"][2]
            if (0 <= gap <= 36 and abs(title_center - center_y) <= 3.0
                    and 2 <= len(title_text) <= 160 and re.search(r"[A-Za-z\u3400-\u9fff]", title_text)
                    and not re.search(r"[.!?。！？]$", title_text)):
                titles.append(title)
        if not titles:
            continue
        title = min(titles, key=lambda b: b["bbox"][0])
        merged_title = re.sub(r"\s+", " ", title["text"]).strip()
        number["merged_from"] = [number["id"], title["id"]]
        number["text"] = f"{flat} {merged_title}"
        number["bbox"] = union_bbox([number["bbox"], title["bbox"]])
        number["source"]["bbox"] = number["bbox"]
        number["source"]["merged_native_block_ids"] = number["merged_from"]
        title["kind"] = "merged_part"
        title["merged_into"] = number["id"]


def order_page_blocks(page: dict[str, Any]) -> None:
    blocks = [b for b in page["blocks"] if b["kind"] not in {"header", "footer", "merged_part"}]
    width = page["width"]
    spanning = [b for b in blocks if is_spanning(b, width)]
    if not blocks:
        ordered: list[dict[str, Any]] = []
    elif not spanning or len(spanning) >= len(blocks) * 0.6:
        ordered = order_band(blocks, width)
    else:
        remaining = blocks[:]
        bands: list[list[dict[str, Any]]] = []
        for span in sorted(spanning, key=lambda b: (b["bbox"][1], b["bbox"][0])):
            before = [b for b in remaining if b is not span and b["bbox"][1] < span["bbox"][1] - 1]
            overlapping = [b for b in remaining if b is not span and b not in before
                           and b["bbox"][1] < span["bbox"][3] and b["bbox"][3] > span["bbox"][1]]
            if before:
                bands.append(before)
            bands.append(overlapping + [span])
            remaining = [b for b in remaining if b is not span and b not in before and b not in overlapping]
        if remaining:
            bands.append(remaining)
        ordered = []
        for band in bands:
            ordered.extend(order_band(band, width))
    for index, block in enumerate(ordered):
        block["reading_index"] = index
        if is_spanning(block, width):
            block["column"] = "spanning"
        elif (block["bbox"][0] + block["bbox"][2]) / 2 < width / 2:
            block["column"] = "left"
        else:
            block["column"] = "right"
    page["reading_order"] = [b["id"] for b in ordered]


def classify_blocks(page: dict[str, Any], in_references: bool = False) -> bool:
    by_id = {b["id"]: b for b in page["blocks"]}
    for block_id in page["reading_order"]:
        block = by_id[block_id]
        text = block["text"].strip()
        flat = re.sub(r"\s+", " ", text)
        lower = flat.lower().strip(" :.")
        line_count = len(block["lines"])
        numbered = SECTION_NUMBER_RE.match(flat)
        roman = ROMAN_SECTION_RE.match(flat)
        if (line_count <= 3 and len(flat) <= 180 and block["bbox"][1] < page["height"] * 0.80
                and (numbered or roman or lower in SECTION_WORDS)):
            block["kind"] = "heading"
            if numbered:
                block["section_level"] = numbered.group(1).count(".") + 1
            elif roman:
                block["section_level"] = 1
            else:
                block["section_level"] = 1
            in_references = lower in {"references", "参考文献"}
            continue
        caption = CAPTION_RE.match(flat)
        if caption:
            block["kind"] = "table_caption" if caption.group(1).lower().startswith(("table", "表")) else "figure_caption"
            block["label"] = f"{caption.group(1)} {caption.group(2)}"
            continue
        equation = EQUATION_LABEL_RE.search(flat)
        if equation and (len(flat) <= 500 or re.search(r"[=±×÷∑∫√≈≤≥→α-ωΑ-Ω]", flat)):
            block["kind"] = "equation_candidate"
            block["label"] = equation.group(1) or equation.group(2)
            block["uncertainty"].append("Text-layer equation candidate; verify every symbol and subscript against the page image.")
            continue
        y0 = block["bbox"][1]
        if y0 >= page["height"] * 0.75 and re.match(r"^\s*(?:\d{1,2}|[*†‡§])\s+\S", flat) and len(flat) < 500:
            block["kind"] = "footnote_candidate"
        elif in_references:
            block["kind"] = "reference"
    return in_references


def mark_front_matter(pages: list[dict[str, Any]]) -> dict[str, Any]:
    if not pages:
        return {"title_block_id": None, "other_block_ids": []}
    page = pages[0]
    by_id = {b["id"]: b for b in page["blocks"]}
    ordered = [by_id[block_id] for block_id in page["reading_order"]]
    candidates = []
    for block in ordered:
        flat = re.sub(r"\s+", " ", block["text"]).strip()
        if block["kind"] == "heading" and flat.lower().strip(" :.") == "abstract":
            break
        if block["kind"] == "body" and len(flat) >= 8 and block["bbox"][1] < page["height"] * 0.30:
            candidates.append(block)
    if not candidates:
        return {"title_block_id": None, "other_block_ids": []}
    title = min(candidates, key=lambda b: (b["bbox"][1], - (b["bbox"][2] - b["bbox"][0])))
    title["kind"] = "title_candidate"
    title["uncertainty"].append("Front-matter role inferred from position; verify title, authors and affiliations visually.")
    others = []
    for block in candidates:
        if block is not title:
            block["kind"] = "front_matter_candidate"
            block["uncertainty"].append("May contain authors, affiliations or correspondence; roles are not inferred from order alone.")
            others.append(block["id"])
    return {"title_block_id": title["id"], "other_block_ids": others}


def mark_figure_regions(page: dict[str, Any]) -> None:
    by_id = {b["id"]: b for b in page["blocks"]}
    ordered = [by_id[block_id] for block_id in page["reading_order"]]
    for position, caption in enumerate(ordered):
        if caption["kind"] != "figure_caption":
            continue
        region = []
        for block in reversed(ordered[:position]):
            if block["bbox"][3] > caption["bbox"][1] + 2:
                continue
            if block["kind"] in {"heading", "table_caption", "figure_caption", "equation_candidate"}:
                break
            if block["kind"] != "body":
                continue
            if caption.get("column") != "spanning" and block.get("column") != caption.get("column"):
                continue
            if len(block["text"]) > 450:
                break
            if caption["bbox"][1] - block["bbox"][3] > page["height"] * 0.40:
                break
            region.append(block)
        if len(region) >= 2:
            for block in region:
                block["kind"] = "figure_text"
                block["figure_caption_id"] = caption["id"]
                block["uncertainty"].append("Text lies in the region immediately before a figure caption; verify that it is part of the graphic.")


def line_cells(line: dict[str, Any]) -> list[dict[str, Any]]:
    words = sorted(line["words"], key=lambda w: w["bbox"][0])
    if len(words) < 2:
        return []
    positive_gaps = [words[i]["bbox"][0] - words[i - 1]["bbox"][2] for i in range(1, len(words))]
    ordinary = sorted(gap for gap in positive_gaps if gap >= 0)
    median = ordinary[len(ordinary) // 2] if ordinary else 0.0
    threshold = max(12.0, min(30.0, median * 2.8))
    groups: list[list[dict[str, Any]]] = [[words[0]]]
    for index in range(1, len(words)):
        gap = words[index]["bbox"][0] - words[index - 1]["bbox"][2]
        if gap >= threshold:
            groups.append([])
        groups[-1].append(words[index])
    if len(groups) < 2:
        return []
    return [{"text": join_words(group), "bbox": union_bbox([w["bbox"] for w in group])} for group in groups]


def geometric_table_rows(page: dict[str, Any], caption: dict[str, Any], direction: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Reconstruct row candidates across cell-shaped blocks on either side of a caption."""
    by_id = {b["id"]: b for b in page["blocks"]}
    ordered = [by_id[block_id] for block_id in page["reading_order"]]
    position = ordered.index(caption)
    candidates = list(reversed(ordered[:position])) if direction == "before" else ordered[position + 1:]
    selected: list[dict[str, Any]] = []
    for block in candidates:
        if direction == "before" and block["bbox"][3] > caption["bbox"][1] + 2:
            continue
        if direction == "after" and block["bbox"][1] < caption["bbox"][3] - 2:
            continue
        if block["kind"] in {"heading", "table_caption", "figure_caption", "figure_text", "footnote_candidate"}:
            break
        if block["kind"] not in {"body", "reference"}:
            continue
        if caption.get("column") != "spanning" and block.get("column") != caption.get("column"):
            continue
        distance = caption["bbox"][1] - block["bbox"][3] if direction == "before" else block["bbox"][1] - caption["bbox"][3]
        if distance > page["height"] * 0.40:
            break
        if len(block["text"]) > 450:
            break
        selected.append(block)
    line_items = []
    for block in selected:
        for line in block["lines"]:
            center = (line["bbox"][1] + line["bbox"][3]) / 2
            line_items.append((center, block["id"], line))
    line_items.sort(key=lambda item: item[0])
    heights = sorted(line["bbox"][3] - line["bbox"][1] for _, _, line in line_items)
    tolerance = max(2.0, (heights[len(heights) // 2] if heights else 4.0) * 0.60)
    groups: list[dict[str, Any]] = []
    for center, block_id, line in line_items:
        if not groups or abs(center - groups[-1]["center"]) > tolerance:
            groups.append({"center": center, "lines": [], "block_ids": []})
        group = groups[-1]
        group["lines"].append(line)
        group["block_ids"].append(block_id)
        count = len(group["lines"])
        group["center"] = ((group["center"] * (count - 1)) + center) / count
    provisional_rows: list[dict[str, Any]] = []
    for group in groups:
        segments: list[dict[str, Any]] = []
        for line in sorted(group["lines"], key=lambda item: item["bbox"][0]):
            if segments:
                gap = line["bbox"][0] - segments[-1]["bbox"][2]
            else:
                gap = float("inf")
            if segments and gap < 6.0:
                segments[-1]["words"].extend(line["words"])
                segments[-1]["bbox"] = union_bbox([segments[-1]["bbox"], line["bbox"]])
                segments[-1]["words"].sort(key=lambda w: w["bbox"][0])
            else:
                segments.append({"words": list(line["words"]), "bbox": line["bbox"]})
        cells: list[dict[str, Any]] = []
        for segment in segments:
            split = line_cells(segment)
            if split:
                cells.extend(split)
            else:
                cells.append({"text": join_words(segment["words"]), "bbox": segment["bbox"]})
        if not cells:
            continue
        ids = list(dict.fromkeys(group["block_ids"]))
        provisional_rows.append({"block_ids": ids, "page": page["page"],
                                 "line_bbox": union_bbox([line["bbox"] for line in group["lines"]]),
                                 "cells": cells,
                                 "row_kind": "multi_cell_candidate" if len(cells) >= 2 else "single_cell_uncertain"})
    multi_cell_positions = [index for index, row in enumerate(provisional_rows) if len(row["cells"]) >= 2]
    if len(multi_cell_positions) < 2:
        return [], []
    first, last = multi_cell_positions[0], multi_cell_positions[-1]
    rows = [row for index, row in enumerate(provisional_rows)
            if first <= index <= last and (len(row["cells"]) >= 2 or first < index < last)]
    row_block_ids = list(dict.fromkeys(block_id for row in rows for block_id in row["block_ids"]))
    return rows, row_block_ids


def build_indexes(pages: list[dict[str, Any]]) -> dict[str, Any]:
    sections: list[dict[str, Any]] = []
    captions: list[dict[str, Any]] = []
    equations: list[dict[str, Any]] = []
    tables: list[dict[str, Any]] = []
    active_sections: list[dict[str, Any]] = []
    table_by_label: dict[str, dict[str, Any]] = {}
    for page in pages:
        by_id = {b["id"]: b for b in page["blocks"]}
        ordered = [by_id[block_id] for block_id in page["reading_order"]]
        for position, block in enumerate(ordered):
            kind = block["kind"]
            if kind == "heading":
                level = block.get("section_level", 1)
                while active_sections and active_sections[-1]["level"] >= level:
                    active_sections.pop()
                section = {
                    "id": f"section-{len(sections) + 1:04d}", "title": re.sub(r"\s+", " ", block["text"]),
                    "level": level, "heading_block_id": block["id"], "content_block_ids": [],
                    "source": block["source"],
                }
                sections.append(section)
                active_sections.append(section)
            elif active_sections and kind in {"body", "reference", "footnote_candidate"}:
                active_sections[-1]["content_block_ids"].append(block["id"])
            if kind in {"figure_caption", "table_caption"}:
                captions.append({"block_id": block["id"], "kind": kind, "label": block.get("label"),
                                 "text": block["text"], "source": block["source"]})
            if kind == "equation_candidate":
                equations.append({"block_id": block["id"], "label": block.get("label"),
                                  "raw_text": block["text"], "source": block["source"],
                                  "uncertainty": block["uncertainty"]})
            if kind == "table_caption":
                before_rows, before_ids = geometric_table_rows(page, block, "before")
                after_rows, after_ids = geometric_table_rows(page, block, "after")
                if len(before_rows) >= len(after_rows):
                    rows, row_block_ids, caption_position = before_rows, before_ids, "below_table"
                else:
                    rows, row_block_ids, caption_position = after_rows, after_ids, "above_table"
                if len(rows) >= 2:
                    for source_id in row_block_ids:
                        source_block = by_id[source_id]
                        if source_block["kind"] == "body":
                            source_block["kind"] = "table_text"
                            source_block["table_caption_id"] = block["id"]
                    label = block.get("label") or f"table-{len(tables) + 1}"
                    continued = bool(re.search(r"continued|续表", block["text"], re.I))
                    table = {
                        "id": f"table-{len(tables) + 1:04d}", "label": label,
                        "caption_block_id": block["id"], "source": block["source"],
                        "caption_position": caption_position,
                        "continued": continued, "continues_table_id": None,
                        "rows": rows, "row_block_ids": row_block_ids,
                        "structure_status": "candidate",
                        "uncertainty": [
                            "Rows are inferred from horizontal gaps after grouping same-baseline text across adjacent blocks.",
                            "Interior single-cell rows are retained as single_cell_uncertain; rows outside the first/last multi-cell interval, merged cells, multi-level headers, alignment and true colspans require visual verification.",
                        ],
                    }
                    key = re.sub(r"\s+", " ", str(label).lower())
                    if continued and key in table_by_label:
                        table["continues_table_id"] = table_by_label[key]["id"]
                    table_by_label[key] = table
                    tables.append(table)
    figures = [{"caption_block_id": caption["block_id"], "label": caption["label"],
                "text": caption["text"], "source": caption["source"],
                "content_block_ids": [b["id"] for page in pages for b in page["blocks"]
                                      if b.get("figure_caption_id") == caption["block_id"]]}
               for caption in captions if caption["kind"] == "figure_caption"]
    return {"sections": sections, "captions": captions, "figures": figures,
            "equation_candidates": equations, "table_candidates": tables}


def run_command(command: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, check=False)


def tool_version(command: str, args: list[str]) -> str:
    executable = shutil.which(command)
    if not executable:
        return "unavailable"
    try:
        completed = run_command([executable, *args], 20)
        return (completed.stdout + completed.stderr).strip().splitlines()[0]
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return "unknown"


def parse_page_selection(specification: str, page_count: int) -> list[int]:
    selected: set[int] = set()
    if not specification:
        return []
    for item in specification.split(","):
        item = item.strip()
        if not item:
            continue
        if "-" in item:
            start_text, end_text = item.split("-", 1)
            start, end = int(start_text), int(end_text)
            selected.update(range(start, end + 1))
        else:
            selected.add(int(item))
    invalid = [page for page in selected if page < 1 or page > page_count]
    if invalid:
        raise ValueError(f"Requested pages outside 1..{page_count}: {invalid}")
    return sorted(selected)


def ocr_page(pdf: Path, page: dict[str, Any], work_dir: Path, language: str, dpi: int,
             timeout: int) -> list[dict[str, Any]]:
    number = page["page"]
    tesseract = shutil.which("tesseract")
    pdftoppm = shutil.which("pdftoppm")
    if not tesseract or not pdftoppm:
        page["ocr"] = {"status": "unavailable", "reason": "tesseract and pdftoppm are required for automatic OCR"}
        return []
    work_dir.mkdir(parents=True, exist_ok=True)
    prefix = work_dir / f"page-{number:04d}"
    rendered = run_command([pdftoppm, "-f", str(number), "-l", str(number), "-r", str(dpi),
                            "-png", "-singlefile", str(pdf), str(prefix)], timeout)
    image = prefix.with_suffix(".png")
    if rendered.returncode != 0 or not image.exists():
        page["ocr"] = {"status": "failed", "reason": rendered.stderr.strip() or "page rendering failed"}
        return []
    recognized = run_command([tesseract, str(image), "stdout", "-l", language, "tsv"], timeout)
    if recognized.returncode != 0:
        page["ocr"] = {"status": "failed", "reason": recognized.stderr.strip() or "tesseract failed"}
        return []
    grouped: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    confidences: list[float] = []
    for row in csv.DictReader(io.StringIO(recognized.stdout), delimiter="\t"):
        token = (row.get("text") or "").strip()
        if not token:
            continue
        try:
            confidence = float(row.get("conf", "-1"))
            scale = 72.0 / dpi
            word = {
                "text": token,
                "bbox": [float(row["left"]) * scale, float(row["top"]) * scale,
                         (float(row["left"]) + float(row["width"])) * scale,
                         (float(row["top"]) + float(row["height"])) * scale],
                "ocr_confidence": confidence,
            }
        except (KeyError, TypeError, ValueError):
            continue
        key = (row.get("block_num", "0"), row.get("par_num", "0"), row.get("line_num", "0"), row.get("page_num", "1"))
        grouped.setdefault(key, []).append(word)
        if confidence >= 0:
            confidences.append(confidence)
    lines_by_paragraph: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for (block_num, par_num, _, _), words in grouped.items():
        words.sort(key=lambda w: (w["bbox"][1], w["bbox"][0]))
        line = {"bbox": union_bbox([w["bbox"] for w in words]), "text": join_words(words), "words": words}
        lines_by_paragraph.setdefault((block_num, par_num), []).append(line)
    blocks: list[dict[str, Any]] = []
    for index, lines in enumerate(lines_by_paragraph.values(), start=1):
        lines.sort(key=lambda line: (line["bbox"][1], line["bbox"][0]))
        box = union_bbox([line["bbox"] for line in lines])
        block_id = f"p{number:04d}-ocr{index:04d}"
        blocks.append({
            "id": block_id, "page": number, "bbox": box, "native_index": len(page["blocks"]) + index - 1,
            "kind": "body", "text": "\n".join(line["text"] for line in lines), "lines": lines,
            "source": {"page": number, "bbox": box,
                       "coordinate_system": "PDF points; origin at top-left; [x0,y0,x1,y1]",
                       "extraction": f"tesseract TSV OCR at {dpi} dpi"},
            "uncertainty": ["OCR text is not verbatim until checked against the page image."],
        })
    mean = sum(confidences) / len(confidences) if confidences else None
    page["ocr"] = {
        "status": "success" if blocks else "empty", "language": language, "dpi": dpi,
        "mean_word_confidence": mean,
        "low_confidence_words": sum(1 for value in confidences if 0 <= value < 70),
    }
    return blocks


def render_pages(pdf: Path, pages: list[int], output_dir: Path, dpi: int, timeout: int) -> list[dict[str, Any]]:
    executable = shutil.which("pdftoppm")
    if not executable or not pages:
        return [{"page": page, "status": "unavailable" if not executable else "not_requested"} for page in pages]
    preview_dir = output_dir / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for page in pages:
        prefix = preview_dir / f"page-{page:04d}"
        completed = run_command([executable, "-f", str(page), "-l", str(page), "-r", str(dpi),
                                 "-png", "-singlefile", str(pdf), str(prefix)], timeout)
        target = prefix.with_suffix(".png")
        records.append({"page": page, "status": "success" if completed.returncode == 0 and target.exists() else "failed",
                        "path": str(target) if target.exists() else None,
                        "error": completed.stderr.strip() if completed.returncode != 0 else None})
    return records


def token_coverage(pages: list[dict[str, Any]], plain_text: str) -> dict[str, Any]:
    bbox_tokens = Counter(word["text"] for page in pages for block in page["blocks"]
                          if not str(block["id"]).startswith(f"p{page['page']:04d}-ocr")
                          for line in block["lines"] for word in line["words"])
    plain_tokens = Counter(plain_text.split())
    matched = sum((bbox_tokens & plain_tokens).values())
    plain_total = sum(plain_tokens.values())
    return {
        "definition": "Multiset agreement between bbox-layout words and pdftotext plain output; this is internal extractor consistency, not visual transcription accuracy.",
        "bbox_word_count": sum(bbox_tokens.values()), "plain_word_count": plain_total,
        "matched_word_count": matched, "agreement": matched / plain_total if plain_total else None,
    }


def markdown_document(document: dict[str, Any]) -> str:
    lines = ["# Layout-aware PDF extraction", "",
             f"- Status: `{document['status']}`", f"- Source file: `{document['source']['file_name']}`",
             f"- Source SHA-256: `{document['source']['sha256']}`", "",
             "Coordinates are PDF points from the top-left: `[x0, y0, x1, y1]`. Candidate structures require visual verification.", ""]
    for page in document["pages"]:
        lines.extend([f"## Page {page['page']}", "", f"Page size: {page['width']} × {page['height']} pt; native words: {page['native_word_count']}.", ""])
        by_id = {block["id"]: block for block in page["blocks"]}
        for block_id in page["reading_order"]:
            block = by_id[block_id]
            box = ", ".join(f"{value:.2f}" for value in block["bbox"])
            lines.extend([f"### {block_id} · {block['kind']}", "",
                          f"Source: page {page['page']}; bbox `[{box}]`; extraction: `{block['source']['extraction']}`.", "",
                          block["text"], ""])
            for note in block["uncertainty"]:
                lines.extend([f"> Uncertainty: {note}", ""])
        for block_id in page["peripheral_blocks"]:
            block = by_id[block_id]
            lines.extend([f"### {block_id} · {block['kind']} (kept outside body order)", "", block["text"], ""])
    if document["table_candidates"]:
        lines.extend(["## Table candidates", ""])
        for table in document["table_candidates"]:
            lines.extend([f"### {table['id']} · {table['label']}", "", f"Caption source: `{table['caption_block_id']}`; status: `{table['structure_status']}`.", ""])
            for row in table["rows"]:
                lines.append("| " + " | ".join(cell["text"].replace("|", "\\|") for cell in row["cells"]) + " |")
            lines.append("")
            for note in table["uncertainty"]:
                lines.extend([f"> Uncertainty: {note}", ""])
    return "\n".join(lines).rstrip() + "\n"


def parse_pdf(args: argparse.Namespace) -> dict[str, Any]:
    pdf = args.pdf.resolve()
    if not pdf.is_file() or pdf.stat().st_size == 0:
        raise ValueError(f"PDF is missing or empty: {pdf}")
    pdftotext = shutil.which("pdftotext")
    if not pdftotext:
        raise RuntimeError("pdftotext is unavailable; use the declared PDF text tool or install Poppler before retrying")
    args.work_dir.mkdir(parents=True, exist_ok=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    bbox_path = args.work_dir / "bbox.xhtml"
    plain_path = args.work_dir / "plain.txt"
    command = [pdftotext, "-q", "-bbox-layout", "-enc", "UTF-8", str(pdf), str(bbox_path)]
    completed = run_command(command, args.timeout)
    if completed.returncode != 0 or not bbox_path.exists():
        raise RuntimeError(f"pdftotext bbox extraction failed: {completed.stderr.strip() or 'no XHTML output'}")
    plain = run_command([pdftotext, "-q", "-enc", "UTF-8", str(pdf), str(plain_path)], args.timeout)
    if plain.returncode != 0:
        raise RuntimeError(f"pdftotext plain extraction failed: {plain.stderr.strip()}")
    pages = parse_bbox_xhtml(bbox_path)
    if not pages:
        raise RuntimeError("No PDF pages were parsed")
    source_sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    uncertainties: list[dict[str, Any]] = []
    for page in pages:
        page["native_word_count"] = sum(len(line["words"]) for block in page["blocks"] for line in block["lines"])
        if args.ocr != "off" and page["native_word_count"] == 0:
            ocr_blocks = ocr_page(pdf, page, args.work_dir / "ocr", args.ocr_language, args.ocr_dpi, args.timeout)
            page["blocks"].extend(ocr_blocks)
            if page["ocr"]["status"] != "success":
                uncertainties.append({"page": page["page"], "type": "missing_text_layer",
                                      "message": "No native words; automatic OCR did not produce a usable text layer."})
        elif page["native_word_count"] < 20:
            uncertainties.append({"page": page["page"], "type": "low_text",
                                  "message": "Fewer than 20 native words; inspect for mixed text/scan content and render this page."})
        mark_repeated_periphery([page]) if len(pages) == 1 else None
    mark_repeated_periphery(pages) if len(pages) > 1 else None
    in_references = False
    for page in pages:
        merge_heading_parts(page)
        order_page_blocks(page)
        in_references = classify_blocks(page, in_references)
        mark_figure_regions(page)
    front_matter = mark_front_matter(pages)
    plain_text = plain_path.read_text(encoding="utf-8", errors="replace")
    coverage = token_coverage(pages, plain_text)
    replacement_count = sum(block["text"].count("\ufffd") for page in pages for block in page["blocks"])
    agreement = coverage.get("agreement")
    if agreement is not None and agreement < 0.98:
        uncertainties.append({"type": "extractor_disagreement", "agreement": agreement,
                              "message": "BBox and plain pdftotext word multisets disagree by more than 2%; inspect split glyphs and use page renders before claiming verbatim text."})
    if replacement_count:
        uncertainties.append({"type": "encoding", "count": replacement_count,
                              "message": "Replacement characters are present; affected glyphs need font/render inspection."})
    document: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "status": "partial" if uncertainties else "success",
        "source": {"file_name": pdf.name, "sha256": source_sha, "bytes": pdf.stat().st_size},
        "created_at": utc_now(),
        "tools": {"pdftotext": tool_version("pdftotext", ["-v"]),
                  "pdftoppm": tool_version("pdftoppm", ["-v"]),
                  "tesseract": tool_version("tesseract", ["--version"])},
        "coordinate_system": "PDF points; origin at top-left; [x0,y0,x1,y1]",
        "pages": pages,
        "front_matter": front_matter,
        "uncertainty": uncertainties,
        "audit": {"internal_token_coverage": coverage, "replacement_character_count": replacement_count,
                  "native_order_retained": True,
                  "ordering_note": "Reading order is a deterministic layout hypothesis; compare native_block_order and render ambiguous pages."},
        "changes": [{"at": utc_now(), "action": "initial_extraction",
                     "details": "Created structured blocks, evidence coordinates, layout indexes and audit."}],
        "previews": [],
    }
    document.update(build_indexes(pages))
    selected = parse_page_selection(args.render_pages, len(pages))
    low_text = sorted({note["page"] for note in uncertainties if "page" in note})
    selected = sorted(set(selected).union(low_text))
    document["previews"] = render_pages(pdf, selected, args.output_dir, args.render_dpi, args.timeout)
    return document


def failure_document(pdf: Path, error: Exception) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION, "status": "failed",
        "source": {"file_name": pdf.name, "sha256": None, "bytes": None},
        "created_at": utc_now(), "tools": {}, "coordinate_system": None, "pages": [],
        "front_matter": {"title_block_id": None, "other_block_ids": []},
        "sections": [], "captions": [], "figures": [], "equation_candidates": [], "table_candidates": [],
        "uncertainty": [{"type": "execution_failure", "message": str(error)}],
        "audit": {}, "changes": [{"at": utc_now(), "action": "extraction_failed", "details": str(error)}],
        "previews": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--ocr", choices=["auto", "off"], default="auto")
    parser.add_argument("--ocr-language", default="eng", help="Installed Tesseract language expression, e.g. eng or chi_sim+eng")
    parser.add_argument("--ocr-dpi", type=int, default=300)
    parser.add_argument("--render-pages", default="", help="Comma-separated pages/ranges, e.g. 1,3-5; low-text pages are added automatically")
    parser.add_argument("--render-dpi", type=int, default=180)
    parser.add_argument("--timeout", type=int, default=120, help="Timeout in seconds for each external tool call")
    args = parser.parse_args(argv)
    try:
        document = parse_pdf(args)
        write_json(args.output_dir / "document.json", document)
        write_text(args.output_dir / "document.md", markdown_document(document))
        write_json(args.output_dir / "extraction_audit.json", {
            "status": document["status"], "source": document["source"], "tools": document["tools"],
            "page_count": len(document["pages"]), "audit": document["audit"],
            "uncertainty": document["uncertainty"], "previews": document["previews"],
            "counts": {"blocks": sum(len(page["blocks"]) for page in document["pages"]),
                       "sections": len(document["sections"]), "captions": len(document["captions"]),
                       "equation_candidates": len(document["equation_candidates"]),
                       "table_candidates": len(document["table_candidates"])},
        })
        print(json.dumps({"status": document["status"], "pages": len(document["pages"]),
                          "document": str(args.output_dir / "document.json")}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError, ET.ParseError, subprocess.TimeoutExpired) as error:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        document = failure_document(args.pdf, error)
        write_json(args.output_dir / "document.json", document)
        write_text(args.output_dir / "document.md", f"# PDF extraction failed\n\n{html.escape(str(error))}\n")
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

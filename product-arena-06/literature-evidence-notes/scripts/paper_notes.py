#!/usr/bin/env python3
"""Index papers, render structured notes, and audit evidence backlinks."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

ANCHOR_PATTERN = r"[A-Za-z][A-Za-z0-9_.-]*#p\d{4,}-b\d{3,}"
ANCHOR_RE = re.compile(rf"(?<![A-Za-z0-9_.-])({ANCHOR_PATTERN})(?![A-Za-z0-9_.-])")
ANCHOR_FULL = re.compile(rf"^{ANCHOR_PATTERN}$")
STATUSES = {"success", "partial", "not_determinable", "refused", "failed"}
NOTE_STATUSES = {"reported", "inferred", "not_reported", "uncertain"}
COVERAGE = {"summarized", "task_excluded", "not_relevant", "unresolved"}
KNOWLEDGE_TYPES = {"concept", "method", "condition", "finding", "conclusion", "limitation", "conflict"}
TYPE_MAP = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "number": (int, float),
    "integer": int,
}
DEFAULT_TYPES = {
    "paper_card": {"object"},
    "section_notes": {"array"},
    "knowledge_points": {"array"},
    "notes_markdown": {"string"},
    "notes_path": {"string"},
    "source_index": {"string", "null"},
    "sources": {"array"},
    "status": {"string"},
    "status_reason": {"string"},
    "uncertainties": {"array"},
    "change_records": {"array"},
}
CARD_FIELDS = (
    ("research_question", "研究问题"),
    ("research_gap", "研究缺口"),
    ("data_and_materials", "数据与材料"),
    ("methods_and_conditions", "方法与条件"),
    ("main_findings", "主要发现"),
    ("conclusions", "结论"),
    ("author_limitations", "作者明确限制"),
    ("inferred_limitations", "笔记推断限制"),
    ("reproducibility", "复现资源与条件"),
)
CORE_CARD_FIELDS = (
    "research_question", "data_and_materials", "methods_and_conditions",
    "main_findings", "conclusions", "author_limitations",
)


def normalized(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    temporary.replace(path)


def atomic_json(path, value):
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load_json(path):
    with path.open("r", encoding="utf-8-sig") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def split_large_block(group, maximum=1200):
    """Split (line_number, text) tuples without inferring semantic labels."""
    if sum(len(line) + 1 for _, line in group) <= maximum:
        return [group]
    groups, current, size = [], [], 0
    for item in group:
        extra = len(item[1]) + 1
        if current and size + extra > maximum:
            groups.append(current)
            current, size = [], 0
        current.append(item)
        size += extra
    if current:
        groups.append(current)
    return groups


def page_blocks(text, source_id, page_number, is_pdf):
    blocks, groups, current = [], [], []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if line.strip():
            current.append((line_number, line.rstrip()))
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    block_number = 0
    for group in groups:
        for part in split_large_block(group):
            block_number += 1
            block_text = "\n".join(line for _, line in part)
            blocks.append(
                {
                    "block_id": f"{source_id}#p{page_number:04d}-b{block_number:03d}",
                    "source_id": source_id,
                    "pdf_page": page_number if is_pdf else None,
                    "text_segment": page_number,
                    "line_start": part[0][0],
                    "line_end": part[-1][0],
                    "text": block_text,
                    "text_sha256": hashlib.sha256(block_text.encode("utf-8")).hexdigest(),
                }
            )
    return blocks


def extract_pdf(input_path, text_path, layout, executable, timeout):
    program = executable or shutil.which("pdftotext")
    if not program:
        raise RuntimeError("pdftotext was not found; use the runtime PDF reader/OCR fallback")
    text_path.parent.mkdir(parents=True, exist_ok=True)
    command = [program, "-enc", "UTF-8"]
    if layout:
        command.append("-layout")
    command.extend([str(input_path), str(text_path)])
    try:
        completed = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", timeout=timeout
        )
        version_result = subprocess.run(
            [program, "-v"], capture_output=True, text=True, encoding="utf-8", timeout=10
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"pdftotext exceeded the timeout; use the PDF/OCR fallback: {error}") from error
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        raise RuntimeError(f"pdftotext failed with exit {completed.returncode}: {detail}")
    version = (version_result.stderr or version_result.stdout).strip().splitlines()
    return {
        "tool": "pdftotext",
        "version": version[0] if version else "unknown",
        "arguments": ["-enc", "UTF-8"] + (["-layout"] if layout else []),
        "text_sha256": sha256_file(text_path),
    }


def create_index(args):
    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()
    if not input_path.is_file():
        raise RuntimeError(f"input material does not exist or is not a file: {input_path}")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", args.source_id):
        raise RuntimeError("source-id must start with a letter and contain only letters, digits, _, . or -")
    if args.timeout <= 0:
        raise RuntimeError("timeout must be positive")
    is_pdf = input_path.suffix.lower() == ".pdf"
    if is_pdf:
        text_path = output_path.parent / f"{args.source_id}-extracted.txt"
        extraction = extract_pdf(input_path, text_path, args.layout, args.pdftotext, args.timeout)
        text = text_path.read_text(encoding="utf-8-sig")
    else:
        text_path = input_path
        text = text_path.read_text(encoding="utf-8-sig")
        extraction = {
            "tool": "provided-text",
            "version": None,
            "arguments": [],
            "text_sha256": sha256_file(text_path),
        }
    pages = text.split("\f")
    if len(pages) > 1 and not pages[-1].strip():
        pages.pop()
    if not pages:
        pages = [""]
    blocks, empty_pages = [], []
    for page_number, page_text in enumerate(pages, start=1):
        if not page_text.strip():
            empty_pages.append(page_number)
        blocks.extend(page_blocks(page_text, args.source_id, page_number, is_pdf))
    warnings = []
    if empty_pages:
        warnings.append(
            "No text was extracted for physical pages/segments: "
            + ", ".join(map(str, empty_pages))
            + "; inspect them visually or with OCR before claiming coverage."
        )
    if not is_pdf and len(pages) == 1 and "\f" not in text:
        warnings.append("The plain-text input has no page breaks; p0001 is a text segment, not a verified PDF page.")
    if not blocks:
        warnings.append("No source blocks were extracted; scientific summarization cannot be complete.")
    provenance = {
        "source_id": args.source_id,
        "source_name": input_path.name,
        "source_path": str(input_path),
        "source_sha256": sha256_file(input_path),
        "is_pdf": is_pdf,
        "page_count": len(pages),
        "page_semantics": "physical_pdf" if is_pdf else "form_feed_or_text_segment",
        "extraction": extraction,
        "block_count": len(blocks),
        "warnings": warnings,
    }
    index = {"schema_version": "paper-source-index/v1", **provenance, "documents": [provenance], "block_count": len(blocks), "blocks": blocks, "warnings": warnings}
    atomic_json(output_path, index)
    print(json.dumps({"status": "success" if blocks else "partial", "output": str(output_path), "pages_or_segments": len(pages), "blocks": len(blocks), "warnings": warnings}, ensure_ascii=False))
    return 0 if blocks else 1


def merge_indexes(args):
    documents, blocks, warnings = [], [], []
    source_ids, block_ids = set(), set()
    for name in args.inputs:
        index = load_json(Path(name))
        if index.get("schema_version") != "paper-source-index/v1":
            raise RuntimeError(f"unsupported source index schema: {name}")
        source_id = index.get("source_id")
        if not isinstance(source_id, str) or not source_id:
            raise RuntimeError(f"merge input lacks one source_id; merge indexes individually before merging: {name}")
        if source_id in source_ids:
            raise RuntimeError(f"duplicate source_id: {source_id}")
        source_ids.add(source_id)
        raw_blocks = index.get("blocks", [])
        raw_warnings = index.get("warnings", [])
        if not isinstance(raw_blocks, list):
            raise RuntimeError(f"blocks must be an array in merge input: {name}")
        if not isinstance(raw_warnings, list) or not all(isinstance(item, str) for item in raw_warnings):
            raise RuntimeError(f"warnings must be an array of strings in merge input: {name}")
        documents.append({key: value for key, value in index.items() if key not in {"blocks", "block_count", "warnings", "documents", "schema_version"}} | {"block_count": len(raw_blocks), "warnings": raw_warnings})
        for position, block in enumerate(raw_blocks, start=1):
            if not isinstance(block, dict):
                raise RuntimeError(f"block {position} is not an object in merge input: {name}")
            block_id = block.get("block_id")
            if not isinstance(block_id, str) or not ANCHOR_FULL.fullmatch(block_id):
                raise RuntimeError(f"invalid block_id in {name}: {block_id}")
            if block_id in block_ids:
                raise RuntimeError(f"duplicate block_id: {block_id}")
            block_ids.add(block_id)
            blocks.append(block)
        warnings.extend(f"{source_id}: {warning}" for warning in raw_warnings)
    if not documents:
        raise RuntimeError("merge-index needs at least one input")
    merged = {
        "schema_version": "paper-source-index/v1",
        "source_id": None,
        "page_semantics": "multiple_documents",
        "documents": documents,
        "block_count": len(blocks),
        "blocks": blocks,
        "warnings": warnings,
    }
    atomic_json(Path(args.output), merged)
    print(json.dumps({"status": "success", "output": str(Path(args.output).resolve()), "documents": len(documents), "blocks": len(blocks)}, ensure_ascii=False))
    return 0


class Audit:
    def __init__(self):
        self.errors, self.warnings, self.checks = [], [], 0

    def require(self, condition, message):
        self.checks += 1
        if not condition:
            self.errors.append(message)

    def warn(self, condition, message):
        self.checks += 1
        if not condition:
            self.warnings.append(message)


def contract_fields(contract):
    if isinstance(contract, list):
        fields = {}
        for item in contract:
            if isinstance(item, str):
                fields[item] = {}
            elif isinstance(item, dict):
                name = item.get("name") or item.get("key") or item.get("field")
                if isinstance(name, str) and name:
                    fields[name] = item
        return fields
    if not isinstance(contract, dict):
        return {}
    if isinstance(contract.get("properties"), dict):
        return dict(contract["properties"])
    if "fields" in contract:
        return contract_fields(contract["fields"])
    return dict(contract)


def notes_markdown_is_path(fields):
    """Only an explicit path contract overrides the inline-Markdown default."""
    specification = fields.get("notes_markdown")
    if not isinstance(specification, dict):
        return False
    description = " ".join(str(specification.get(key, "")) for key in ("title", "description", "contentMediaType"))
    if re.search(r"正文|内容|content|markdown\s+(?:text|string)", description, re.IGNORECASE):
        return False
    return re.search(r"路径|文件位置|\bpath\b|file\s*name", description, re.IGNORECASE) is not None


def specification_types(specification):
    if isinstance(specification, str):
        return {specification}
    if isinstance(specification, dict):
        expected = specification.get("type")
        if isinstance(expected, str):
            return {expected}
        if isinstance(expected, list) and all(isinstance(item, str) for item in expected):
            return set(expected)
    return set()


def value_matches_type(value, specification):
    expected_types = specification_types(specification)
    if not expected_types:
        return None
    outcomes = []
    for expected in expected_types:
        if expected == "null":
            outcomes.append(value is None)
        elif expected not in TYPE_MAP:
            return None
        elif expected in {"number", "integer"} and isinstance(value, bool):
            outcomes.append(False)
        else:
            outcomes.append(isinstance(value, TYPE_MAP[expected]))
    return any(outcomes)


def default_value_matches(name, value):
    expected = DEFAULT_TYPES[name]
    if "null" in expected and value is None:
        return True
    if "object" in expected and isinstance(value, dict):
        return True
    if "array" in expected and isinstance(value, list):
        return True
    if "string" in expected and isinstance(value, str):
        return True
    return False


def resolve_note_root(result, fields):
    """Shared by relink/render/audit; original contract fields always stay untouched."""
    collisions = []
    for name in DEFAULT_TYPES:
        if name not in fields:
            continue
        declared = specification_types(fields[name])
        declared_conflict = bool(declared) and declared.isdisjoint(DEFAULT_TYPES[name])
        actual_conflict = name in result and not default_value_matches(name, result[name])
        if declared_conflict or actual_conflict:
            collisions.append(name)
    if not collisions:
        return result, [], None
    container = "structured_notes"
    while container in fields:
        container = "_" + container
    root = result.get(container)
    return (root if isinstance(root, dict) else {}), collisions, container


def select_note_root(result, fields, audit):
    root, collisions, container = resolve_note_root(result, fields)
    if collisions:
        audit.warnings.append("Original output_contract values take precedence; extended fields use " + container + " for: " + ", ".join(collisions))
        audit.require(isinstance(result.get(container), dict), f"incompatible original fields require an object named {container}")
    return root


def resolve_output(base, value):
    path = Path(value)
    return path if path.is_absolute() else base / path


def iter_claim_objects(root):
    card = root.get("paper_card")
    if isinstance(card, dict):
        for key, _ in CARD_FIELDS:
            items = card.get(key)
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        yield item
    sections = root.get("section_notes")
    if isinstance(sections, list):
        for section in sections:
            if isinstance(section, dict) and isinstance(section.get("items"), list):
                for item in section["items"]:
                    if isinstance(item, dict):
                        yield item
    points = root.get("knowledge_points")
    if isinstance(points, list):
        for point in points:
            if isinstance(point, dict):
                yield point


def iter_lightweight_sections(root):
    sections = root.get("section_notes")
    if not isinstance(sections, list):
        return
    for section in sections:
        if not isinstance(section, dict):
            continue
        summary = section.get("summary")
        anchors = section.get("anchors")
        section_id = section.get("section_id")
        if isinstance(summary, str) and summary.strip() and isinstance(anchors, list) and isinstance(section_id, str) and section_id:
            yield section_id, {anchor for anchor in anchors if isinstance(anchor, str)}


def relink_sources(args):
    result_path = Path(args.result).resolve()
    result = load_json(result_path)
    case = load_json(Path(args.case))
    fields = contract_fields(case.get("output_contract"))
    root, collisions, container = resolve_note_root(result, fields)
    if collisions and not isinstance(result.get(container), dict):
        raise RuntimeError(f"missing extension object: {container}")
    claims = []
    for item in iter_claim_objects(root):
        claim_id = item.get("id")
        anchors = item.get("anchors")
        if isinstance(claim_id, str) and claim_id and isinstance(anchors, list):
            claims.append((claim_id, {anchor for anchor in anchors if isinstance(anchor, str)}))
    claims.extend(iter_lightweight_sections(root))
    sources = root.get("sources")
    if not isinstance(sources, list):
        raise RuntimeError("sources must be an array before relinking")
    unlinked = []
    for position, source in enumerate(sources, start=1):
        if not isinstance(source, dict):
            raise RuntimeError(f"sources[{position}] must be an object")
        keys = {key for key in (source.get("block_id"), source.get("evidence_id")) if isinstance(key, str) and key}
        supports = [claim_id for claim_id, anchors in claims if anchors.intersection(keys)]
        source["supports"] = supports
        if not supports:
            unlinked.append(source.get("evidence_id") or f"sources[{position}]")
    atomic_json(Path(args.output), result)
    print(json.dumps({"status": "success", "output": str(Path(args.output).resolve()), "claims": len(claims), "sources": len(sources), "unlinked_sources": unlinked}, ensure_ascii=False))
    return 0


def md(value):
    if value is None:
        return "—"
    if isinstance(value, (list, dict)):
        value = json.dumps(value, ensure_ascii=False)
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", "<br>")


def item_text(item):
    if not isinstance(item, dict):
        return md(item)
    labels = {"reported": "原文", "inferred": "推断", "not_reported": "未报告", "uncertain": "不确定"}
    label = labels.get(item.get("status"), str(item.get("status", "")))
    anchors = item.get("anchors") if isinstance(item.get("anchors"), list) else []
    return f"{md(item.get('id', ''))}．{md(item.get('text', ''))}〔{md(label)}〕 证据：{md('；'.join(map(str, anchors)) or '—')}"


def render_notes(args):
    result_path = Path(args.result).resolve()
    result = load_json(result_path)
    case = load_json(Path(args.case))
    fields = contract_fields(case.get("output_contract"))
    root, collisions, container = resolve_note_root(result, fields)
    if collisions and not isinstance(result.get(container), dict):
        raise RuntimeError(f"missing extension object: {container}")
    card = root.get("paper_card") if isinstance(root.get("paper_card"), dict) else {}
    metadata = card.get("metadata") if isinstance(card.get("metadata"), dict) else {}
    title = metadata.get("title") or "未识别论文题名"
    lines = [
        f"# {md(title)}",
        "",
        f"> Case：{md(result.get('case_id'))}｜状态：{md(root.get('status'))}｜说明：{md(root.get('status_reason'))}",
        "",
    ]
    if isinstance(result.get("summary"), str) and result["summary"].strip():
        lines.extend([f"> 任务摘要：{md(result['summary'])}", ""])
    lines.extend(["## 论文卡片", "", "### 元数据", "", "| 字段 | 内容 |", "|---|---|"])
    for key, value in metadata.items():
        lines.append(f"| {md(key)} | {md(value)} |")
    lines.extend(["", "### 科学字段", "", "| 字段 | 内容 |", "|---|---|"])
    for key, label in CARD_FIELDS:
        value = card.get(key, [])
        if isinstance(value, list):
            if not value:
                continue
            content = "<br>".join(item_text(item) for item in value)
        elif value in (None, "", [], {}):
            continue
        else:
            content = md(value)
        lines.append(f"| {label} | {content} |")
    lines.extend(["", "## 原文章节与论证", ""])
    sections = root.get("section_notes") if isinstance(root.get("section_notes"), list) else []
    for section in sorted((item for item in sections if isinstance(item, dict)), key=lambda item: item.get("order", 0) if isinstance(item.get("order"), int) else 0):
        lines.extend([f"### {md(section.get('order'))}. {md(section.get('title'))}", "", f"- 章节 ID：{md(section.get('section_id'))}；父级：{md(section.get('parent_id'))}；页码：{md(section.get('page_range'))}", f"- 覆盖状态：{md(section.get('coverage'))}"])
        if section.get("purpose"):
            lines.append(f"- 本节目的：{md(section.get('purpose'))}")
        if section.get("exclusion_reason"):
            lines.append(f"- 省略/未解决原因：{md(section.get('exclusion_reason'))}")
        if section.get("summary"):
            anchors = section.get("anchors") if isinstance(section.get("anchors"), list) else []
            lines.append(f"- 章节摘要：{md(section.get('summary'))} 证据：{md('；'.join(map(str, anchors)) or '—')}")
        items = section.get("items") if isinstance(section.get("items"), list) else []
        for item in items:
            lines.append(f"- {item_text(item)}")
        if section.get("transition"):
            lines.append(f"- 承接关系：{md(section.get('transition'))}")
        lines.append("")
    points = root.get("knowledge_points") if isinstance(root.get("knowledge_points"), list) else []
    if points:
        lines.extend(["## 知识点清单", "", "| ID | 术语与别名 | 类型 | 原子知识点 | 成立条件 | 证据 | 标签 |", "|---|---|---|---|---|---|---|"])
    for point in points:
        if not isinstance(point, dict):
            continue
        aliases = point.get("aliases") if isinstance(point.get("aliases"), list) else []
        anchors = point.get("anchors") if isinstance(point.get("anchors"), list) else []
        tags = point.get("tags") if isinstance(point.get("tags"), list) else []
        lines.append(f"| {md(point.get('id'))} | {md(point.get('term'))}；{md('、'.join(map(str, aliases)))} | {md(point.get('type'))} | {md(point.get('statement'))} | {md(point.get('conditions'))} | {md('；'.join(map(str, anchors)))} | {md('、'.join(map(str, tags)))} |")
    lines.extend(["", "## 限制、冲突与未报告", ""])
    uncertainties = root.get("uncertainties") if isinstance(root.get("uncertainties"), list) else []
    if not uncertainties:
        lines.append("- 无额外记录；这不表示论文没有局限。")
    for item in uncertainties:
        if isinstance(item, dict):
            lines.append(f"- **{md(item.get('item_id') or 'document')}**：{md(item.get('reason'))}；范围/接管：{md(item.get('scope') or item.get('handoff') or '—')}")
        else:
            lines.append(f"- {md(item)}")
    if points or card.get("reproducibility"):
        lines.extend(["", "## 检索与复用", ""])
        tags = sorted({str(tag) for point in points if isinstance(point, dict) and isinstance(point.get("tags"), list) for tag in point["tags"]})
        lines.append("- 检索标签：" + (md("、".join(tags)) if tags else "—"))
        lines.append("- 可复用数据、方法与结论：见论文卡片及带锚点的知识点；复用时须连同成立条件与限制一起引用。")
        lines.append("- 待核问题：见“限制、冲突与未报告”和来源台账中的视觉证据。")
    lines.extend(["", "## 来源台账", "", "| Evidence ID | 页块 | PDF页 | 章节 | 定位 | 类型 | 短原文摘录 | 支持条目 |", "|---|---|---|---|---|---|---|---|"])
    sources = root.get("sources") if isinstance(root.get("sources"), list) else []
    for source in sources:
        if not isinstance(source, dict):
            continue
        lines.append(f"| {md(source.get('evidence_id'))} | {md(source.get('block_id'))} | {md(source.get('pdf_page'))} | {md(' / '.join(str(part) for part in source.get('section_path', [])) if isinstance(source.get('section_path'), list) else source.get('section_path'))} | {md(source.get('locator'))} | {md(source.get('evidence_type'))} | {md(source.get('quote'))} | {md('、'.join(source.get('supports', [])) if isinstance(source.get('supports'), list) else source.get('supports'))} |")
    changes = root.get("change_records") if isinstance(root.get("change_records"), list) else []
    if changes:
        lines.extend(["", "## 运行与变更", "", "| 阶段 | 实际动作 | 原因/结果 |", "|---|---|---|"])
        for change in changes:
            if isinstance(change, dict):
                lines.append(f"| {md(change.get('stage'))} | {md(change.get('action'))} | {md(change.get('reason') or change.get('status') or change.get('result'))} |")
            else:
                lines.append(f"| — | {md(change)} | — |")
    output = Path(args.output)
    notes_text = "\n".join(lines).rstrip() + "\n"
    atomic_text(output, notes_text)
    try:
        notes_ref = output.resolve().relative_to(result_path.parent).as_posix()
    except ValueError:
        notes_ref = str(output.resolve())
    root["notes_path"] = notes_ref
    path_contract = notes_markdown_is_path(fields)
    root["notes_markdown"] = notes_ref if path_contract else notes_text
    atomic_json(result_path, result)
    print(json.dumps({"status": "success", "output": str(output.resolve()), "notes_path": notes_ref, "notes_markdown_mode": "path" if path_contract else "inline", "sections": len(sections), "knowledge_points": len(points), "sources": len(sources)}, ensure_ascii=False))
    return 0


def audit_result(args):
    case = load_json(Path(args.case))
    result = load_json(Path(args.result))
    audit = Audit()
    case_id = case.get("case_id")
    audit.require(case_id is not None, "case.json has no case_id")
    audit.require(result.get("case_id") == case_id, "result case_id does not match case.json")
    fields = contract_fields(case.get("output_contract"))
    if not fields:
        audit.warnings.append("No machine-readable output_contract fields were found; check task.md manually.")
    for name, specification in fields.items():
        audit.require(name in result, f"missing original output_contract field: {name}")
        if name in result:
            matches = value_matches_type(result[name], specification)
            audit.require(matches is not False, f"output_contract field has the wrong type: {name}")
            audit.warn(matches is not None, f"output_contract type was not machine-verified for: {name}")
    root = select_note_root(result, fields, audit)

    def typed(name, expected):
        value = root.get(name)
        audit.require(isinstance(value, expected), f"{name} must be {expected.__name__}")
        return value if isinstance(value, expected) else expected()

    card = typed("paper_card", dict)
    sections = typed("section_notes", list)
    points = typed("knowledge_points", list)
    sources = typed("sources", list)
    uncertainties = typed("uncertainties", list)
    changes = typed("change_records", list)
    status = root.get("status")
    audit.require(isinstance(status, str) and status in STATUSES, "status must use the documented controlled vocabulary")
    reason = root.get("status_reason")
    audit.require(isinstance(reason, str), "status_reason must be a string")
    if isinstance(status, str) and status != "success":
        audit.require(isinstance(reason, str) and bool(normalized(reason)), "non-success status needs a specific reason")
    if status in {"not_determinable"}:
        audit.require(bool(uncertainties), "not_determinable requires specific uncertainties")
    if status == "success":
        audit.require(bool(sections), "success requires an original-section manifest in section_notes")
        for key in CORE_CARD_FIELDS:
            audit.require(isinstance(card.get(key), list) and bool(card.get(key)), f"success requires a non-empty core card field: {key}")

    for key, _ in CARD_FIELDS:
        if key in card or key in CORE_CARD_FIELDS:
            value = card.get(key)
            audit.require(isinstance(value, list), f"paper_card.{key} must be an array of NoteItem objects")
    audit.require(isinstance(card.get("metadata"), dict), "paper_card.metadata must be an object")

    uncertainty_ids = set()
    for position, item in enumerate(uncertainties, start=1):
        if not isinstance(item, dict):
            audit.errors.append(f"uncertainties[{position}] must be an object")
            continue
        item_id = item.get("item_id")
        audit.require(isinstance(item_id, str) and bool(item_id), f"uncertainties[{position}] needs item_id")
        audit.require(isinstance(item.get("reason"), str) and bool(item.get("reason")), f"uncertainties[{position}] needs reason")
        if isinstance(item_id, str):
            uncertainty_ids.add(item_id)

    claims = {}

    def register_claim(item, path, knowledge=False):
        if not isinstance(item, dict):
            audit.errors.append(f"{path} must be an object")
            return
        required = ("id", "term", "statement", "type", "anchors", "aliases", "conditions", "tags") if knowledge else ("id", "text", "status", "anchors")
        for key in required:
            audit.require(key in item, f"{path} lacks {key}")
        claim_id = item.get("id")
        if not isinstance(claim_id, str) or not claim_id:
            audit.errors.append(f"{path} needs a non-empty string id")
            return
        audit.require(claim_id not in claims, f"duplicate claim id: {claim_id}")
        anchors = item.get("anchors")
        anchors_valid = isinstance(anchors, list) and all(isinstance(anchor, str) for anchor in anchors)
        audit.require(anchors_valid, f"{path}.anchors must be an array of strings")
        claims[claim_id] = {"anchors": anchors if anchors_valid else [], "path": path, "knowledge": knowledge, "status": item.get("status"), "text": item.get("statement") if knowledge else item.get("text")}
        if knowledge:
            audit.require(isinstance(item.get("term"), str) and bool(item.get("term").strip()), f"{path}.term must be non-empty")
            audit.require(isinstance(item.get("statement"), str) and bool(item.get("statement").strip()), f"{path}.statement must be non-empty")
            knowledge_type = item.get("type")
            audit.require(isinstance(knowledge_type, str) and knowledge_type in KNOWLEDGE_TYPES, f"{path}.type is not in the controlled vocabulary")
            for list_key in ("aliases", "tags"):
                list_value = item.get(list_key)
                audit.require(isinstance(list_value, list) and all(isinstance(entry, str) for entry in list_value), f"{path}.{list_key} must be an array of strings")
            audit.require(isinstance(item.get("conditions"), str) and bool(item.get("conditions").strip()), f"{path}.conditions must be explicit")
            audit.require(bool(anchors), f"{path} lacks evidence anchors")
            if "status" in item:
                knowledge_status = item.get("status")
                audit.require(isinstance(knowledge_status, str) and knowledge_status in {"reported", "inferred"}, f"{path} is uncertain/unreported; use a NoteItem and uncertainty instead")
        else:
            audit.require(isinstance(item.get("text"), str) and bool(item.get("text").strip()), f"{path}.text must be non-empty")
            note_status = item.get("status")
            audit.require(isinstance(note_status, str) and note_status in NOTE_STATUSES, f"invalid NoteItem status at {path}")
            if note_status in {"reported", "inferred"}:
                audit.require(isinstance(anchors, list) and bool(anchors), f"missing evidence anchors at {path}")
            if note_status in {"not_reported", "uncertain"}:
                audit.require(claim_id in uncertainty_ids, f"{note_status} item needs a matching uncertainty: {claim_id}")

    for key, _ in CARD_FIELDS:
        value = card.get(key)
        if isinstance(value, list):
            for position, item in enumerate(value, start=1):
                register_claim(item, f"paper_card.{key}[{position}]")

    section_ids, orders = set(), set()
    for position, section in enumerate(sections, start=1):
        path = f"section_notes[{position}]"
        if not isinstance(section, dict):
            audit.errors.append(f"{path} must be an object")
            continue
        for key in ("section_id", "title", "order", "coverage"):
            audit.require(key in section, f"{path} lacks {key}")
        section_id = section.get("section_id")
        if isinstance(section_id, str) and section_id:
            audit.require(section_id not in section_ids, f"duplicate section_id: {section_id}")
            section_ids.add(section_id)
        else:
            audit.errors.append(f"{path} needs a non-empty section_id")
        audit.require(isinstance(section.get("title"), str) and bool(section.get("title").strip()), f"{path}.title must be non-empty")
        order = section.get("order")
        audit.require(isinstance(order, int) and not isinstance(order, bool), f"{path}.order must be an integer")
        if isinstance(order, int) and not isinstance(order, bool):
            audit.require(order not in orders, f"duplicate section order: {order}")
            orders.add(order)
        coverage = section.get("coverage")
        audit.require(isinstance(coverage, str) and coverage in COVERAGE, f"{path}.coverage is invalid")
        items = section.get("items")
        summary = section.get("summary")
        has_summary = isinstance(summary, str) and bool(summary.strip())
        if coverage == "summarized":
            audit.require(has_summary or (isinstance(items, list) and bool(items)), f"{path} needs a sourced summary or non-empty NoteItem items")
        if has_summary:
            anchors = section.get("anchors")
            anchors_valid = isinstance(anchors, list) and bool(anchors) and all(isinstance(anchor, str) and bool(anchor) for anchor in anchors)
            audit.require(anchors_valid, f"{path}.anchors must be a non-empty array of strings for a lightweight section summary")
            if isinstance(section_id, str) and section_id:
                audit.require(section_id not in claims, f"duplicate claim id: {section_id}")
                if section_id not in claims:
                    claims[section_id] = {"anchors": anchors if anchors_valid else [], "path": path, "knowledge": False, "status": "reported", "text": summary}
        if coverage in {"task_excluded", "not_relevant", "unresolved"}:
            audit.require(isinstance(section.get("exclusion_reason"), str) and bool(section.get("exclusion_reason")), f"{path} needs a specific exclusion/unresolved reason")
        if coverage == "unresolved":
            audit.require(isinstance(section_id, str) and section_id in uncertainty_ids, f"unresolved section needs a matching uncertainty: {section_id}")
            audit.require(status != "success", f"success cannot contain unresolved section: {section_id}")
        for optional_text in ("purpose", "transition"):
            if optional_text in section:
                audit.require(isinstance(section.get(optional_text), str), f"{path}.{optional_text} must be a string when present")
        if items is not None and not isinstance(items, list):
            audit.errors.append(f"{path}.items must be an array when present")
        if isinstance(items, list):
            for item_position, item in enumerate(items, start=1):
                register_claim(item, f"{path}.items[{item_position}]")
    for position, section in enumerate(sections, start=1):
        if isinstance(section, dict) and section.get("parent_id") is not None:
            parent_id = section.get("parent_id")
            audit.require(isinstance(parent_id, str) and parent_id in section_ids, f"section_notes[{position}].parent_id does not resolve")

    statements = set()
    for position, point in enumerate(points, start=1):
        register_claim(point, f"knowledge_points[{position}]", knowledge=True)
        if isinstance(point, dict):
            fingerprint = normalized(str(point.get("statement", ""))).casefold()
            audit.warn(fingerprint not in statements, f"duplicate knowledge point statement at item {position}")
            statements.add(fingerprint)

    result_path = Path(args.result).resolve()
    notes_value = root.get("notes_markdown")
    notes_text = ""
    path_contract = notes_markdown_is_path(fields)
    audit.require(isinstance(notes_value, str) and bool(notes_value), "notes_markdown must contain inline Markdown or satisfy an explicit path contract")
    notes_ref = root.get("notes_path")
    if not isinstance(notes_ref, str) and path_contract:
        notes_ref = notes_value
    legacy_path = False
    if not isinstance(notes_ref, str) and not path_contract and isinstance(notes_value, str) and "\n" not in notes_value and len(notes_value) < 260:
        if resolve_output(result_path.parent, notes_value).is_file():
            notes_ref = notes_value
            legacy_path = True
    audit.warn(not legacy_path, "legacy notes_markdown path detected; use notes_path plus inline Markdown for new results")
    audit.require(isinstance(notes_ref, str) and bool(notes_ref), "notes_path must identify the main notes file")
    if isinstance(notes_ref, str) and notes_ref:
        notes_path = resolve_output(result_path.parent, notes_ref)
        audit.require(notes_path.is_file(), f"main notes file is missing: {notes_path}")
        if notes_path.is_file():
            notes_text = notes_path.read_text(encoding="utf-8-sig")
            audit.require(bool(notes_text.strip()), "main notes file is empty")
            if path_contract:
                audit.require(notes_value == notes_ref, "explicit path contract requires notes_markdown and notes_path to agree")
            elif not legacy_path:
                audit.require(notes_value == notes_text, "inline notes_markdown must exactly match the notes_path file content")
            required_headings = [("论文卡片", "Paper card"), ("原文章节与论证", "Section"), ("限制、冲突与未报告", "Limitations"), ("来源台账", "Source")]
            if points:
                required_headings.append(("知识点清单", "Knowledge"))
            if changes:
                required_headings.append(("运行与变更", "Changes"))
            for alternatives in required_headings:
                audit.require(any(label.casefold() in notes_text.casefold() for label in alternatives), f"notes.md lacks required section: {alternatives[0]}/{alternatives[1]}")
            for source in sources:
                if isinstance(source, dict):
                    visible_anchor = source.get("block_id") or source.get("evidence_id")
                    if isinstance(visible_anchor, str):
                        audit.require(visible_anchor in notes_text, f"notes.md omits evidence anchor: {visible_anchor}")
            for section in sections:
                if isinstance(section, dict) and isinstance(section.get("title"), str):
                    audit.require(section["title"] in notes_text, f"notes.md omits original section title: {section['title']}")

    index = None
    index_value = args.index if args.index is not None else root.get("source_index")
    if index_value is not None:
        audit.require(isinstance(index_value, str) and bool(index_value), "source_index must be a path string or null")
    if isinstance(index_value, str) and index_value:
        index_path = resolve_output(result_path.parent, index_value)
        audit.require(index_path.is_file(), f"source index is missing: {index_path}")
        if index_path.is_file():
            index = load_json(index_path)
    raw_blocks = index.get("blocks", []) if isinstance(index, dict) else []
    audit.require(isinstance(raw_blocks, list), "source index blocks must be an array")
    blocks = {}
    for block in raw_blocks if isinstance(raw_blocks, list) else []:
        if not isinstance(block, dict) or not isinstance(block.get("block_id"), str):
            audit.errors.append("each source index block must be an object with block_id")
            continue
        block_id = block["block_id"]
        audit.require(ANCHOR_FULL.fullmatch(block_id) is not None, f"invalid block_id in index: {block_id}")
        audit.require(block_id not in blocks, f"duplicate block_id in index: {block_id}")
        blocks[block_id] = block

    source_by_evidence, source_by_block = {}, {}
    for position, source in enumerate(sources, start=1):
        path = f"sources[{position}]"
        if not isinstance(source, dict):
            audit.errors.append(f"{path} must be an object")
            continue
        for key in ("evidence_id", "source_id", "block_id", "pdf_page", "section_path", "locator", "evidence_type", "quote", "supports"):
            audit.require(key in source, f"{path} lacks {key}")
        evidence_id = source.get("evidence_id")
        if isinstance(evidence_id, str) and evidence_id:
            audit.require(evidence_id not in source_by_evidence, f"duplicate evidence_id: {evidence_id}")
            source_by_evidence[evidence_id] = source
        else:
            audit.errors.append(f"{path} needs non-empty evidence_id")
        block_id = source.get("block_id")
        if block_id is not None:
            audit.require(isinstance(block_id, str) and ANCHOR_FULL.fullmatch(block_id) is not None, f"{path}.block_id has invalid syntax")
            if isinstance(block_id, str):
                audit.require(block_id not in source_by_block, f"multiple source records use block_id: {block_id}")
                source_by_block[block_id] = source
                audit.require(index is not None and block_id in blocks, f"{path} has an unresolvable block_id")
        audit.require(isinstance(source.get("source_id"), str) and bool(source.get("source_id")), f"{path} needs source_id")
        section_path = source.get("section_path")
        audit.require(isinstance(section_path, list) and all(isinstance(part, str) for part in section_path), f"{path}.section_path must be an array of strings; front matter may use []")
        audit.require(isinstance(source.get("locator"), str) and bool(source.get("locator").strip()), f"{path} needs a human-readable locator")
        evidence_type = source.get("evidence_type")
        audit.require(isinstance(evidence_type, str) and evidence_type in {"text", "visual"}, f"{path}.evidence_type must be text or visual")
        quote = source.get("quote")
        if evidence_type == "text":
            audit.require(isinstance(quote, str) and bool(quote.strip()), f"{path} text evidence needs an exact quote")
        elif evidence_type == "visual":
            page = source.get("pdf_page")
            audit.require(isinstance(page, int) and not isinstance(page, bool) and page > 0, f"{path} visual evidence needs a positive physical pdf_page")
            audit.require(quote is None or isinstance(quote, str), f"{path} visual quote must be null or a string")
            audit.require(isinstance(source.get("locator"), str) and re.search(r"fig|table|equation|图|表|公式", source["locator"], re.IGNORECASE) is not None, f"{path} visual evidence needs a figure/table/equation locator")
        if isinstance(block_id, str) and block_id in blocks:
            block = blocks[block_id]
            audit.require(source.get("source_id") == block.get("source_id"), f"source_id mismatch for {block_id}")
            audit.require(source.get("pdf_page") == block.get("pdf_page"), f"pdf_page mismatch for {block_id}")
            if evidence_type == "text" and isinstance(quote, str):
                audit.require(normalized(quote) in normalized(block.get("text", "")), f"quote does not occur in {block_id}")
        supports = source.get("supports")
        supports_valid = isinstance(supports, list) and bool(supports) and all(isinstance(claim_id, str) and bool(claim_id) for claim_id in supports)
        audit.require(supports_valid, f"{path}.supports must be a non-empty array of strings")
        if supports_valid:
            for claim_id in supports:
                audit.require(claim_id in claims, f"{path} supports unknown claim id: {claim_id}")

    for claim_id, claim in claims.items():
        linked_sources = []
        for anchor in claim["anchors"]:
            if not isinstance(anchor, str) or not anchor:
                audit.errors.append(f"{claim['path']} contains an empty/non-string anchor")
                continue
            if ANCHOR_FULL.fullmatch(anchor):
                source = source_by_block.get(anchor)
                audit.require(source is not None, f"{claim['path']} anchor has no source record: {anchor}")
                audit.require(index is not None and anchor in blocks, f"{claim['path']} anchor is absent from index: {anchor}")
            elif "#" in anchor:
                audit.errors.append(f"{claim['path']} has malformed or unknown block anchor: {anchor}")
                continue
            else:
                source = source_by_evidence.get(anchor)
                audit.require(source is not None, f"{claim['path']} evidence_id has no source record: {anchor}")
            if source is not None:
                linked_sources.append(source)
                supports = source.get("supports")
                audit.require(isinstance(supports, list) and claim_id in supports, f"backlink is not reciprocal between {claim_id} and {source.get('evidence_id')}")
        if claim["knowledge"] or claim.get("status") in {"reported", "inferred"}:
            audit.require(bool(linked_sources), f"claim has no linked source: {claim_id}")
        claim_text = normalized(str(claim.get("text") or ""))
        numbers = sorted(set(re.findall(r"\d+(?:\.\d+)?%?", claim_text)))
        quote_text = normalized(" ".join(str(source.get("quote")) for source in linked_sources if source.get("evidence_type") == "text" and isinstance(source.get("quote"), str)))
        missing_numbers = []
        for number in numbers:
            if re.search(rf"(?<![0-9.]){re.escape(number)}(?![0-9.])", quote_text) is None:
                missing_numbers.append(number)
        if numbers and quote_text:
            audit.warn(not missing_numbers, f"numeric tokens not visible in linked text quotes at {claim['path']}: {', '.join(missing_numbers)}; expand the excerpt, narrow supports, or document conversion")
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("supports"), list):
            continue
        keys = {key for key in (source.get("evidence_id"), source.get("block_id")) if isinstance(key, str)}
        for claim_id in source["supports"]:
            if isinstance(claim_id, str) and claim_id in claims:
                audit.require(any(anchor in keys for anchor in claims[claim_id]["anchors"]), f"source {source.get('evidence_id')} is not referenced back by {claim_id}")

    placeholder = re.compile(r"\b(?:TODO|TBD|PLACEHOLDER)\b|待填写|待补充", re.IGNORECASE)
    def placeholder_scan(value, path="result"):
        if isinstance(value, dict):
            for key, item in value.items():
                if key not in {"quote", "metadata", "title"}:
                    placeholder_scan(item, f"{path}.{key}")
        elif isinstance(value, list):
            for position, item in enumerate(value, start=1):
                placeholder_scan(item, f"{path}[{position}]")
        elif isinstance(value, str):
            audit.warn(not placeholder.search(value), f"possible placeholder requiring review at {path}")
    placeholder_scan(root)

    report = {
        "schema_version": "paper-notes-audit/v2",
        "case_id": case_id,
        "status": "passed" if not audit.errors else "failed",
        "checks": audit.checks,
        "counts": {"sections": len(sections), "knowledge_points": len(points), "sources": len(sources), "claims": len(claims), "unique_blocks": len(blocks)},
        "errors": audit.errors,
        "warnings": audit.warnings,
        "scope": "Contract, section-manifest, reciprocal-backlink and exact-excerpt checks only; scientific semantics require source rereading.",
    }
    if args.output:
        atomic_json(Path(args.output), report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not audit.errors else 1


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    index_command = commands.add_parser("index", help="index a PDF or UTF-8 text into stable page blocks")
    index_command.add_argument("--input", required=True)
    index_command.add_argument("--output", required=True)
    index_command.add_argument("--source-id", default="S1")
    index_command.add_argument("--layout", action="store_true")
    index_command.add_argument("--pdftotext")
    index_command.add_argument("--timeout", type=float, default=45.0)
    index_command.set_defaults(function=create_index)
    merge_command = commands.add_parser("merge-index", help="merge independent per-source indexes without losing provenance")
    merge_command.add_argument("--inputs", nargs="+", required=True)
    merge_command.add_argument("--output", required=True)
    merge_command.set_defaults(function=merge_indexes)
    relink_command = commands.add_parser("relink", help="fill sources.supports deterministically from claim anchors")
    relink_command.add_argument("--case", required=True)
    relink_command.add_argument("--result", required=True)
    relink_command.add_argument("--output", required=True)
    relink_command.set_defaults(function=relink_sources)
    render_command = commands.add_parser("render", help="render notes.md from structured result fields")
    render_command.add_argument("--case", required=True)
    render_command.add_argument("--result", required=True)
    render_command.add_argument("--output", required=True)
    render_command.set_defaults(function=render_notes)
    audit_command = commands.add_parser("audit", help="audit result.json, notes.md, and evidence backlinks")
    audit_command.add_argument("--case", required=True)
    audit_command.add_argument("--result", required=True)
    audit_command.add_argument("--index")
    audit_command.add_argument("--output")
    audit_command.set_defaults(function=audit_result)
    return root


def main():
    args = parser().parse_args()
    try:
        return args.function(args)
    except (OSError, ValueError, RuntimeError, TypeError, json.JSONDecodeError) as error:
        if args.command == "audit" and getattr(args, "output", None):
            atomic_json(Path(args.output), {"schema_version": "paper-notes-audit/v2", "status": "failed", "checks": 0, "errors": [f"{type(error).__name__}: {error}"], "warnings": [], "scope": "Audit could not run; inspect inputs and preserve partial outputs."})
        print(f"paper_notes.py: {type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

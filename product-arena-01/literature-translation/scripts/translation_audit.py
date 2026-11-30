#!/usr/bin/env python3
"""Generate and audit evidence-bound bilingual scientific translations.

Only deterministic checks are automated. Semantic adequacy still requires human or
agent review against the source. No baseline-comparison or benchmark score is computed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

VERSION = "1.0.0"
ALLOWED_KINDS = {
    "title",
    "heading",
    "paragraph",
    "caption",
    "table",
    "equation",
    "reference",
    "other",
}
ALLOWED_SEGMENT_STATUS = {"translated", "pending", "untranslated"}
ALLOWED_TERM_STATUS = {"locked", "provisional"}

NUMBER_VALUE = r"[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
NUMBER_CORE = NUMBER_VALUE + r"%?"
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])" + NUMBER_CORE)
CITATION_RE = re.compile(
    r"\[\s*\d+(?:\s*(?:,|;|–|—|-)\s*\d+)*\s*\]"
)
MATH_RE = re.compile(
    r"\$\$.*?\$\$|(?<!\$)\$[^$\n]+?\$(?!\$)|\\\(.*?\\\)|\\\[.*?\\\]|"
    r"\\begin\{(?:equation|align|gather|multline|eqnarray)\*?\}.*?"
    r"\\end\{(?:equation|align|gather|multline|eqnarray)\*?\}",
    re.DOTALL,
)
UNIT_PATTERN = (
    r"(?:°C|°F|μmol|µmol|mmol|mol|μg|µg|ng|pg|mg|kg|g|"
    r"μm|µm|nm|pm|mm|cm|dm|km|mM|μM|µM|nM|pM|mL|μL|µL|dL|"
    r"kHz|MHz|GHz|Hz|kPa|MPa|GPa|Pa|kV|mV|kA|mA|kW|MW|W|"
    r"kJ|MJ|J|keV|MeV|GeV|TeV|eV|min|ms|μs|µs|ns|ps|"
    r"m|K|M|L|V|A|s|h|d|%)"
)
UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_])" + NUMBER_VALUE + r"\s*" + UNIT_PATTERN + r"(?![A-Za-z])"
)
SUPERSCRIPT_RE = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+")
SENTENCE_RE = re.compile(r"\[([ST]\d+)\]")


class InputError(Exception):
    """Raised for unreadable or structurally invalid input files."""


def read_json(path: Path) -> Dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            value = json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise InputError(f"无法读取 JSON：{path}：{exc}") from exc
    if not isinstance(value, dict):
        raise InputError(f"JSON 顶层必须是对象：{path}")
    return value


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise InputError(f"JSONL 第 {line_number} 行无效：{path}：{exc}") from exc
                if not isinstance(value, dict):
                    raise InputError(f"JSONL 第 {line_number} 行必须是对象：{path}")
                records.append(value)
    except (OSError, UnicodeError) as exc:
        raise InputError(f"无法读取 JSONL：{path}：{exc}") from exc
    if not records:
        raise InputError(f"段清单为空：{path}")
    return records


def write_text(path: Path, content: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def write_json(path: Path, value: Any) -> None:
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise InputError(f"无法计算文件哈希：{path}：{exc}") from exc
    return digest.hexdigest()


def file_info(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise InputError(f"输入或来源文件不存在：{path}")
    return {"path": str(path.resolve()), "sha256": sha256_file(path)}


def add_issue(
    collection: List[Dict[str, Any]],
    check: str,
    message: str,
    segment_id: Optional[str] = None,
    token: Optional[str] = None,
) -> None:
    item: Dict[str, Any] = {"check": check, "message": message}
    if segment_id:
        item["segment_id"] = segment_id
    if token is not None:
        item["token"] = token
    collection.append(item)


def string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def contains_term(text: str, term: str) -> bool:
    if not term:
        return False
    pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def marker_ids(text: str, prefix: str) -> List[str]:
    return [item for item in SENTENCE_RE.findall(text) if item.startswith(prefix)]


def counter_delta(expected: Iterable[str], actual: Iterable[str]) -> Tuple[Dict[str, int], Dict[str, int]]:
    expected_counter = Counter(expected)
    actual_counter = Counter(actual)
    missing = expected_counter - actual_counter
    extra = actual_counter - expected_counter
    return dict(sorted(missing.items())), dict(sorted(extra.items()))


def audit_token_family(
    segment_id: str,
    check: str,
    source: str,
    translation: str,
    extractor: Any,
    errors: List[Dict[str, Any]],
    normalize: bool = False,
) -> None:
    expected = list(extractor(source))
    actual = list(extractor(translation))
    if normalize:
        expected = [re.sub(r"\s+", "", token) for token in expected]
        actual = [re.sub(r"\s+", "", token) for token in actual]
    missing, extra = counter_delta(expected, actual)
    if missing or extra:
        add_issue(
            errors,
            check,
            f"源文与译文 token 不一致；缺少={missing}，新增={extra}",
            segment_id,
        )


def exception_for(segment: Dict[str, Any], source_term: str, matched_alias: str) -> Optional[Dict[str, Any]]:
    exceptions = segment.get("term_exceptions", [])
    if not isinstance(exceptions, list):
        return None
    accepted = {source_term.casefold(), matched_alias.casefold()}
    for item in exceptions:
        if not isinstance(item, dict):
            continue
        name = item.get("source_term")
        reason = item.get("reason")
        if (
            isinstance(name, str)
            and name.casefold() in accepted
            and isinstance(reason, str)
            and reason.strip()
        ):
            return item
    return None


def parse_contract(contract: Any) -> Dict[str, Any]:
    """Return field -> schema object or JSON type for common output_contract shapes."""
    fields: Dict[str, Any] = {}
    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, str) and item:
                fields[item] = None
            elif isinstance(item, dict):
                name = next(
                    (item.get(key) for key in ("name", "field", "key", "id") if item.get(key)),
                    None,
                )
                if isinstance(name, str):
                    fields[name] = item
        return fields
    if not isinstance(contract, dict):
        return fields
    if isinstance(contract.get("properties"), dict):
        for name, specification in contract["properties"].items():
            fields[name] = specification
        return fields
    if "fields" in contract and not (
        isinstance(contract["fields"], dict) and "type" in contract["fields"]
    ):
        return parse_contract(contract["fields"])
    metadata = {"$schema", "title", "description", "type", "required", "additionalProperties"}
    for name, specification in contract.items():
        if name in metadata:
            continue
        if isinstance(specification, dict):
            fields[name] = specification
        elif isinstance(specification, str) and specification in {
            "object",
            "array",
            "string",
            "number",
            "integer",
            "boolean",
            "null",
        }:
            fields[name] = specification
        else:
            fields[name] = None
    return fields


def matches_json_type(value: Any, expected: Any) -> bool:
    if expected is None:
        return True
    if isinstance(expected, list):
        return any(matches_json_type(value, item) for item in expected)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def validate_contract_value(
    value: Any, specification: Any, path: str, errors: List[Dict[str, Any]]
) -> None:
    if isinstance(specification, str):
        if specification in {"object", "array", "string", "number", "integer", "boolean", "null"}:
            if not matches_json_type(value, specification):
                add_issue(errors, "output_contract", f"{path} 的类型应为 {specification}")
        return
    if not isinstance(specification, dict):
        return
    expected_type = specification.get("type")
    if expected_type is not None and not matches_json_type(value, expected_type):
        add_issue(
            errors,
            "output_contract",
            f"{path} 的类型应为 {expected_type}，实际为 {type(value).__name__}",
        )
        return
    if "const" in specification and value != specification["const"]:
        add_issue(errors, "output_contract", f"{path} 不等于合同 const")
    if "enum" in specification:
        allowed = specification["enum"]
        if not isinstance(allowed, list):
            add_issue(errors, "output_contract", f"{path} 的 enum 定义不是数组")
        elif value not in allowed:
            add_issue(errors, "output_contract", f"{path} 的值不在合同 enum 中")
    if isinstance(value, dict):
        required = specification.get("required", [])
        if not isinstance(required, list) or not all(isinstance(item, str) for item in required):
            add_issue(errors, "output_contract", f"{path}.required 必须为字符串数组")
            required = []
        for name in required:
            if name not in value:
                add_issue(errors, "output_contract", f"{path} 缺少嵌套必填字段 {name}")
        properties = specification.get("properties", {})
        if not isinstance(properties, dict):
            add_issue(errors, "output_contract", f"{path}.properties 必须为对象")
            properties = {}
        for name, nested in properties.items():
            if name in value:
                validate_contract_value(value[name], nested, f"{path}.{name}", errors)
    if isinstance(value, list) and "items" in specification:
        for index, item in enumerate(value):
            validate_contract_value(item, specification["items"], f"{path}[{index}]", errors)


def unique_strings(items: Iterable[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def markdown_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def locator_text(locator: Dict[str, Any]) -> str:
    parts = []
    pages = locator.get("pages")
    if isinstance(pages, list) and pages:
        parts.append("pp. " + ", ".join(str(page) for page in pages))
    if locator.get("section"):
        parts.append("§ " + str(locator["section"]))
    if locator.get("paragraph") is not None:
        parts.append("¶ " + str(locator["paragraph"]))
    if locator.get("field"):
        parts.append("field " + str(locator["field"]))
    return " · ".join(parts) if parts else "定位未提供"


def alignment_text(alignment: Dict[str, Any]) -> str:
    return "；".join(
        f"{source} → {', '.join(map(str, targets)) if isinstance(targets, list) else str(targets)}"
        for source, targets in alignment.items()
    )


def render_bilingual(
    case_id: str,
    status: str,
    sources: List[Dict[str, Any]],
    segments: List[Dict[str, Any]],
    entries: List[Dict[str, Any]],
    uncertainty: List[str],
) -> str:
    lines = [
        "# 科研文献双语对照",
        "",
        f"- Case ID：`{case_id}`",
        f"- 运行状态：`{status}`",
        "- 说明：段号和句号均指向源文；公式、数字及引用按源文核对。",
        "",
        "## 来源",
        "",
    ]
    for source in sources:
        lines.append(f"- `{source['path']}`；SHA-256：`{source['sha256']}`")
    lines.extend(
        [
            "",
            "## 术语表",
            "",
            "| 源术语 | 锁定译名 | 语义 | 状态 | 证据段 | 依据 |",
            "|---|---|---|---|---|---|",
        ]
    )
    if not entries:
        lines.append("| 未建立 | — | — | — | — | 当前材料未识别出需锁定术语 |")
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        lines.append(
            "| {source} | {target} | {sense} | {status} | {evidence} | {rationale} |".format(
                source=markdown_cell(entry.get("source_term", "")),
                target=markdown_cell(entry.get("target_term", "")),
                sense=markdown_cell(entry.get("sense", "")),
                status=markdown_cell(entry.get("status", "")),
                evidence=markdown_cell(", ".join(string_list(entry.get("source_ids")))),
                rationale=markdown_cell(entry.get("rationale", "")),
            )
        )
    lines.extend(["", "## 逐段对照", ""])
    for segment in segments:
        segment_id = str(segment.get("id", "UNKNOWN"))
        locator = segment.get("locator") if isinstance(segment.get("locator"), dict) else {}
        lines.extend(
            [
                f"### {segment_id} · {segment.get('kind', 'other')} · {locator_text(locator)}",
                "",
                "**Source / 原文**",
                "",
                str(segment.get("source", "")),
                "",
                "**Target / 译文**",
                "",
            ]
        )
        translation = segment.get("translation")
        if segment.get("status") == "translated" and isinstance(translation, str) and translation.strip():
            lines.append(translation)
        else:
            lines.append("【未译；见本段不确定性】")
        alignment = segment.get("alignment") if isinstance(segment.get("alignment"), dict) else {}
        lines.extend(
            [
                "",
                f"**句级对应**：{alignment_text(alignment) or '未建立'}",
                "",
                f"**译法依据**：{segment.get('rationale') or '未提供'}",
                "",
            ]
        )
        segment_uncertainty = string_list(segment.get("uncertainty"))
        if segment_uncertainty:
            lines.extend(["**不确定性**：" + "；".join(segment_uncertainty), ""])
    lines.extend(["## 汇总不确定性", ""])
    if uncertainty:
        lines.extend(f"- {item}" for item in uncertainty)
    else:
        lines.append("- 无已记录的未解决项。")
    lines.append("")
    return "\n".join(lines)


def audit_segments(
    segments: List[Dict[str, Any]], entries: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    unresolved: List[str] = []
    seen_ids = set()

    for index, segment in enumerate(segments, start=1):
        raw_id = segment.get("id")
        segment_id = raw_id if isinstance(raw_id, str) and raw_id.strip() else f"line-{index}"
        if not isinstance(raw_id, str) or not raw_id.strip():
            add_issue(errors, "segment_id", "段号缺失或不是非空字符串", segment_id)
        elif raw_id in seen_ids:
            add_issue(errors, "segment_id", "段号重复", raw_id)
        else:
            seen_ids.add(raw_id)

        kind = segment.get("kind")
        if not isinstance(kind, str) or kind not in ALLOWED_KINDS:
            add_issue(errors, "kind", f"未知或缺失的段类型：{kind!r}", segment_id)
        locator = segment.get("locator")
        if not isinstance(locator, dict) or not any(
            locator.get(key) is not None for key in ("pages", "section", "paragraph", "field")
        ):
            add_issue(errors, "locator", "缺少页码、章节、段落或字段定位", segment_id)
        elif "pages" in locator:
            pages = locator["pages"]
            if not isinstance(pages, list) or not pages or not all(
                isinstance(page, int) and not isinstance(page, bool) and page > 0 for page in pages
            ):
                add_issue(errors, "locator", "pages 必须为正整数数组", segment_id)

        source = segment.get("source")
        if not isinstance(source, str) or not source.strip():
            add_issue(errors, "source", "源文为空或不是字符串", segment_id)
            source = ""
        status = segment.get("status")
        if not isinstance(status, str) or status not in ALLOWED_SEGMENT_STATUS:
            add_issue(errors, "status", f"未知或缺失的段状态：{status!r}", segment_id)
            status = "pending"
        segment_uncertainty = string_list(segment.get("uncertainty"))
        if not isinstance(segment.get("uncertainty"), list) or not all(
            isinstance(item, str) for item in segment.get("uncertainty", [])
        ):
            add_issue(errors, "uncertainty", "uncertainty 必须为字符串数组", segment_id)
        for item in segment_uncertainty:
            unresolved.append(f"{segment_id}：{item}")

        translation = segment.get("translation")
        if translation is None:
            translation = ""
        if not isinstance(translation, str):
            add_issue(errors, "translation", "译文必须为字符串", segment_id)
            translation = ""

        term_exceptions = segment.get("term_exceptions", [])
        if not isinstance(term_exceptions, list):
            add_issue(errors, "term_exceptions", "term_exceptions 必须为对象数组", segment_id)
        else:
            for exception in term_exceptions:
                if not isinstance(exception, dict):
                    add_issue(errors, "term_exceptions", "术语例外必须为对象", segment_id)
                    continue
                if not isinstance(exception.get("source_term"), str) or not isinstance(exception.get("reason"), str) or not exception.get("reason", "").strip():
                    add_issue(errors, "term_exceptions", "术语例外必须含 source_term 和非空 reason", segment_id)
                if "reviewed" in exception and not isinstance(exception["reviewed"], bool):
                    add_issue(errors, "term_exceptions", "术语例外 reviewed 必须为布尔值", segment_id)

        if status != "translated":
            if translation.strip():
                add_issue(errors, "translation", "非 translated 段含有未核验草稿；双语主稿不得将其作为正式译文", segment_id)
            if not segment_uncertainty:
                message = f"{segment_id}：段状态为 {status}，但未说明未完成原因。"
                unresolved.append(message)
                add_issue(warnings, "incomplete_reason", message, segment_id)
            continue
        if not translation.strip():
            add_issue(errors, "translation", "已标记 translated 但译文为空", segment_id)
            continue
        rationale = segment.get("rationale")
        if not isinstance(rationale, str) or not rationale.strip():
            add_issue(errors, "rationale", "已译段缺少译法依据", segment_id)

        source_markers = marker_ids(source, "S")
        target_markers = marker_ids(translation, "T")
        if not source_markers or len(source_markers) != len(set(source_markers)):
            add_issue(errors, "sentence_markers", "源句号为缺失或重复", segment_id)
        if not target_markers or len(target_markers) != len(set(target_markers)):
            add_issue(errors, "sentence_markers", "译文句号为缺失或重复", segment_id)
        alignment = segment.get("alignment")
        if not isinstance(alignment, dict):
            add_issue(errors, "alignment", "alignment 必须为对象", segment_id)
            alignment = {}
        if set(alignment) != set(source_markers):
            add_issue(errors, "alignment", "alignment 键未恰好覆盖全部源句号", segment_id)
        aligned_targets: List[str] = []
        for source_marker, targets in alignment.items():
            if not isinstance(targets, list) or not targets or not all(
                isinstance(target, str) for target in targets
            ):
                add_issue(errors, "alignment", f"{source_marker} 的目标句号必须为非空字符串数组", segment_id)
            else:
                aligned_targets.extend(targets)
        if set(aligned_targets) != set(target_markers):
            add_issue(errors, "alignment", "目标句号未恰好覆盖全部译文句号", segment_id)
        for source_marker, targets in alignment.items():
            if isinstance(targets, list) and len(targets) != len(set(targets)):
                add_issue(errors, "alignment", f"{source_marker} 内重复映射同一目标句号", segment_id)

        audit_token_family(segment_id, "numbers", source, translation, NUMBER_RE.findall, errors)
        audit_token_family(segment_id, "citations", source, translation, CITATION_RE.findall, errors, normalize=True)
        audit_token_family(segment_id, "math", source, translation, MATH_RE.findall, errors)
        audit_token_family(segment_id, "units", source, translation, UNIT_RE.findall, errors, normalize=True)
        audit_token_family(segment_id, "superscripts", source, translation, SUPERSCRIPT_RE.findall, errors)

        protected = segment.get("protected", [])
        if not isinstance(protected, list):
            add_issue(errors, "protected", "protected 必须为字符串数组", segment_id)
            protected = []
        for token in protected:
            if not isinstance(token, str) or not token:
                add_issue(errors, "protected", "受保护 token 必须为非空字符串", segment_id)
                continue
            if token not in source:
                add_issue(errors, "protected", "受保护 token 不在源文中", segment_id, token)
            if token not in translation:
                add_issue(errors, "protected", "译文未逐字保留受保护 token", segment_id, token)

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            source_term = entry.get("source_term")
            target_term = entry.get("target_term")
            if not isinstance(source_term, str) or not isinstance(target_term, str):
                continue
            aliases = [source_term] + string_list(entry.get("aliases"))
            matched = next((alias for alias in aliases if contains_term(source, alias)), None)
            if matched is None or target_term.casefold() in translation.casefold():
                continue
            exception = exception_for(segment, source_term, matched)
            if exception:
                if exception.get("reviewed") is not True:
                    message = f"{segment_id}：术语 {source_term} 的例外尚未复核：{exception.get('reason', '')}"
                    unresolved.append(message)
                    add_issue(warnings, "term_exception", message, segment_id, matched)
            else:
                add_issue(
                    errors,
                    "terminology",
                    f"源文含 {matched!r}，译文未使用锁定译名 {target_term!r}；如属合理省略须记录例外",
                    segment_id,
                    matched,
                )
    return errors, warnings, unresolved


def audit_glossary(
    glossary: Dict[str, Any], segment_ids: set
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str], List[Dict[str, Any]], List[Dict[str, Any]]]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    unresolved: List[str] = []
    entries = glossary.get("entries")
    changes = glossary.get("changes", [])
    if not isinstance(entries, list):
        add_issue(errors, "glossary", "glossary.entries 必须为数组")
        entries = []
    if not isinstance(changes, list):
        add_issue(errors, "glossary", "glossary.changes 必须为数组")
        changes = []

    seen_terms = set()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            add_issue(errors, "glossary", f"术语条目 {index} 必须为对象")
            continue
        source_term = entry.get("source_term")
        target_term = entry.get("target_term")
        sense = entry.get("sense", "")
        if not isinstance(source_term, str) or not source_term.strip():
            add_issue(errors, "glossary", f"术语条目 {index} 缺少 source_term")
            continue
        if not isinstance(target_term, str) or not target_term.strip():
            add_issue(errors, "glossary", f"术语 {source_term} 缺少 target_term")
        key = (source_term.casefold(), str(sense).casefold())
        if key in seen_terms:
            add_issue(errors, "glossary", f"同一语义的源术语重复：{source_term}")
        seen_terms.add(key)
        status = entry.get("status")
        if not isinstance(status, str) or status not in ALLOWED_TERM_STATUS:
            add_issue(errors, "glossary", f"术语 {source_term} 的 status 无效")
        elif status == "provisional":
            message = f"术语 {source_term} 仍为 provisional，需要人工确认译名。"
            unresolved.append(message)
            add_issue(warnings, "provisional_term", message, token=source_term)
        if not isinstance(entry.get("rationale"), str) or not entry.get("rationale", "").strip():
            add_issue(errors, "glossary", f"术语 {source_term} 缺少译名依据")
        aliases = entry.get("aliases", [])
        if not isinstance(aliases, list) or not all(isinstance(alias, str) for alias in aliases):
            add_issue(errors, "glossary", f"术语 {source_term} 的 aliases 必须为字符串数组")
        source_ids_value = entry.get("source_ids")
        if not isinstance(source_ids_value, list) or not all(isinstance(item, str) for item in source_ids_value):
            add_issue(errors, "glossary", f"术语 {source_term} 的 source_ids 必须为字符串数组")
        source_ids = string_list(source_ids_value)
        if not source_ids:
            add_issue(errors, "glossary", f"术语 {source_term} 缺少证据段号")
        unknown = sorted(set(source_ids) - segment_ids)
        if unknown:
            add_issue(errors, "glossary", f"术语 {source_term} 引用了不存在的段号：{unknown}")

    for index, change in enumerate(changes, start=1):
        if not isinstance(change, dict):
            add_issue(errors, "change_records", f"术语变更 {index} 必须为对象")
            continue
        for field in ("source_term", "old_target", "new_target", "reason"):
            if not isinstance(change.get(field), str) or not change.get(field, "").strip():
                add_issue(errors, "change_records", f"术语变更 {index} 缺少 {field}")
        updated_value = change.get("updated_segment_ids")
        if not isinstance(updated_value, list) or not all(isinstance(item, str) for item in updated_value):
            add_issue(errors, "change_records", f"术语变更 {index} 的 updated_segment_ids 必须为字符串数组")
        updated = string_list(updated_value)
        if not updated:
            add_issue(errors, "change_records", f"术语变更 {index} 必须列出至少一个已回填段号")
        unknown = sorted(set(updated) - segment_ids)
        if unknown:
            add_issue(errors, "change_records", f"术语变更 {index} 引用了不存在的段号：{unknown}")
        if change.get("old_target") and change.get("old_target") == change.get("new_target"):
            add_issue(warnings, "change_records", f"术语变更 {index} 的旧译名与新译名相同")
    return errors, warnings, unresolved, entries, changes


REVIEW_CHECKS = {"terminology", "anaphora", "negation", "qualification", "causality", "cross_references"}


def audit_coverage_and_review(
    base: Dict[str, Any], segments: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str], Dict[str, Any], Dict[str, Any]]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    unresolved: List[str] = []
    coverage_value = base.get("coverage")
    coverage = dict(coverage_value) if isinstance(coverage_value, dict) else {}
    if not isinstance(coverage_value, dict):
        message = "缺少 coverage：无法核对任务页码、预期段数、阅读顺序和排除块。"
        unresolved.append(message)
        add_issue(warnings, "coverage", message)
    else:
        if not isinstance(coverage.get("scope"), str) or not coverage.get("scope", "").strip():
            message = "coverage.scope 未说明实际翻译范围。"
            unresolved.append(message)
            add_issue(warnings, "coverage", message)
        expected = coverage.get("expected_segments")
        if not isinstance(expected, int) or isinstance(expected, bool) or expected < 1:
            add_issue(errors, "coverage", "coverage.expected_segments 必须为正整数")
        elif expected != len(segments):
            add_issue(errors, "coverage", f"预期源段数 {expected} 与实际清单段数 {len(segments)} 不一致")
        pages = coverage.get("pages_in_scope")
        if not isinstance(pages, list) or not all(
            isinstance(page, int) and not isinstance(page, bool) and page > 0 for page in pages
        ):
            add_issue(errors, "coverage", "coverage.pages_in_scope 必须为正整数页码数组；无页码文本可用空数组")
            pages = []
        excluded = coverage.get("excluded_blocks", [])
        if not isinstance(excluded, list):
            add_issue(errors, "coverage", "coverage.excluded_blocks 必须为对象数组")
            excluded = []
        excluded_pages = set()
        for index, block in enumerate(excluded, start=1):
            if not isinstance(block, dict):
                add_issue(errors, "coverage", f"排除块 {index} 必须为对象")
                continue
            if not isinstance(block.get("reason"), str) or not block.get("reason", "").strip():
                add_issue(errors, "coverage", f"排除块 {index} 缺少 reason")
            block_pages = block.get("pages")
            if not isinstance(block_pages, list) or not block_pages or not all(
                isinstance(page, int) and not isinstance(page, bool) and page > 0 for page in block_pages
            ):
                add_issue(errors, "coverage", f"排除块 {index} 的 pages 必须为正整数数组")
            else:
                excluded_pages.update(block_pages)
        segment_pages = set()
        for segment in segments:
            locator = segment.get("locator")
            if not isinstance(locator, dict) or not isinstance(locator.get("pages"), list):
                continue
            segment_pages.update(
                page for page in locator["pages"] if isinstance(page, int) and not isinstance(page, bool)
            )
        covered_pages = segment_pages | excluded_pages
        missing_pages = sorted(set(pages) - covered_pages)
        extra_pages = sorted(covered_pages - set(pages))
        if missing_pages:
            add_issue(errors, "coverage", f"任务页码未被任何源段或有依据的排除块覆盖：{missing_pages}")
        if extra_pages:
            add_issue(errors, "coverage", f"源段或排除块超出任务页码范围：{extra_pages}")
        coverage["covered_pages"] = sorted(covered_pages)
        if coverage.get("reading_order_checked") is not True:
            message = "跨页、跨栏阅读顺序尚未确认。"
            unresolved.append(message)
            add_issue(warnings, "coverage", message)

    review_value = base.get("semantic_review")
    review = dict(review_value) if isinstance(review_value, dict) else {}
    has_translated = any(segment.get("status") == "translated" for segment in segments)
    if has_translated:
        if not isinstance(review_value, dict) or review.get("completed") is not True:
            message = "已有译文但 semantic_review.completed 尚未确认为 true。"
            unresolved.append(message)
            add_issue(warnings, "semantic_review", message)
        reviewed_value = review.get("reviewed_segment_ids")
        if not isinstance(reviewed_value, list) or not all(isinstance(item, str) for item in reviewed_value):
            add_issue(errors, "semantic_review", "reviewed_segment_ids 必须为字符串数组")
            reviewed_value = []
        expected_review = {
            segment.get("id")
            for segment in segments
            if segment.get("status") == "translated" and isinstance(segment.get("id"), str)
        }
        missing_review = sorted(expected_review - set(reviewed_value))
        if missing_review:
            add_issue(errors, "semantic_review", f"以下已译段未完成语义复核：{missing_review}")
        checks = set(string_list(review.get("checks")))
        not_applicable = set(string_list(review.get("not_applicable", [])))
        missing_checks = sorted(REVIEW_CHECKS - checks - not_applicable)
        if missing_checks:
            message = f"语义复核未覆盖检查项：{missing_checks}"
            unresolved.append(message)
            add_issue(warnings, "semantic_review", message)
    return errors, warnings, unresolved, coverage, review


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path, help="实际 case.json")
    parser.add_argument("--segments", required=True, type=Path, help="段落级 JSONL")
    parser.add_argument("--glossary", required=True, type=Path, help="术语表 JSON")
    parser.add_argument("--result-base", type=Path, help="含原始合同字段的 JSON 对象")
    parser.add_argument("--source", required=True, action="append", type=Path, help="实际阅读材料，可重复")
    parser.add_argument("--output-dir", required=True, type=Path, help="最终输出目录")
    args = parser.parse_args(argv)

    try:
        case = read_json(args.case)
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError("case.json 缺少非空字符串 case_id")
        segments = read_jsonl(args.segments)
        glossary = read_json(args.glossary)
        base = read_json(args.result_base) if args.result_base else {}
        source_info = [file_info(path) for path in args.source]
        input_manifest = {
            "case": file_info(args.case),
            "segments": file_info(args.segments),
            "glossary": file_info(args.glossary),
            "sources": source_info,
        }
        if args.result_base:
            input_manifest["result_base"] = file_info(args.result_base)
    except InputError as exc:
        print(f"输入错误：{exc}", file=sys.stderr)
        return 1

    segment_ids = {segment.get("id") for segment in segments if isinstance(segment.get("id"), str)}
    glossary_errors, glossary_warnings, glossary_unresolved, entries, changes = audit_glossary(
        glossary, segment_ids
    )
    segment_errors, segment_warnings, segment_unresolved = audit_segments(segments, entries)
    coverage_errors, coverage_warnings, coverage_unresolved, coverage, semantic_review = audit_coverage_and_review(
        base, segments
    )
    errors = glossary_errors + segment_errors + coverage_errors
    warnings = glossary_warnings + segment_warnings + coverage_warnings

    result = dict(base)
    if "case_id" in result and result["case_id"] != case_id:
        add_issue(errors, "case_id", "result-base 与 case.json 的 case_id 不一致")
    result["case_id"] = case_id
    result["translation"] = segments
    result["glossary"] = entries
    result["sources"] = source_info
    result["coverage"] = coverage
    result["semantic_review"] = semantic_review
    result.setdefault("artifacts", {})
    if not isinstance(result["artifacts"], dict):
        add_issue(errors, "artifacts", "artifacts 必须为对象")
        result["artifacts"] = {}
    result["artifacts"].update(
        {
            "bilingual_markdown": "bilingual.md",
            "structured_translation": "translation.json",
            "audit": "audit.json",
        }
    )

    base_uncertainty = result.get("uncertainty", [])
    result.setdefault("uncertainty", [])
    result.setdefault("status", "partial")
    result.setdefault("status_reason", "")
    result.setdefault("audit_summary", {})
    if not isinstance(base_uncertainty, list) or not all(isinstance(item, str) for item in base_uncertainty):
        add_issue(errors, "uncertainty", "result-base 的 uncertainty 必须为字符串数组")
        base_uncertainty = []
    base_changes = result.get("change_records", [])
    if not isinstance(base_changes, list) or not all(
        isinstance(item, dict) and any(item.get(key) for key in ("reason", "description", "action"))
        for item in base_changes
    ):
        add_issue(errors, "change_records", "result-base 的 change_records 必须为含 reason、description 或 action 的对象数组")
        base_changes = []
    result["change_records"] = base_changes + changes
    result["input_manifest"] = input_manifest

    unresolved = unique_strings(base_uncertainty + glossary_unresolved + segment_unresolved + coverage_unresolved)
    translated_count = sum(segment.get("status") == "translated" for segment in segments)
    untranslated_count = sum(segment.get("status") == "untranslated" for segment in segments)
    if not errors and not warnings and not unresolved and translated_count == len(segments):
        status = "success"
        status_reason = "全部源段已翻译，确定性检查通过，且没有记录的未解决项。"
    elif (
        translated_count == 0
        and untranslated_count == len(segments)
        and not errors
        and not warnings
        and unresolved
    ):
        status = "unable_to_determine"
        status_reason = "所有源段均因已记录的原文或语义问题无法可靠翻译。"
    else:
        status = "partial"
        status_reason = "仍有未译段、核验问题或未解决项；详见 uncertainty 与 audit.json。"
    result["status"] = status
    result["status_reason"] = status_reason

    issue_uncertainty = [
        "核验错误" + (f" {item['segment_id']}" if item.get("segment_id") else "") + f"：{item['message']}"
        for item in errors
    ] + [
        "人工确认" + (f" {item['segment_id']}" if item.get("segment_id") else "") + f"：{item['message']}"
        for item in warnings
    ]
    result["uncertainty"] = unique_strings(unresolved + issue_uncertainty)

    summary = {
        "segments_total": len(segments),
        "segments_translated": translated_count,
        "segments_pending": sum(segment.get("status") == "pending" for segment in segments),
        "segments_untranslated": untranslated_count,
        "glossary_entries": len(entries),
        "glossary_locked": sum(entry.get("status") == "locked" for entry in entries if isinstance(entry, dict)),
        "source_sentences": sum(len(marker_ids(str(segment.get("source", "")), "S")) for segment in segments),
        "target_sentences": sum(len(marker_ids(str(segment.get("translation", "")), "T")) for segment in segments),
        "errors": len(errors),
        "warnings": len(warnings),
    }
    result["audit_summary"] = summary

    contract_error_start = len(errors)
    contract = case.get("output_contract")
    contract_fields = parse_contract(contract)
    if contract is not None and not isinstance(contract, (dict, list)):
        add_issue(errors, "output_contract", "不支持的 output_contract 顶层类型")
    if isinstance(contract, dict):
        required_top = contract.get("required", [])
        if isinstance(required_top, list):
            for field in required_top:
                if isinstance(field, str) and field not in result:
                    add_issue(errors, "output_contract", f"缺少合同必填字段：{field}")
        elif required_top:
            add_issue(errors, "output_contract", "合同 required 必须为字符串数组")
    for field, specification in contract_fields.items():
        if field not in result:
            add_issue(errors, "output_contract", f"缺少原始 output_contract 字段：{field}")
        else:
            validate_contract_value(result[field], specification, field, errors)
    if len(errors) > contract_error_start:
        status = "partial"
        result["status"] = status
        result["status_reason"] = "原始 output_contract 未满足；详见 uncertainty 与 audit.json。"
        contract_uncertainty = [
            "核验错误" + (f" {item['segment_id']}" if item.get("segment_id") else "") + f"：{item['message']}"
            for item in errors[contract_error_start:]
        ]
        result["uncertainty"] = unique_strings(result["uncertainty"] + contract_uncertainty)

    summary["errors"] = len(errors)
    summary["warnings"] = len(warnings)
    result["audit_summary"] = summary
    audit = {
        "schema_version": "literature-translation-audit/v1",
        "tool_version": VERSION,
        "case_id": case_id,
        "status": status,
        "summary": summary,
        "errors": errors,
        "warnings": warnings,
        "input_manifest": input_manifest,
        "semantic_review_completed": semantic_review.get("completed") is True,
        "semantic_review_required": translated_count > 0 and semantic_review.get("completed") is not True,
    }
    structured = {
        "case_id": case_id,
        "status": status,
        "translation": result["translation"],
        "glossary": result["glossary"],
        "sources": result["sources"],
        "coverage": coverage,
        "semantic_review": semantic_review,
        "uncertainty": result["uncertainty"],
        "change_records": result["change_records"],
        "input_manifest": input_manifest,
    }
    bilingual = render_bilingual(
        case_id, status, source_info, segments, entries, result["uncertainty"]
    )

    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        write_text(args.output_dir / "bilingual.md", bilingual)
        write_json(args.output_dir / "translation.json", structured)
        write_json(args.output_dir / "audit.json", audit)
        write_json(args.output_dir / "result.json", result)
    except OSError as exc:
        print(f"输出错误：{exc}", file=sys.stderr)
        return 1

    print(json.dumps({"status": status, "summary": summary, "output_dir": str(args.output_dir)}, ensure_ascii=False))
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

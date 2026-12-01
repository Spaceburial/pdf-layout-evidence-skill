#!/usr/bin/env python3
"""Generate and audit evidence-bound bilingual scientific translations.

Only deterministic checks are automated. Semantic adequacy still requires human or
agent review against the source. No baseline-comparison or benchmark score is computed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

VERSION = "3.0.0"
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
ALLOWED_SEGMENT_STATUS = {"translated", "draft", "pending", "untranslated"}
ALLOWED_TERM_STATUS = {"locked", "provisional"}

NUMBER_VALUE = r"[+\-−]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+\-−]?\d+)?"
NUMBER_CORE = NUMBER_VALUE + r"%?"
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])" + NUMBER_CORE)
CITATION_RE = re.compile(
    r"\[\s*\d+(?:\s*(?:,|;|–|—|-)\s*\d+)*\s*\]|"
    r"\\\[\s*[ST]\d+(?:\s*(?:,|;|–|—|-)\s*[ST]?\d+)*\s*\]|"
    r"\\(?:cite|citep|citet|ref|eqref)\{[^}\n]+\}"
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
    r"kDa|Da|kHz|MHz|GHz|Hz|kPa|MPa|GPa|Pa|kV|mV|kA|mA|kW|MW|W|"
    r"kJ|MJ|J|keV|MeV|GeV|TeV|eV|min|ms|μs|µs|ns|ps|"
    r"m|K|M|L|V|A|s|h|d|%)"
)
UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_])" + NUMBER_VALUE + r"\s*" + UNIT_PATTERN + r"(?![A-Za-z])"
)
SUPERSCRIPT_RE = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+")
SENTENCE_RE = re.compile(r"(?<!\\)\[([ST]\d+)\]")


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
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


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


def sentence_texts(text: str, prefix: str) -> Dict[str, str]:
    matches = [match for match in SENTENCE_RE.finditer(text) if match.group(1).startswith(prefix)]
    result: Dict[str, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        result[match.group(1)] = text[match.end():end].strip()
    return result


def valid_marker_sequence(text: str, prefix: str) -> bool:
    markers = marker_ids(text, prefix)
    expected = [f"{prefix}{index}" for index in range(1, len(markers) + 1)]
    contents = sentence_texts(text, prefix)
    return markers == expected and bool(markers) and all(contents.get(marker, "").strip() for marker in markers)


def normalized_text(text: str) -> str:
    without_markers = re.sub(r"(?<!\\)\[S\d+\]", "", text)
    without_markers = re.sub(r"\\(\[[ST]\d+(?:\s*(?:,|;|–|—|-)\s*[ST]?\d+)*\])", r"\1", without_markers)
    return re.sub(r"\s+", " ", without_markers).strip()


def normalized_target_text(text: str) -> str:
    without_markers = re.sub(r"(?<!\\)\[T\d+\]", "", text)
    without_markers = re.sub(r"\\(\[[ST]\d+(?:\s*(?:,|;|–|—|-)\s*[ST]?\d+)*\])", r"\1", without_markers)
    return re.sub(r"\s+", " ", without_markers).strip()


def replay_source_boundary(left: str, right: str, action: str) -> Tuple[str, bool]:
    left = left.strip()
    right = right.strip()
    if action == "space":
        return left + " " + right, True
    if action == "keep-hyphen":
        return left + right, True
    if action == "dehyphenate" and re.search(r"[A-Za-z]-$", left) and re.match(r"^[a-z]", right):
        return left[:-1] + right, True
    return left + " " + right, False


def count_term(text: str, term: str) -> int:
    if not term:
        return 0
    pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
    return len(re.findall(pattern, text, flags=re.IGNORECASE))


def relevant_glossary(segment: Dict[str, Any], glossary: Dict[str, Any]) -> Dict[str, Any]:
    segment_id = segment.get("id")
    source = normalized_text(str(segment.get("source", "")))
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


def review_hash(segment: Dict[str, Any], glossary: Dict[str, Any]) -> str:
    payload = {
        "id": segment.get("id"),
        "source": segment.get("source"),
        "translation": segment.get("translation"),
        "alignment": segment.get("alignment"),
        "glossary": relevant_glossary(segment, glossary),
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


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
        expected = [re.sub(r"\s+", "", token).replace("−", "-").replace("µ", "μ") for token in expected]
        actual = [re.sub(r"\s+", "", token).replace("−", "-").replace("µ", "μ") for token in actual]
    missing, extra = counter_delta(expected, actual)
    if missing or extra:
        add_issue(
            errors,
            check,
            f"源文与译文 token 不一致；缺少={missing}，新增={extra}",
            segment_id,
        )


def order_exception_allowed(segment: Dict[str, Any], family: str) -> bool:
    exceptions = segment.get("order_exceptions", {})
    if not isinstance(exceptions, dict):
        return False
    item = exceptions.get(family)
    return isinstance(item, dict) and item.get("reviewed") is True and isinstance(item.get("reason"), str) and bool(item.get("reason", "").strip())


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
    unsupported = sorted({"$ref", "allOf", "anyOf", "oneOf", "not", "patternProperties"} & set(specification))
    if unsupported:
        add_issue(errors, "output_contract", f"{path} 含尚未支持的约束 {unsupported}，不能据此宣称完全验证")
    if isinstance(value, str):
        if isinstance(specification.get("minLength"), int) and len(value) < specification["minLength"]:
            add_issue(errors, "output_contract", f"{path} 不满足 minLength")
        if isinstance(specification.get("maxLength"), int) and len(value) > specification["maxLength"]:
            add_issue(errors, "output_contract", f"{path} 不满足 maxLength")
    if isinstance(value, list):
        if isinstance(specification.get("minItems"), int) and len(value) < specification["minItems"]:
            add_issue(errors, "output_contract", f"{path} 不满足 minItems")
        if isinstance(specification.get("maxItems"), int) and len(value) > specification["maxItems"]:
            add_issue(errors, "output_contract", f"{path} 不满足 maxItems")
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
        if specification.get("additionalProperties") is False:
            extras = sorted(set(value) - set(properties))
            if extras:
                add_issue(errors, "output_contract", f"{path} 含 additionalProperties:false 禁止的字段 {extras}")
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
        f"- 段落计数：已译 {sum(item.get('status') == 'translated' for item in segments)}；草稿 {sum(item.get('status') == 'draft' for item in segments)}；待译 {sum(item.get('status') == 'pending' for item in segments)}；无法翻译 {sum(item.get('status') == 'untranslated' for item in segments)}",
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
            "| 源术语 | 目标译名 | 语义 | 状态 | 证据段 | 依据 |",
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
        segment_status = str(segment.get("status", "pending"))
        locator = segment.get("locator") if isinstance(segment.get("locator"), dict) else {}
        lines.extend(
            [
                f"### {segment_id} · {segment.get('kind', 'other')} · {locator_text(locator)} · {segment_status}",
                "",
                "**Source / 原文**",
                "",
                str(segment.get("source", "")),
                "",
            ]
        )
        translation = segment.get("translation") if isinstance(segment.get("translation"), str) else ""
        if segment_status == "translated" and translation.strip():
            lines.extend(["**Target / 正式译文**", "", translation, ""])
        elif segment_status == "draft" and translation.strip():
            lines.extend(["**Draft / 草稿（尚未复核，不作为最终译文）**", "", translation, ""])
        else:
            label = "待翻译" if segment_status == "pending" else "无法可靠翻译"
            lines.extend([f"**{label}**", ""])
        alignment = segment.get("alignment") if isinstance(segment.get("alignment"), dict) else {}
        lines.extend(["**逐句相邻对照**", ""])
        source_sentences = sentence_texts(str(segment.get("source", "")), "S")
        target_sentences = sentence_texts(translation, "T")
        if alignment and translation.strip() and segment_status in {"translated", "draft"}:
            for source_marker, targets in alignment.items():
                target_list = [str(value) for value in targets] if isinstance(targets, list) else []
                lines.append(f"- `{source_marker} → {', '.join(target_list)}`")
                lines.append(f"  - 原文：{source_sentences.get(source_marker, '未找到源句')}")
                for target_marker in target_list:
                    lines.append(f"  - 译文 `{target_marker}`：{target_sentences.get(target_marker, '未找到译句')}")
            lines.append("")
        else:
            lines.extend(["未建立；该段不能标为完整翻译。", ""])
        lines.extend([f"**译法依据**：{segment.get('rationale') or '未提供'}", ""])
        segment_uncertainty = string_list(segment.get("uncertainty"))
        if segment_uncertainty:
            lines.extend(["**本段状态与不确定性**：" + "；".join(segment_uncertainty), ""])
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
        locator_valid = isinstance(locator, dict) and any(
            (isinstance(locator.get(key), list) and bool(locator.get(key))) or
            (isinstance(locator.get(key), str) and bool(locator.get(key).strip())) or
            (isinstance(locator.get(key), int) and not isinstance(locator.get(key), bool))
            for key in ("pages", "section", "paragraph", "field")
        )
        if not locator_valid:
            add_issue(errors, "locator", "缺少非空页码、章节、段落或字段定位", segment_id)
            locator = {}
        if isinstance(locator, dict) and "pages" in locator:
            pages = locator["pages"]
            if not isinstance(pages, list) or not pages or not all(
                isinstance(page, int) and not isinstance(page, bool) and page > 0 for page in pages
            ):
                add_issue(errors, "locator", "pages 必须为正整数数组", segment_id)

        source = segment.get("source")
        if not isinstance(source, str) or not source.strip():
            add_issue(errors, "source", "源文为空或不是字符串", segment_id)
            source = ""
        source_markers = marker_ids(source, "S")
        if not valid_marker_sequence(source, "S"):
            add_issue(errors, "sentence_markers", "源句号必须从 S1 连续递增且每句含非空文本", segment_id)
        status = segment.get("status")
        if not isinstance(status, str) or status not in ALLOWED_SEGMENT_STATUS:
            add_issue(errors, "status", f"未知或缺失的段状态：{status!r}", segment_id)
            status = "pending"
        raw_uncertainty = segment.get("uncertainty", [])
        if not isinstance(raw_uncertainty, list) or not all(isinstance(item, str) and item.strip() for item in raw_uncertainty):
            add_issue(errors, "uncertainty", "uncertainty 必须为非空字符串数组", segment_id)
        segment_uncertainty = string_list(raw_uncertainty)
        for item in segment_uncertainty:
            unresolved.append(f"{segment_id}：{item}")

        translation = segment.get("translation", "")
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
                if "occurrences" in exception and (not isinstance(exception["occurrences"], int) or isinstance(exception["occurrences"], bool) or exception["occurrences"] < 1):
                    add_issue(errors, "term_exceptions", "术语例外 occurrences 必须为正整数", segment_id)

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

        if status in {"pending", "untranslated"}:
            if translation.strip():
                add_issue(errors, "translation", "pending/untranslated 段不得含正式或草稿译文；未核验草稿应标为 draft", segment_id)
            if not segment_uncertainty:
                message = f"{segment_id}：段状态为 {status}，但未说明未完成原因。"
                unresolved.append(message)
                add_issue(warnings, "incomplete_reason", message, segment_id)
            continue
        if not translation.strip():
            add_issue(errors, "translation", f"状态为 {status} 但译文为空", segment_id)
            continue
        rationale = segment.get("rationale")
        if status == "translated" and (not isinstance(rationale, str) or not rationale.strip()):
            add_issue(errors, "rationale", "正式译文段缺少简洁译法依据", segment_id)

        target_markers = marker_ids(translation, "T")
        if not valid_marker_sequence(translation, "T"):
            add_issue(errors, "sentence_markers", "译文句号必须从 T1 连续递增且每句含非空文本", segment_id)
        alignment = segment.get("alignment")
        if not isinstance(alignment, dict):
            add_issue(errors, "alignment", "alignment 必须为对象", segment_id)
            alignment = {}
        if set(alignment) != set(source_markers):
            add_issue(errors, "alignment", "alignment 键未恰好覆盖全部源句号", segment_id)
        aligned_targets: List[str] = []
        for source_marker, targets in alignment.items():
            if not isinstance(targets, list) or not targets or not all(isinstance(target, str) for target in targets):
                add_issue(errors, "alignment", f"{source_marker} 的目标句号必须为非空字符串数组", segment_id)
            else:
                aligned_targets.extend(targets)
                if len(targets) != len(set(targets)):
                    add_issue(errors, "alignment", f"{source_marker} 内重复映射同一目标句号", segment_id)
        if set(aligned_targets) != set(target_markers):
            add_issue(errors, "alignment", "目标句号未恰好覆盖全部译文句号", segment_id)

        audit_token_family(segment_id, "numbers", source, translation, NUMBER_RE.findall, errors)
        source_numbers = NUMBER_RE.findall(source)
        target_numbers = NUMBER_RE.findall(translation)
        if Counter(source_numbers) == Counter(target_numbers) and source_numbers != target_numbers and not order_exception_allowed(segment, "numbers"):
            add_issue(errors, "number_order", "数字仅发生顺序交换；须恢复数值与对象的对应或记录明确复核例外", segment_id)
        audit_token_family(segment_id, "citations", source, translation, CITATION_RE.findall, errors, normalize=True)
        audit_token_family(segment_id, "math", source, translation, MATH_RE.findall, errors)
        audit_token_family(segment_id, "units", source, translation, UNIT_RE.findall, errors, normalize=True)
        source_units = [re.sub(r"\s+", "", item).replace("−", "-").replace("µ", "μ") for item in UNIT_RE.findall(source)]
        target_units = [re.sub(r"\s+", "", item).replace("−", "-").replace("µ", "μ") for item in UNIT_RE.findall(translation)]
        if Counter(source_units) == Counter(target_units) and source_units != target_units and not order_exception_allowed(segment, "units"):
            add_issue(errors, "unit_order", "数值单位仅发生顺序交换；须核对数值与对象的绑定", segment_id)
        audit_token_family(segment_id, "superscripts", source, translation, SUPERSCRIPT_RE.findall, errors)
        for token in protected:
            if isinstance(token, str) and token and source.count(token) != translation.count(token):
                add_issue(errors, "protected", "受保护 token 出现次数不一致", segment_id, token)

        term_source = normalized_text(source)
        term_translation = normalized_target_text(translation)
        candidates = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            source_term = entry.get("source_term")
            target_term = entry.get("target_term")
            if not isinstance(source_term, str) or not isinstance(target_term, str):
                continue
            evidence_ids = string_list(entry.get("source_ids"))
            if evidence_ids and segment_id not in evidence_ids:
                continue
            aliases = [source_term] + string_list(entry.get("aliases"))
            source_count = sum(count_term(term_source, alias) for alias in set(aliases))
            if source_count:
                candidates.append((entry, source_count))
        if not candidates:
            continue
        grouped: Dict[str, List[Any]] = {}
        for entry, source_count in candidates:
            grouped.setdefault(str(entry.get("source_term")).casefold(), []).append((entry, source_count))
        term_senses = segment.get("term_senses", {})
        if not isinstance(term_senses, dict):
            add_issue(errors, "terminology", "term_senses 必须为对象", segment_id)
            term_senses = {}
        sense_lookup = {str(key).casefold(): value for key, value in term_senses.items()}
        for group in grouped.values():
            selected = group
            if len(group) > 1:
                requested = sense_lookup.get(str(group[0][0].get("source_term")).casefold())
                selected = [item for item in group if str(item[0].get("sense", "")).casefold() == str(requested).casefold()]
                if requested is None or len(selected) != 1:
                    message = f"{segment_id}：多义术语 {group[0][0].get('source_term')} 必须在 term_senses 选择唯一义项。"
                    unresolved.append(message)
                    add_issue(warnings, "terminology_sense", message, segment_id)
                    continue
            for entry, source_count in selected:
                source_term = entry["source_term"]
                target_term = entry["target_term"]
                target_count = count_term(term_translation, target_term)
                matched_alias = next((alias for alias in [source_term] + string_list(entry.get("aliases")) if contains_term(term_source, alias)), source_term)
                exception = exception_for(segment, source_term, matched_alias)
                waived = 0
                if exception:
                    raw_waived = exception.get("occurrences", source_count)
                    waived = raw_waived if isinstance(raw_waived, int) and not isinstance(raw_waived, bool) and raw_waived > 0 else 0
                    if exception.get("reviewed") is not True:
                        message = f"{segment_id}：术语 {source_term} 的例外尚未复核：{exception.get('reason', '')}"
                        unresolved.append(message)
                        add_issue(warnings, "term_exception", message, segment_id, matched_alias)
                if target_count + waived < source_count:
                    add_issue(errors, "terminology", f"源术语 {matched_alias!r} 出现 {source_count} 次，目标译名 {target_term!r} 仅出现 {target_count} 次；合理省略须记录带次数的复核例外", segment_id, matched_alias)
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
        if not isinstance(sense, str) or not sense.strip():
            add_issue(errors, "glossary", f"术语 {source_term} 缺少非空 sense；多义词必须分义项")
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


REVIEW_CHECKS = {
    "completeness", "terminology", "anaphora", "negation", "qualification",
    "causality", "comparison", "modality", "cross_references", "number_object_relation",
}


def audit_coverage_and_review(
    base: Dict[str, Any], segments: List[Dict[str, Any]], glossary: Dict[str, Any], source_map: Optional[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str], Dict[str, Any], Dict[str, Any]]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    unresolved: List[str] = []
    out_of_scope_ids = {
        block.get("id") for block in (source_map or {}).get("blocks", [])
        if isinstance(block, dict) and block.get("in_scope") is False
    } if isinstance(source_map, dict) else set()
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
        page_reviews = coverage.get("page_reviews", [])
        if not isinstance(page_reviews, list):
            add_issue(errors, "coverage", "coverage.page_reviews 必须为对象数组")
            page_reviews = []
        for index, page_review in enumerate(page_reviews, 1):
            if not isinstance(page_review, dict):
                add_issue(errors, "coverage", f"页面核验 {index} 必须为对象")
                continue
            if page_review.get("resolved") is not True:
                message = f"页面 {page_review.get('document_id')}:{page_review.get('page')} 尚无文字层核验结论：{page_review.get('reason', '')}"
                unresolved.append(message)
                add_issue(warnings, "page_review", message)
            elif page_review.get("resolution") not in {"blank_page", "visual_content_accounted", "ocr_text_added"} or not isinstance(page_review.get("evidence"), str) or not page_review.get("evidence", "").strip():
                add_issue(errors, "coverage", f"已解决页面 {page_review.get('page')} 必须含 resolution 与非空 evidence")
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
            if block.get("source_block_id") in out_of_scope_ids:
                continue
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
    reviewed_value = review.get("reviewed_segment_ids", [])
    if not isinstance(reviewed_value, list) or not all(isinstance(item, str) and item for item in reviewed_value):
        add_issue(errors, "semantic_review", "reviewed_segment_ids 必须为非空字符串数组")
        reviewed_value = []
    if len(reviewed_value) != len(set(reviewed_value)):
        add_issue(errors, "semantic_review", "reviewed_segment_ids 不得重复")
    expected_review = {
        segment.get("id") for segment in segments
        if segment.get("status") == "translated" and isinstance(segment.get("id"), str)
    }
    unknown_review = sorted(set(reviewed_value) - expected_review)
    if unknown_review:
        add_issue(errors, "semantic_review", f"复核记录含未知或非正式译文段号：{unknown_review}")
    hashes = review.get("reviewed_segment_hashes", {})
    if not isinstance(hashes, dict):
        add_issue(errors, "semantic_review", "reviewed_segment_hashes 必须为对象")
        hashes = {}
    current_hashes = {
        segment["id"]: review_hash(segment, glossary) for segment in segments
        if segment.get("status") == "translated" and isinstance(segment.get("id"), str)
    }
    stale = sorted(key for key in set(hashes) & set(current_hashes) if hashes.get(key) != current_hashes[key])
    if has_translated and review.get("completed") is not True:
        message = "已有正式译文但语义复核尚未完成；当前结果只能作为部分交付。"
        unresolved.append(message)
        add_issue(warnings, "semantic_review", message)
    if stale:
        message = f"以下段在复核后修改了译文、对齐或术语表，旧复核已失效：{stale}"
        unresolved.append(message)
        if review.get("completed") is True:
            add_issue(errors, "semantic_review", message)
        else:
            add_issue(warnings, "semantic_review", message)
    if has_translated and review.get("completed") is True:
        missing_review = sorted(expected_review - set(reviewed_value))
        if missing_review:
            add_issue(errors, "semantic_review", f"以下已译段未完成语义复核：{missing_review}")
        missing_hashes = sorted(expected_review - set(hashes))
        if missing_hashes:
            add_issue(errors, "semantic_review", f"以下已译段缺少内容哈希复核记录：{missing_hashes}")
        if set(reviewed_value) != set(hashes):
            add_issue(errors, "semantic_review", "reviewed_segment_ids 与 reviewed_segment_hashes 的键集合不一致")
        checks_value = review.get("checks")
        na_value = review.get("not_applicable", [])
        if not isinstance(checks_value, list) or not all(isinstance(item, str) for item in checks_value):
            add_issue(errors, "semantic_review", "checks 必须为字符串数组")
            checks_value = []
        if not isinstance(na_value, list) or not all(isinstance(item, str) for item in na_value):
            add_issue(errors, "semantic_review", "not_applicable 必须为字符串数组")
            na_value = []
        checks = set(checks_value)
        not_applicable = set(na_value)
        overlap = sorted(checks & not_applicable)
        if overlap:
            add_issue(errors, "semantic_review", f"checks 与 not_applicable 不得重叠：{overlap}")
        missing_checks = sorted(REVIEW_CHECKS - checks - not_applicable)
        if missing_checks:
            message = f"语义复核未覆盖检查项：{missing_checks}"
            unresolved.append(message)
            add_issue(warnings, "semantic_review", message)
    return errors, warnings, unresolved, coverage, review


def audit_source_map(
    source_map: Optional[Dict[str, Any]],
    segments: List[Dict[str, Any]],
    coverage: Dict[str, Any],
    case_id: str,
    source_info: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []
    unresolved: List[str] = []
    if not isinstance(source_map, dict):
        message = "未提供 source-map.json；只能做自报覆盖检查，不能宣称源块闭环完整。"
        unresolved.append(message)
        add_issue(warnings, "source_map", message)
        return errors, warnings, unresolved
    if source_map.get("schema_version") not in {"literature-translation-source-map/v2", "literature-translation-source-map/v3"}:
        add_issue(errors, "source_map", "source-map schema_version 必须为 literature-translation-source-map/v2 或 v3")
    if source_map.get("case_id") != case_id:
        add_issue(errors, "source_map", "source-map 与 case.json 的 case_id 不一致")
    blocks_value = source_map.get("blocks")
    if not isinstance(blocks_value, list) or not blocks_value:
        add_issue(errors, "source_map", "source-map.blocks 必须为非空数组")
        return errors, warnings, unresolved
    blocks: Dict[str, Dict[str, Any]] = {}
    for index, block in enumerate(blocks_value, 1):
        if not isinstance(block, dict) or not isinstance(block.get("id"), str) or not block.get("id", "").strip():
            add_issue(errors, "source_map", f"源块 {index} 缺少非空 id")
            continue
        block_id = block["id"]
        if block_id in blocks:
            add_issue(errors, "source_map", f"源块 id 重复：{block_id}")
            continue
        if not isinstance(block.get("text"), str) or not block.get("text", "").strip():
            add_issue(errors, "source_map", f"源块 {block_id} 缺少 text")
        expected_hash = hashlib.sha256(re.sub(r"\s+", " ", str(block.get("text", ""))).strip().encode("utf-8")).hexdigest()
        if block.get("text_sha256") != expected_hash:
            add_issue(errors, "source_map", f"源块 {block_id} 的规范化文本哈希不匹配")
        blocks[block_id] = block
    required = {key for key, block in blocks.items() if block.get("in_scope") is True}
    out_of_scope = {key for key, block in blocks.items() if block.get("in_scope") is False}
    if not required:
        add_issue(errors, "source_map", "没有 in_scope=true 的源块")
    used: Dict[str, str] = {}
    translated_used = set()
    for segment in segments:
        segment_id = str(segment.get("id", "UNKNOWN"))
        ids_value = segment.get("source_block_ids")
        if not isinstance(ids_value, list) or not ids_value or not all(isinstance(item, str) and item for item in ids_value):
            add_issue(errors, "source_map", f"段 {segment_id} 必须含非空 source_block_ids 字符串数组", segment_id)
            continue
        if len(ids_value) != len(set(ids_value)):
            add_issue(errors, "source_map", f"段 {segment_id} 内源块 id 重复", segment_id)
        if segment.get("status") == "translated":
            translated_used.update(item for item in ids_value if item in blocks)
        for block_id in ids_value:
            block = blocks.get(block_id)
            if block is None:
                add_issue(errors, "source_map", f"段 {segment_id} 引用未知源块 {block_id}", segment_id)
                continue
            if block_id in out_of_scope:
                add_issue(errors, "source_map", f"段 {segment_id} 不应翻译任务范围外源块 {block_id}", segment_id)
            if block_id in used:
                add_issue(errors, "source_map", f"源块 {block_id} 同时分配给 {used[block_id]} 与 {segment_id}", segment_id)
            else:
                used[block_id] = segment_id
        known = [blocks[item] for item in ids_value if item in blocks]
        if known:
            operations = segment.get("boundary_operations", [])
            if not isinstance(operations, list):
                add_issue(errors, "source_map", f"段 {segment_id} 的 boundary_operations 必须为数组", segment_id)
                operations = []
            if operations and len(operations) != len(known) - 1:
                add_issue(errors, "source_map", f"段 {segment_id} 的边界操作数必须等于源块边界数", segment_id)
            expected_raw = str(known[0].get("text", ""))
            for boundary_index, block in enumerate(known[1:], 1):
                operation = operations[boundary_index - 1] if boundary_index <= len(operations) else {}
                if not isinstance(operation, dict):
                    add_issue(errors, "source_map", f"段 {segment_id} 的边界操作必须为对象", segment_id)
                    operation = {}
                action = operation.get("action", "space")
                if action not in {"space", "keep-hyphen", "dehyphenate"}:
                    add_issue(errors, "source_map", f"段 {segment_id} 的边界动作无效：{action}", segment_id)
                    action = "space"
                expected_left = known[boundary_index - 1].get("id")
                expected_right = block.get("id")
                if operation and (operation.get("left_block_id") != expected_left or operation.get("right_block_id") != expected_right):
                    add_issue(errors, "source_map", f"段 {segment_id} 的边界操作未指向相邻源块", segment_id)
                if action != "space" and operation.get("verified") is not True:
                    add_issue(errors, "source_map", f"段 {segment_id} 的非默认边界动作必须实际核实", segment_id)
                expected_raw, valid = replay_source_boundary(expected_raw, str(block.get("text", "")), action)
                if not valid:
                    add_issue(errors, "source_map", f"段 {segment_id} 的 dehyphenate 边界不符合词尾/词首证据", segment_id)
            expected_source = re.sub(r"\s+", " ", expected_raw).strip()
            actual_source = normalized_text(str(segment.get("source", "")))
            if expected_source != actual_source:
                add_issue(errors, "source_map", f"段 {segment_id} 的源文与所引用源块规范化文本不一致", segment_id)
            expected_pages_set = set()
            for block in known:
                block_pages = block.get("pages", [])
                if not isinstance(block_pages, list):
                    add_issue(errors, "source_map", f"源块 {block.get('id')} 的 pages 必须为数组", segment_id)
                    continue
                expected_pages_set.update(page for page in block_pages if isinstance(page, int) and not isinstance(page, bool))
            expected_pages = sorted(expected_pages_set)
            locator = segment.get("locator") if isinstance(segment.get("locator"), dict) else {}
            actual_pages = sorted(locator.get("pages", [])) if isinstance(locator.get("pages"), list) else []
            if expected_pages != actual_pages:
                add_issue(errors, "source_map", f"段 {segment_id} 的页码与源块页码并集不一致", segment_id)
            document_ids = {block.get("document_id") for block in known}
            if len(document_ids) == 1 and segment.get("document_id") not in document_ids:
                add_issue(errors, "source_map", f"段 {segment_id} 的 document_id 与源块不一致", segment_id)
    excluded_value = coverage.get("excluded_blocks", [])
    excluded_value = excluded_value if isinstance(excluded_value, list) else []
    excluded_ids = set()
    for index, exclusion in enumerate(excluded_value, 1):
        if not isinstance(exclusion, dict):
            continue
        block_id = exclusion.get("source_block_id")
        if block_id is None:
            page_type = exclusion.get("exclusion_type")
            if page_type not in {"unresolved_page", "blank_page", "visual_only_page"}:
                add_issue(errors, "source_map", f"排除块 {index} 缺少有效 source_block_id 或页面级类型")
            elif page_type != "unresolved_page" and exclusion.get("verified") is not True:
                add_issue(errors, "source_map", f"页面级排除 {index} 必须实际核实")
            continue
        if block_id not in blocks:
            add_issue(errors, "source_map", f"排除块 {index} 缺少有效 source_block_id")
            continue
        if block_id in excluded_ids:
            add_issue(errors, "source_map", f"源块 {block_id} 被重复排除")
        excluded_ids.add(block_id)
        block = blocks[block_id]
        if block_id in used:
            add_issue(errors, "source_map", f"源块 {block_id} 同时被翻译和排除")
        expected_hash = hashlib.sha256(re.sub(r"\s+", " ", str(block.get("text", ""))).strip().encode("utf-8")).hexdigest()
        if exclusion.get("text_sha256") != expected_hash:
            add_issue(errors, "source_map", f"排除块 {block_id} 缺少匹配的原文哈希")
        if block_id in required:
            exclusion_type = exclusion.get("exclusion_type")
            if exclusion_type not in {"repeated_header_footer", "duplicate", "non_text_decoration"}:
                add_issue(errors, "source_map", f"任务内源块 {block_id} 的 exclusion_type 无依据")
            if exclusion.get("verified") is not True:
                add_issue(errors, "source_map", f"任务内源块 {block_id} 必须实际核实后才能排除")
            if exclusion_type in {"repeated_header_footer", "duplicate"}:
                same_text = sum(other.get("text_sha256") == block.get("text_sha256") for other in blocks.values())
                if same_text < 2:
                    add_issue(errors, "source_map", f"源块 {block_id} 没有重复文本证据，不能按 {exclusion_type} 排除")
    missing = sorted(required - set(used) - excluded_ids)
    extra_exclusions = sorted(excluded_ids - required - out_of_scope)
    if missing:
        add_issue(errors, "source_map", f"任务内源块未进入译文或有依据排除：{missing}")
    if extra_exclusions:
        add_issue(errors, "source_map", f"排除记录引用未知范围：{extra_exclusions}")
    coverage["expected_source_blocks"] = len(required)
    coverage["assigned_source_blocks"] = len(set(used) & required)
    coverage["translated_source_blocks"] = len(translated_used & required)
    coverage["excluded_source_blocks"] = len(excluded_ids & required)
    coverage["coverage_basis"] = "extracted source_block_id closure; visual/layout review remains separate"
    page_ledger = source_map.get("page_ledger", [])
    if not isinstance(page_ledger, list):
        add_issue(errors, "source_map", "source-map.page_ledger 必须为数组")
        page_ledger = []
    page_reviews = coverage.get("page_reviews", [])
    page_review_by_key = { (item.get("document_id"), item.get("page")): item for item in page_reviews if isinstance(item, dict) } if isinstance(page_reviews, list) else {}
    page_review_keys = set(page_review_by_key)
    if isinstance(page_reviews, list) and len(page_review_keys) != len(page_reviews):
        add_issue(errors, "source_map", "page_reviews 不得对同一文档页重复记录")
    page_exclusions = {}
    for exclusion in excluded_value:
        if not isinstance(exclusion, dict) or exclusion.get("source_block_id") is not None:
            continue
        pages = exclusion.get("pages", [])
        if isinstance(pages, list):
            for page in pages:
                page_exclusions.setdefault((exclusion.get("document_id"), page), []).append(exclusion)
    for entry in page_ledger:
        if not isinstance(entry, dict):
            add_issue(errors, "source_map", "page_ledger 条目必须为对象")
            continue
        key = (entry.get("document_id"), entry.get("page"))
        if entry.get("status") == "no_text_layer":
            review = page_review_by_key.get(key)
            if review is None:
                add_issue(errors, "source_map", f"零文字页 {key[0]}:{key[1]} 缺少 page_reviews 记录")
            elif review.get("resolved") is True:
                resolution = review.get("resolution")
                if resolution == "ocr_text_added":
                    add_issue(errors, "source_map", f"零文字页 {key[0]}:{key[1]} 声称 OCR 已补入但仍无实际源块；须用 OCR 文本重新 prepare")
                elif resolution in {"blank_page", "visual_content_accounted"}:
                    expected_type = "blank_page" if resolution == "blank_page" else "visual_only_page"
                    matching = page_exclusions.get(key, [])
                    if len(matching) != 1 or matching[0].get("exclusion_type") != expected_type or matching[0].get("verified") is not True:
                        add_issue(errors, "source_map", f"零文字页 {key[0]}:{key[1]} 的复核结论与页面排除项不一致")
            else:
                matching = page_exclusions.get(key, [])
                if len(matching) != 1 or matching[0].get("exclusion_type") != "unresolved_page" or matching[0].get("verified") is True:
                    add_issue(errors, "source_map", f"未解决零文字页 {key[0]}:{key[1]} 不得使用已核实页面排除")
        if entry.get("status") == "text_extracted" and (not isinstance(entry.get("blocks"), int) or entry.get("blocks") < 1):
            add_issue(errors, "source_map", f"文本页 {entry.get('page')} 的块计数无效")
    ledger_by_key = {(entry.get("document_id"), entry.get("page")): entry for entry in page_ledger if isinstance(entry, dict)}
    for key, review in page_review_by_key.items():
        if review.get("resolved") is not True:
            continue
        resolution = review.get("resolution")
        matching = page_exclusions.get(key, [])
        if resolution == "ocr_text_added" and matching:
            add_issue(errors, "source_map", f"OCR 页面 {key[0]}:{key[1]} 已有实际文本责任，必须删除旧页面级排除项")
        if resolution in {"blank_page", "visual_content_accounted"} and ledger_by_key.get(key, {}).get("status") == "text_extracted":
            add_issue(errors, "source_map", f"文本页 {key[0]}:{key[1]} 不得残留空白/视觉页结论；请清理旧复核与排除状态")
    documents = source_map.get("documents", [])
    if isinstance(documents, list):
        actual_by_path = {item.get("path"): item.get("sha256") for item in source_info}
        for document in documents:
            if isinstance(document, dict) and actual_by_path.get(document.get("path")) != document.get("sha256"):
                add_issue(errors, "source_map", f"文档 {document.get('document_id')} 与 --source 的实际文件哈希不一致")
    return errors, warnings, unresolved


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path, help="实际 case.json")
    parser.add_argument("--segments", required=True, type=Path, help="段落级 JSONL")
    parser.add_argument("--glossary", required=True, type=Path, help="术语表 JSON")
    parser.add_argument("--result-base", type=Path, help="含原始合同字段的 JSON 对象")
    parser.add_argument("--source-map", type=Path, help="translation_io.py prepare 生成的源块清单")
    parser.add_argument("--source", required=True, action="append", type=Path, help="实际阅读材料，可重复")
    parser.add_argument("--output-dir", required=True, type=Path, help="最终输出目录")
    args = parser.parse_args(argv)

    case_id: Optional[str] = None
    try:
        case = read_json(args.case)
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError("case.json 缺少非空字符串 case_id")
        segments = read_jsonl(args.segments)
        glossary = read_json(args.glossary)
        base = read_json(args.result_base) if args.result_base else {}
        source_map = read_json(args.source_map) if args.source_map else None
        source_info = [file_info(path) for path in args.source]
        input_manifest = {
            "case": file_info(args.case),
            "segments": file_info(args.segments),
            "glossary": file_info(args.glossary),
            "sources": source_info,
        }
        if args.result_base:
            input_manifest["result_base"] = file_info(args.result_base)
        if args.source_map:
            input_manifest["source_map"] = file_info(args.source_map)
    except InputError as exc:
        print(f"输入错误：{exc}", file=sys.stderr)
        try:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            failure: Dict[str, Any] = {
                "status": "unable_to_determine",
                "status_reason": f"输入或来源不可用：{exc}",
                "translation": [],
                "glossary": [],
                "sources": [],
                "uncertainty": [str(exc)],
                "change_records": [],
            }
            if case_id:
                failure["case_id"] = case_id
            write_json(args.output_dir / "audit.json", {
                "schema_version": "literature-translation-audit/v3",
                "tool_version": VERSION,
                "status": "unable_to_determine",
                "errors": [{"check": "input", "message": str(exc)}],
                "warnings": [],
            })
            write_json(args.output_dir / "result.json", failure)
        except OSError as output_exc:
            print(f"输出错误：{output_exc}", file=sys.stderr)
        return 1

    segment_ids = {segment.get("id") for segment in segments if isinstance(segment.get("id"), str)}
    glossary_errors, glossary_warnings, glossary_unresolved, entries, changes = audit_glossary(
        glossary, segment_ids
    )
    segment_errors, segment_warnings, segment_unresolved = audit_segments(segments, entries)
    coverage_errors, coverage_warnings, coverage_unresolved, coverage, semantic_review = audit_coverage_and_review(
        base, segments, glossary, source_map
    )
    map_errors, map_warnings, map_unresolved = audit_source_map(
        source_map, segments, coverage, case_id, source_info
    )
    errors = glossary_errors + segment_errors + coverage_errors + map_errors
    warnings = glossary_warnings + segment_warnings + coverage_warnings + map_warnings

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

    unresolved = unique_strings(base_uncertainty + glossary_unresolved + segment_unresolved + coverage_unresolved + map_unresolved)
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
        "segments_draft": sum(segment.get("status") == "draft" for segment in segments),
        "segments_untranslated": untranslated_count,
        "source_blocks_expected": coverage.get("expected_source_blocks"),
        "source_blocks_assigned": coverage.get("assigned_source_blocks"),
        "source_blocks_translated": coverage.get("translated_source_blocks"),
        "glossary_entries": len(entries),
        "glossary_locked": sum(entry.get("status") == "locked" for entry in entries if isinstance(entry, dict)),
        "source_sentences": sum(len(marker_ids(str(segment.get("source", "")), "S")) for segment in segments),
        "target_sentences": sum(len(marker_ids(str(segment.get("translation", "")), "T")) for segment in segments),
        "errors": len(errors),
        "warnings": len(warnings),
    }
    result["audit_summary"] = summary
    generation_payload = json.dumps({"translation": segments, "glossary": entries, "inputs": input_manifest}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    generation_id = hashlib.sha256(generation_payload.encode("utf-8")).hexdigest()
    result["generation_id"] = generation_id

    contract_error_start = len(errors)
    contract = case.get("output_contract")
    contract_fields = parse_contract(contract)
    if contract is not None and not isinstance(contract, (dict, list)):
        add_issue(errors, "output_contract", "不支持的 output_contract 顶层类型")
    if isinstance(contract, dict) and isinstance(contract.get("properties"), dict):
        for field in contract["properties"]:
            if field not in result:
                add_issue(errors, "output_contract", f"缺少原始 output_contract 字段：{field}")
        validate_contract_value(result, contract, "result", errors)
    else:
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
        "schema_version": "literature-translation-audit/v3",
        "tool_version": VERSION,
        "generation_id": generation_id,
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
        "generation_id": generation_id,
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

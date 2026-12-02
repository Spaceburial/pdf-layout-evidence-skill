#!/usr/bin/env python3
"""Loss-aware citation library I/O and verified numeric-manuscript writeback.

This is an additive companion to citation_audit.py.  It deliberately performs
only syntax conversion and deterministic text extraction; it does not classify
citation candidates, render a journal style, or verify external metadata.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
from collections import Counter
from typing import Any


SCHEMA = "citation-workspace/v1"
IMPORT_REPORT_SCHEMA = "citation-import/v1"
APPLY_REPORT_SCHEMA = "citation-apply/v1"
CONVERSION_REPORT_SCHEMA = "conversion-report/v1"
BOM = b"\xef\xbb\xbf"
DOI_PREFIX_RE = re.compile(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", re.IGNORECASE)
VALID_KEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/+\-]*\Z")


class InputError(ValueError):
    """A focused, user-correctable input or verification error."""


class PostPromotionError(InputError):
    """Finalization failed after the verified output had been promoted."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise InputError(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def absolute(path: Path) -> Path:
    return path.expanduser().resolve()


def path_key(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(absolute(path))))


def paths_alias(first: Path, second: Path) -> bool:
    """Compare normalized paths and existing file identities (including hard links)."""
    if path_key(first) == path_key(second):
        return True
    try:
        return os.path.samefile(first, second)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as exc:
        raise InputError(f"cannot safely compare path aliases {first} and {second}: {exc}") from exc


def require_distinct(named_paths: list[tuple[str, Path]]) -> None:
    seen: list[tuple[str, Path]] = []
    for name, path in named_paths:
        for previous_name, previous_path in seen:
            require(not paths_alias(path, previous_path),
                    f"{name} must differ from {previous_name}: {path}")
        seen.append((name, path))


def preflight_file_destination(path: Path, role: str) -> None:
    """Reject known non-file destinations before any output promotion."""
    if os.path.lexists(path):
        require(path.is_file(), f"{role} destination must be a regular file or not exist: {path}")
    parent = path.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    require(parent.is_dir(), f"{role} destination has a non-directory parent: {path.parent}")


def read_bytes(path: Path, role: str = "input") -> bytes:
    require(path.is_file(), f"{role} file does not exist: {path}")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {role} file {path}: {exc}") from exc


def decode_utf8(data: bytes, path: Path, role: str = "input") -> tuple[str, str]:
    encoding = "utf-8-sig" if data.startswith(BOM) else "utf-8"
    payload = data[len(BOM):] if data.startswith(BOM) else data
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InputError(f"{role} is not UTF-8/UTF-8-BOM: {path}: byte {exc.start}") from exc
    require(not re.search(r"\r(?!\n)", text), f"{role} contains unsupported lone CR newlines: {path}")
    return text, encoding


def load_json(path: Path, role: str = "input") -> Any:
    data = read_bytes(path, role)
    text, _ = decode_utf8(data, path, role)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise InputError(f"invalid JSON in {path}: line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc


def json_bytes(data: Any) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def atomic_write_bytes(path: Path, data: bytes) -> str:
    """Write bytes beside their destination and atomically replace the target."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = None
    temporary: Path | None = None
    try:
        descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        temporary = Path(name)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return sha256_bytes(data)


def write_json_atomic(path: Path, data: Any) -> str:
    return atomic_write_bytes(path, json_bytes(data))


def normalized_newline(text: str) -> str:
    return text.replace("\r\n", "\n")


def newline_metadata(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    require(not (crlf and lf), "mixed CRLF and LF manuscripts are not supported; normalize input explicitly")
    return "crlf" if crlf else "lf" if lf else "none"


def newline_characters(label: str) -> str:
    require(label in {"crlf", "lf", "none"}, f"unsupported source newline metadata: {label}")
    return "\r\n" if label == "crlf" else "\n"


# ---------------------------------------------------------------------------
# Identifiers and normalized conversion records


def normalize_identifier(kind: str, value: object) -> str | None:
    if value is None:
        return None
    text = unicodedata.normalize("NFKC", str(value)).strip()
    if kind == "doi":
        text = DOI_PREFIX_RE.sub("", text).strip().strip("<>").casefold()
        return text if re.fullmatch(r"10\.[0-9]{4,9}/\S+", text) else None
    if kind == "pmid":
        text = re.sub(r"^(?:pmid:\s*|https?://pubmed\.ncbi\.nlm\.nih\.gov/)", "", text,
                      flags=re.IGNORECASE).strip("/ ").casefold()
        return text if re.fullmatch(r"[1-9][0-9]*", text) else None
    if kind == "arxiv":
        text = re.sub(r"^(?:arxiv:\s*|https?://arxiv\.org/(?:abs|pdf)/)", "", text,
                      flags=re.IGNORECASE)
        text = re.sub(r"\.pdf$", "", text, flags=re.IGNORECASE).strip("/ ").casefold()
        text = re.sub(r"v[0-9]+$", "", text)
        valid = (re.fullmatch(r"[0-9]{4}\.[0-9]{4,5}", text) or
                 re.fullmatch(r"[a-z-]+(?:\.[a-z-]+)?/[0-9]{7}", text))
        return text if valid else None
    raise InputError(f"unsupported identifier type: {kind}")


def empty_record(index: int, source_format: str, locator: str, raw_record: Any) -> dict:
    return {
        "source_index": index,
        "source_format": source_format,
        "source_id": "",
        "source_type": "",
        "type": "misc",
        "title": "",
        "authors": [],
        "year": "",
        "date_parts": None,
        "date_literal": "",
        "doi": "",
        "pmid": "",
        "arxiv": "",
        "venue": "",
        "volume": "",
        "issue": "",
        "pages": "",
        "article_number": "",
        "locator": locator,
        "raw_record": raw_record,
        "mapped_fields": [],
        "unmapped_fields": [],
        "warnings": [],
    }


def add_mapped(record: dict, source_field: str, target_field: str,
               values: list[Any], raw_values: list[Any] | None = None) -> None:
    record["mapped_fields"].append({
        "source_field": source_field,
        "target_field": target_field,
        "source_values": copy.deepcopy(values),
        **({"raw_source_values": copy.deepcopy(raw_values)} if raw_values is not None else {}),
    })


def add_unmapped(record: dict, source_field: str, values: list[Any], reason: str,
                 raw_values: list[Any] | None = None) -> None:
    record["unmapped_fields"].append({
        "source_field": source_field,
        "source_values": copy.deepcopy(values),
        **({"raw_source_values": copy.deepcopy(raw_values)} if raw_values is not None else {}),
        "reason": reason,
    })
    record["warnings"].append(f"{source_field}: {reason}")


def scalar_text(value: Any) -> str | None:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return None


def set_scalar(record: dict, target: str, source_field: str, values: list[Any],
               raw_values: list[Any] | None = None) -> None:
    if not values:
        return
    converted = [scalar_text(value) for value in values]
    if converted[0] is None or not converted[0]:
        add_unmapped(record, source_field, values, "value is not a non-empty scalar string", raw_values)
        return
    record[target] = converted[0]
    add_mapped(record, source_field, target, values, raw_values)
    if len(values) > 1:
        add_unmapped(record, source_field, values[1:],
                     "repeated scalar field; only the first value is represented",
                     raw_values[1:] if raw_values is not None else None)


def add_arxiv_alias(record: dict, source_field: str, values: list[Any],
                    raw_values: list[Any] | None = None) -> None:
    """Merge a later arXiv spelling without overwriting an earlier value."""
    if not values:
        return
    if not record["arxiv"]:
        set_scalar(record, "arxiv", source_field, values, raw_values)
        return
    first_normalized = normalize_identifier("arxiv", record["arxiv"])
    matching: list[Any] = []
    matching_raw: list[Any] = []
    conflicting: list[Any] = []
    conflicting_raw: list[Any] = []
    for index, value in enumerate(values):
        normalized = normalize_identifier("arxiv", value) if scalar_text(value) else None
        raw_value = raw_values[index] if raw_values is not None else None
        if first_normalized is not None and normalized == first_normalized:
            matching.append(value)
            if raw_values is not None:
                matching_raw.append(raw_value)
        else:
            conflicting.append(value)
            if raw_values is not None:
                conflicting_raw.append(raw_value)
    if matching:
        add_mapped(record, source_field, "arxiv", matching,
                   matching_raw if raw_values is not None else None)
    if conflicting:
        add_unmapped(record, source_field, conflicting,
                     "conflicting or unnormalizable arXiv alias; the first arXiv value is retained",
                     conflicting_raw if raw_values is not None else None)


BIB_TYPES = {
    "article": "article", "book": "book", "inproceedings": "inproceedings",
    "conference": "inproceedings", "incollection": "incollection",
    "phdthesis": "thesis", "mastersthesis": "thesis", "thesis": "thesis",
    "techreport": "report", "report": "report", "online": "webpage",
    "electronic": "webpage", "webpage": "webpage", "misc": "misc",
    "proceedings": "proceedings", "booklet": "book", "manual": "report",
    "unpublished": "misc", "inbook": "incollection",
}
RIS_TYPES = {
    "JOUR": "article", "BOOK": "book", "CHAP": "incollection",
    "CONF": "inproceedings", "CPAPER": "inproceedings", "THES": "thesis",
    "RPRT": "report", "ELEC": "webpage", "WEB": "webpage", "GEN": "misc",
}
CSL_TYPES = {
    "article-journal": "article", "article-magazine": "article",
    "article-newspaper": "article", "article": "article", "book": "book",
    "chapter": "incollection", "paper-conference": "inproceedings",
    "thesis": "thesis", "report": "report", "webpage": "webpage",
    "document": "misc", "proceedings": "proceedings",
}


# ---------------------------------------------------------------------------
# BibTeX parser


def bib_entry_end(text: str, opening: int) -> int:
    opener = text[opening]
    closer = "}" if opener == "{" else ")"
    depth = 1 if opener == "{" else 0
    quoted = False
    escaped = False
    index = opening + 1
    while index < len(text):
        char = text[index]
        if escaped:
            escaped = False
            index += 1
            continue
        if char == "\\":
            escaped = True
            index += 1
            continue
        quote_level = depth == (1 if opener == "{" else 0)
        if char == '"' and quote_level:
            quoted = not quoted
            index += 1
            continue
        if char == "%" and not quoted:
            newline = text.find("\n", index)
            if newline < 0:
                break
            index = newline + 1
            continue
        if not quoted:
            if char == "{":
                depth += 1
            elif char == "}":
                if opener == "{" and depth == 1:
                    return index
                depth -= 1
                require(depth >= 0, "unbalanced closing brace in BibTeX entry")
            elif char == closer and opener == "(" and depth == 0:
                return index
        index += 1
    raise InputError("unterminated BibTeX entry")


def split_bib_top_level(text: str, delimiter: str = ",") -> list[str]:
    parts: list[str] = []
    start = 0
    depth = 0
    quoted = False
    escaped = False
    for index, char in enumerate(text):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == '"' and depth == 0:
            quoted = not quoted
            continue
        if not quoted:
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                require(depth >= 0, "unbalanced braces in BibTeX field list")
            elif char == delimiter and depth == 0:
                parts.append(text[start:index])
                start = index + 1
    require(not quoted and depth == 0, "unterminated quote or brace in BibTeX field list")
    parts.append(text[start:])
    return parts


def top_level_equals(text: str) -> int:
    depth = 0
    quoted = False
    escaped = False
    for index, char in enumerate(text):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == '"' and depth == 0:
            quoted = not quoted
        elif not quoted:
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            elif char == "=" and depth == 0:
                return index
    return -1


def outer_braces_enclose(value: str) -> bool:
    if not (value.startswith("{") and value.endswith("}")):
        return False
    depth = 0
    escaped = False
    for index, char in enumerate(value):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0 and index != len(value) - 1:
                return False
            require(depth >= 0, "unbalanced BibTeX field braces")
    return depth == 0


def outer_quotes_enclose(value: str) -> bool:
    """Recognize one complete quoted value, not a quoted concatenation operand."""
    if len(value) < 2 or not value.startswith('"'):
        return False
    depth = 0
    escaped = False
    for index in range(1, len(value)):
        char = value[index]
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            require(depth >= 0, "unbalanced BibTeX quoted field braces")
        elif char == '"' and depth == 0:
            return index == len(value) - 1
    return False


def has_top_level_bib_concatenation(value: str) -> bool:
    depth = 0
    quoted = False
    escaped = False
    for char in value:
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == '"' and depth == 0:
            quoted = not quoted
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            require(depth >= 0, "unbalanced BibTeX expression braces")
        elif char == "#" and depth == 0 and not quoted:
            return True
    return False


def decode_bib_value(raw: str) -> tuple[str, str]:
    value = raw.strip()
    if outer_braces_enclose(value):
        return value[1:-1], "braced"
    if outer_quotes_enclose(value):
        return value[1:-1], "quoted"
    if has_top_level_bib_concatenation(value):
        return value, "expression"
    return value, "literal"


def strip_bib_comments(text: str) -> str:
    """Mask %-comments for parsing while retaining offsets and raw source text."""
    characters = list(text)
    quoted = False
    escaped = False
    index = 0
    while index < len(text):
        char = text[index]
        if escaped:
            escaped = False
            index += 1
            continue
        if char == "\\":
            escaped = True
            index += 1
            continue
        if char == '"':
            quoted = not quoted
            index += 1
            continue
        if char == "%" and not quoted:
            while index < len(text) and text[index] != "\n":
                characters[index] = " "
                index += 1
            continue
        index += 1
    return "".join(characters)


def split_bib_authors(value: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    index = 0
    while index < len(value):
        char = value[index]
        if char == "\\":
            index += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        elif depth == 0 and value[index:index + 5].casefold() == " and ":
            parts.append(value[start:index].strip())
            start = index + 5
            index = start
            continue
        index += 1
    parts.append(value[start:].strip())
    return [part for part in parts if part]


def parse_bib_name_part(value: str) -> str:
    value = value.strip()
    return value[1:-1] if outer_braces_enclose(value) else value


def parse_bib_author(value: str) -> dict:
    if outer_braces_enclose(value):
        return {"literal": value[1:-1]}
    if "," in value:
        family, given = value.split(",", 1)
        author: dict = {}
        if family.strip():
            author["family"] = parse_bib_name_part(family)
        if given.strip():
            author["given"] = parse_bib_name_part(given)
        return author or {"literal": value}
    # A space-separated personal name is intentionally not split heuristically.
    return {"literal": value}


def parse_bibtex(text: str) -> list[dict]:
    records: list[dict] = []
    position = 0
    entry_number = 0
    while position < len(text):
        if text[position].isspace() or text[position] == ",":
            position += 1
            continue
        if text[position] == "%":
            newline = text.find("\n", position)
            position = len(text) if newline < 0 else newline + 1
            continue
        if text[position] != "@":
            # BibTeX permits free text outside entries; it is a comment, not a record.
            next_at = text.find("@", position)
            position = len(text) if next_at < 0 else next_at
            continue
        start = position
        match = re.match(r"@\s*([A-Za-z]+)", text[position:])
        require(match is not None, f"invalid BibTeX directive at character {position}")
        entry_type = match.group(1).casefold()
        position += match.end()
        while position < len(text) and text[position].isspace():
            position += 1
        require(position < len(text) and text[position] in "{(",
                f"BibTeX @{entry_type} at character {start} needs an opening brace or parenthesis")
        opening = position
        end = bib_entry_end(text, opening)
        body = text[opening + 1:end]
        position = end + 1
        if entry_type in {"comment", "preamble", "string"}:
            continue
        entry_number += 1
        segments = split_bib_top_level(strip_bib_comments(body))
        key = segments[0].strip()
        require(bool(key), f"BibTeX entry {entry_number} has an empty key")
        locator = f"entry {entry_number} @{entry_type}{{{key}}} at characters {start}:{end + 1}"
        record = empty_record(entry_number - 1, "bibtex", locator, text[start:end + 1])
        record["source_id"] = key
        record["source_type"] = entry_type
        mapped_type = BIB_TYPES.get(entry_type)
        if mapped_type is None:
            add_unmapped(record, "@type", [entry_type], "unsupported BibTeX entry type; mapped to misc")
        else:
            record["type"] = mapped_type
            add_mapped(record, "@type", "type", [entry_type])

        fields: list[dict] = []
        for segment in segments[1:]:
            if not segment.strip():
                continue
            equals = top_level_equals(segment)
            require(equals > 0, f"{locator}: field lacks a top-level '=': {segment.strip()[:40]}")
            name = segment[:equals].strip().casefold()
            require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_:\-]*", name) is not None,
                    f"{locator}: invalid BibTeX field name {name!r}")
            raw_value = segment[equals + 1:].strip()
            value, value_kind = decode_bib_value(raw_value)
            fields.append({"name": name, "value": value, "raw": raw_value, "kind": value_kind})

        for field in fields:
            if (field["kind"] in {"literal", "expression"} and
                    not re.fullmatch(r"[+-]?[0-9]+", field["value"])):
                add_unmapped(record, field["name"], [field["value"]],
                             "unexpanded macro or concatenation is retained only as literal text",
                             [field["raw"]])

        grouped: dict[str, list[dict]] = {}
        for field in fields:
            grouped.setdefault(field["name"], []).append(field)
        consumed: set[str] = set()

        def values(names: tuple[str, ...]) -> tuple[list[Any], list[Any]]:
            selected = [field for name in names for field in grouped.get(name, [])]
            consumed.update(names)
            return ([field["value"] for field in selected], [field["raw"] for field in selected])

        if "author" in grouped:
            raw_authors = [field["value"] for field in grouped["author"]]
            authors: list[dict] = []
            for field in grouped["author"]:
                raw_author = field["value"]
                if field["kind"] == "expression":
                    authors.append({"literal": raw_author})
                else:
                    authors.extend(parse_bib_author(part) for part in split_bib_authors(raw_author))
            record["authors"] = authors
            add_mapped(record, "author", "authors", raw_authors,
                       [field["raw"] for field in grouped["author"]])
            consumed.add("author")

        aliases = {
            "title": ("title",), "year": ("year",), "doi": ("doi",),
            "pmid": ("pmid",), "venue": ("journal", "journaltitle", "booktitle"),
            "volume": ("volume",), "issue": ("number", "issue"),
            "pages": ("pages",), "article_number": ("eid", "article-number"),
        }
        for target, names in aliases.items():
            if any(name in grouped for name in names):
                field_values, raw_values = values(names)
                set_scalar(record, target, "|".join(names), field_values, raw_values)

        direct_arxiv = tuple(name for name in ("arxiv", "arxiv_id") if name in grouped)
        for name in direct_arxiv:
            field_values, raw_values = values((name,))
            add_arxiv_alias(record, name, field_values, raw_values)
        if "eprint" in grouped:
            prefixes = [field["value"].strip().casefold() for field in grouped.get("archiveprefix", [])]
            eprints = [field["value"] for field in grouped["eprint"]]
            if prefixes == ["arxiv"] or (not prefixes and all(normalize_identifier("arxiv", item) for item in eprints)):
                add_arxiv_alias(record, "eprint", eprints,
                                [field["raw"] for field in grouped["eprint"]])
                consumed.add("eprint")
                if prefixes:
                    add_mapped(record, "archiveprefix", "arxiv", prefixes,
                               [field["raw"] for field in grouped["archiveprefix"]])
                    consumed.add("archiveprefix")

        for field in fields:
            if field["name"] not in consumed:
                add_unmapped(record, field["name"], [field["value"]],
                             "unknown or conservatively unmapped BibTeX field", [field["raw"]])
        records.append(record)
    require(bool(records), "BibTeX content contains no convertible entries")
    return records


# ---------------------------------------------------------------------------
# RIS parser


RIS_TAG_RE = re.compile(r"^([A-Za-z][A-Za-z0-9]{1,7})[ \t]{2}-[ \t]?(.*)$")


def parse_ris(text: str) -> list[dict]:
    records: list[dict] = []
    active: list[tuple[str, str]] | None = None
    raw_lines: list[str] = []
    start_line = 0
    for line_number, original_line in enumerate(normalized_newline(text).splitlines(keepends=True), start=1):
        line = original_line[:-1] if original_line.endswith("\n") else original_line
        match = RIS_TAG_RE.match(line)
        if match:
            tag, value = match.group(1).upper(), match.group(2)
            if tag == "TY":
                require(active is None, f"RIS line {line_number}: TY appears before the previous ER")
                active = [("TY", value)]
                raw_lines = [original_line]
                start_line = line_number
            else:
                require(active is not None, f"RIS line {line_number}: tag {tag} appears before TY")
                raw_lines.append(original_line)
                if tag == "ER":
                    locator = f"record {len(records) + 1}, lines {start_line}:{line_number}"
                    records.append(ris_record(active, locator, "".join(raw_lines), len(records)))
                    active = None
                    raw_lines = []
                else:
                    active.append((tag, value))
            continue
        if active is None and not line.strip():
            # Blank separators between ER and the next TY are legal and common.
            continue
        require(active is not None, f"RIS line {line_number}: continuation or text appears before TY")
        raw_lines.append(original_line)
        require(bool(active), f"RIS line {line_number}: continuation has no preceding tag")
        if line:
            tag, previous = active[-1]
            active[-1] = (tag, previous + "\n" + line)
    require(active is None, f"RIS record beginning at line {start_line} has no ER terminator")
    require(bool(records), "RIS content contains no TY/ER records")
    return records


def ris_record(fields: list[tuple[str, str]], locator: str, raw: str, index: int) -> dict:
    record = empty_record(index, "ris", locator, raw)
    type_value = next((value for tag, value in fields if tag == "TY"), "")
    record["source_type"] = type_value
    mapped_type = RIS_TYPES.get(type_value.strip().upper())
    if mapped_type is None:
        add_unmapped(record, "TY", [type_value], "unsupported RIS record type; mapped to misc")
    else:
        record["type"] = mapped_type
        add_mapped(record, "TY", "type", [type_value])
    consumed = {"TY"}

    def selected(tags: tuple[str, ...]) -> list[str]:
        consumed.update(tags)
        return [value for tag, value in fields if tag in tags]

    author_values = selected(("AU", "A1"))
    if author_values:
        record["authors"] = [{"literal": value} for value in author_values]
        add_mapped(record, "AU|A1", "authors", author_values)

    for target, tags in {
        "title": ("TI", "T1"), "year": ("PY", "Y1"), "doi": ("DO",),
        "pmid": ("PMID",), "venue": ("JO", "JF", "J2", "T2"),
        "volume": ("VL",), "issue": ("IS",), "article_number": ("C7",),
    }.items():
        values = selected(tags)
        if not values:
            continue
        if target == "year":
            year_match = re.search(r"(?:19|20|21)[0-9]{2}", values[0])
            if year_match:
                record["year"] = year_match.group(0)
                add_mapped(record, "|".join(tags), "year", values)
                if values[0].strip() != year_match.group(0):
                    add_unmapped(record, "|".join(tags), values,
                                 "only the publication year is represented; residual date parts are retained here")
                if len(values) > 1:
                    add_unmapped(record, "|".join(tags), values[1:], "repeated publication date; only the first is represented")
            else:
                add_unmapped(record, "|".join(tags), values, "no safely recognizable publication year")
        else:
            set_scalar(record, target, "|".join(tags), values)

    arxiv_values = selected(("ARXIV",))
    if arxiv_values:
        add_arxiv_alias(record, "ARXIV", arxiv_values)
    ar_values = [value for tag, value in fields if tag == "AR"]
    if ar_values:
        consumed.add("AR")
        if all(normalize_identifier("arxiv", value) for value in ar_values):
            add_arxiv_alias(record, "AR", ar_values)
        else:
            add_unmapped(record, "AR", ar_values, "AR is not a clearly recognizable arXiv identifier")

    sp = [value for tag, value in fields if tag == "SP"]
    ep = [value for tag, value in fields if tag == "EP"]
    if sp or ep:
        consumed.update(("SP", "EP"))
        if sp:
            record["pages"] = sp[0].strip() + (("-" + ep[0].strip()) if ep else "")
            add_mapped(record, "SP|EP", "pages", sp + ep)
            extras = sp[1:] + ep[1:]
            if extras:
                add_unmapped(record, "SP|EP", extras, "repeated page boundary; only the first SP/EP pair is represented")
        else:
            add_unmapped(record, "EP", ep, "an end page without a start page is not a safe page mapping")

    for tag, value in fields:
        if tag not in consumed:
            add_unmapped(record, tag, [value], "unknown or conservatively unmapped RIS tag")
    return record


# ---------------------------------------------------------------------------
# CSL-JSON parser


def reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def parse_csl_json(text: str) -> list[dict]:
    try:
        data = json.loads(text, object_pairs_hook=reject_duplicate_json_keys)
    except json.JSONDecodeError as exc:
        raise InputError(f"invalid CSL-JSON: line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    require(isinstance(data, list), "CSL-JSON root must be an array of record objects")
    require(bool(data), "CSL-JSON array contains no records")
    records: list[dict] = []
    known_name_keys = {"family", "given", "literal", "suffix", "particle",
                       "non-dropping-particle", "dropping-particle"}
    for index, item in enumerate(data):
        locator = f"array record {index + 1}"
        require(isinstance(item, dict), f"CSL-JSON {locator} must be an object")
        record = empty_record(index, "csl-json", locator, copy.deepcopy(item))
        source_id = scalar_text(item.get("id")) or ""
        record["source_id"] = source_id
        if "id" in item:
            add_mapped(record, "id", "record_id", [item["id"]])
        source_type = scalar_text(item.get("type")) or ""
        record["source_type"] = source_type
        if "type" in item:
            mapped_type = CSL_TYPES.get(source_type)
            if mapped_type is None:
                add_unmapped(record, "type", [item["type"]], "unsupported CSL type; mapped to misc")
            else:
                record["type"] = mapped_type
                add_mapped(record, "type", "type", [item["type"]])

        consumed = {"id", "type"}
        for target, names in {
            "title": ("title",), "doi": ("DOI",), "pmid": ("PMID",),
            "arxiv": ("arXiv", "arxiv", "arxiv_id"),
            "venue": ("container-title",), "volume": ("volume",),
            "issue": ("issue",), "pages": ("page",),
            "article_number": ("article-number",),
        }.items():
            values = [item[name] for name in names if name in item]
            if values:
                consumed.update(name for name in names if name in item)
                set_scalar(record, target, "|".join(name for name in names if name in item), values)

        if "author" in item:
            consumed.add("author")
            raw_authors = item["author"]
            if not isinstance(raw_authors, list):
                add_unmapped(record, "author", [raw_authors], "CSL author must be an array")
            else:
                authors: list[dict] = []
                for author_index, raw_author in enumerate(raw_authors):
                    if isinstance(raw_author, str):
                        authors.append({"literal": raw_author})
                        continue
                    if not isinstance(raw_author, dict):
                        add_unmapped(record, f"author[{author_index}]", [raw_author], "author must be an object or literal string")
                        continue
                    author = {key: copy.deepcopy(value) for key, value in raw_author.items() if key in known_name_keys}
                    for key, value in raw_author.items():
                        if key not in known_name_keys:
                            add_unmapped(record, f"author[{author_index}].{key}", [value], "unknown CSL name property")
                    if "literal" in author and any(key != "literal" for key in author):
                        for key in list(author):
                            if key != "literal":
                                add_unmapped(record, f"author[{author_index}].{key}", [author[key]],
                                             "literal and structured name properties cannot be combined safely")
                                del author[key]
                    if author:
                        authors.append(author)
                    else:
                        add_unmapped(record, f"author[{author_index}]", [raw_author], "empty CSL author")
                record["authors"] = authors
                add_mapped(record, "author", "authors", raw_authors)

        if "issued" in item:
            consumed.add("issued")
            issued = item["issued"]
            if not isinstance(issued, dict):
                add_unmapped(record, "issued", [issued], "issued must be an object")
            else:
                parts = issued.get("date-parts")
                if parts is not None:
                    if (isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]):
                        record["date_parts"] = copy.deepcopy(parts)
                        year = scalar_text(parts[0][0])
                        if year:
                            record["year"] = year
                            add_mapped(record, "issued.date-parts", "year/date_parts", [parts])
                        else:
                            add_unmapped(record, "issued.date-parts", [parts], "date-parts has no scalar year")
                    else:
                        add_unmapped(record, "issued.date-parts", [parts], "invalid or empty date-parts")
                elif "literal" in issued and scalar_text(issued["literal"]):
                    record["date_literal"] = str(issued["literal"])
                    record["year"] = str(issued["literal"])
                    add_mapped(record, "issued.literal", "year", [issued["literal"]])
                for key, value in issued.items():
                    if key not in ({"date-parts"} if parts is not None else {"literal"}):
                        add_unmapped(record, f"issued.{key}", [value], "unknown or additional issued date property")

        for key, value in item.items():
            if key not in consumed:
                add_unmapped(record, key, [value], "unknown or conservatively unmapped CSL-JSON field")
        records.append(record)
    return records


# ---------------------------------------------------------------------------
# Library detection, stable conversion IDs, and serializers


def detect_library_format(path: Path, text: str, requested: str = "auto") -> str:
    require(requested in {"auto", "bibtex", "ris", "csl-json"}, f"unsupported library format: {requested}")
    if requested != "auto":
        return requested
    suffix = path.suffix.casefold()
    by_extension = {".bib": "bibtex", ".bibtex": "bibtex", ".ris": "ris",
                    ".json": "csl-json", ".csljson": "csl-json", ".csl-json": "csl-json"}
    if suffix in by_extension:
        return by_extension[suffix]
    stripped = text.lstrip()
    if stripped.startswith("["):
        return "csl-json"
    if re.search(r"(?m)^TY[ \t]{2}-", text):
        return "ris"
    if re.search(r"@\s*[A-Za-z]+\s*[{(]", text):
        return "bibtex"
    raise InputError(f"cannot auto-detect library format from extension and content: {path}")


def parse_library(path: Path, requested: str = "auto") -> tuple[list[dict], dict]:
    raw = read_bytes(path, "library")
    text, encoding = decode_utf8(raw, path, "library")
    library_format = detect_library_format(path, text, requested)
    if library_format == "bibtex":
        records = parse_bibtex(normalized_newline(text))
    elif library_format == "ris":
        records = parse_ris(text)
    else:
        records = parse_csl_json(text)
    return records, {
        "path": str(absolute(path)), "sha256": sha256_bytes(raw),
        "format": library_format, "encoding": encoding, "record_count": len(records),
    }


def content_hash_payload(record: dict) -> str:
    raw = record["raw_record"]
    if isinstance(raw, str):
        return normalized_newline(raw)
    return json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def assign_conversion_ids(records: list[dict]) -> None:
    ids = [record["source_id"] for record in records]
    counts = Counter(value for value in ids if value and VALID_KEY_RE.fullmatch(value))
    preservable = {value for value, count in counts.items() if count == 1}
    reserved = set(preservable)
    used: set[str] = set()
    bases_seen: Counter[str] = Counter()
    for record in records:
        source_id = record["source_id"]
        if source_id in preservable:
            conversion_id = source_id
        else:
            base = "ref-" + sha256_text(content_hash_payload(record))[:20]
            bases_seen[base] += 1
            conversion_id = base if bases_seen[base] == 1 else f"{base}-{bases_seen[base]}"
            while conversion_id in used or conversion_id in reserved:
                bases_seen[base] += 1
                conversion_id = f"{base}-{bases_seen[base]}"
        require(conversion_id not in used, f"internal duplicate conversion ID: {conversion_id}")
        used.add(conversion_id)
        record["conversion_id"] = conversion_id


def balanced_braces(value: str) -> bool:
    depth = 0
    escaped = False
    for char in value:
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def bib_text(value: str) -> str:
    value = normalized_newline(str(value))
    if not balanced_braces(value):
        value = re.sub(r"(?<!\\)([{}])", r"\\\1", value)
    # A percent sign preceded by an even number of backslashes starts a BibTeX
    # comment. Escape it without double-escaping an existing TeX \% sequence.
    output: list[str] = []
    backslashes = 0
    for char in value:
        if char == "%" and backslashes % 2 == 0:
            output.append("\\")
        output.append(char)
        backslashes = backslashes + 1 if char == "\\" else 0
    return "".join(output)


def bib_name_part(value: str) -> str:
    text = bib_text(value)
    if re.search(r"(?i)(?:^|\s)and(?:\s|$)", text):
        return "{" + text + "}"
    return text


def bib_author(author: dict) -> str:
    if "literal" in author:
        return "{" + bib_text(str(author["literal"])) + "}"
    family = str(author.get("family") or "")
    given = str(author.get("given") or "")
    if family and given:
        return bib_name_part(family) + ", " + bib_name_part(given)
    return bib_name_part(family or given)


def plain_author(author: dict) -> str:
    if "literal" in author:
        return str(author["literal"])
    family = str(author.get("family") or "")
    given = str(author.get("given") or "")
    return f"{family}, {given}" if family and given else family or given


def serialize_bibtex(records: list[dict]) -> bytes:
    type_names = {"article": "article", "book": "book", "inproceedings": "inproceedings",
                  "incollection": "incollection", "thesis": "thesis", "report": "techreport",
                  "webpage": "misc", "misc": "misc", "proceedings": "proceedings"}
    chunks: list[str] = []
    for record in records:
        output_type = (record["source_type"] if record["source_format"] == "bibtex" and
                       record["source_type"] in BIB_TYPES else type_names.get(record["type"], "misc"))
        fields: list[tuple[str, str]] = []
        if record["authors"]:
            fields.append(("author", " and ".join(bib_author(author) for author in record["authors"])))
        for key, field in (("title", "title"), ("year", "year"), ("doi", "doi"),
                           ("pmid", "pmid"), ("arxiv", "arxiv")):
            if record[key]:
                fields.append((field, record[key]))
        if record["venue"]:
            venue_field = "booktitle" if record["type"] in {"inproceedings", "incollection"} else "journal"
            fields.append((venue_field, record["venue"]))
        for key, field in (("volume", "volume"), ("issue", "number"),
                           ("pages", "pages"), ("article_number", "eid")):
            if record[key]:
                fields.append((field, record[key]))
        body = "".join(f"  {name} = {{{bib_text(value)}}},\n" for name, value in fields)
        chunks.append(f"@{output_type}{{{record['conversion_id']},\n{body}}}\n")
    return "\n".join(chunks).encode("utf-8")


def split_pages(value: str) -> tuple[str, str | None]:
    match = re.fullmatch(r"(.+?)(?:--|–|—|-)(.+)", value)
    return (match.group(1), match.group(2)) if match else (value, None)


def safe_ris_value(value: Any, context: str) -> str:
    """Allow LF continuations but reject every other splitlines() boundary."""
    text = str(value)
    require(not re.search(r"\r(?!\n)", text),
            f"unsafe RIS {context}: decoded value contains a lone CR")
    require(re.search(r"[\v\f\x1c-\x1e\x85\u2028\u2029]", text) is None,
            f"unsafe RIS {context}: decoded value contains a non-LF Unicode/control line boundary")
    text = normalized_newline(text)
    for continuation in text.split("\n")[1:]:
        require(RIS_TAG_RE.match(continuation) is None,
                f"unsafe RIS {context}: continuation line is tag-like: {continuation[:40]!r}")
    return text


def serialize_ris(records: list[dict]) -> bytes:
    type_names = {"article": "JOUR", "book": "BOOK", "inproceedings": "CONF",
                  "incollection": "CHAP", "thesis": "THES", "report": "RPRT",
                  "webpage": "ELEC", "misc": "GEN", "proceedings": "CONF"}
    output: list[str] = []
    for record in records:
        output_type = (record["source_type"].upper() if record["source_format"] == "ris" and
                       record["source_type"].upper() in RIS_TYPES else type_names.get(record["type"], "GEN"))
        lines = [f"TY  - {safe_ris_value(output_type, 'TY')}"]
        lines.extend(f"AU  - {safe_ris_value(plain_author(author), 'AU')}" for author in record["authors"])
        for key, tag in (("title", "TI"), ("year", "PY"), ("doi", "DO"),
                         ("pmid", "PMID"), ("arxiv", "ARXIV"), ("venue", "JO"),
                         ("volume", "VL"), ("issue", "IS"), ("article_number", "C7")):
            if record[key]:
                lines.append(f"{tag}  - {safe_ris_value(record[key], tag)}")
        if record["pages"]:
            start, end = split_pages(str(record["pages"]))
            lines.append(f"SP  - {safe_ris_value(start, 'SP')}")
            if end is not None:
                lines.append(f"EP  - {safe_ris_value(end, 'EP')}")
        lines.append("ER  - ")
        output.append("\n".join(lines))
    return ("\n\n".join(output) + "\n").encode("utf-8")


def csl_author(author: dict) -> dict:
    return copy.deepcopy(author)


def serialize_csl_json(records: list[dict]) -> bytes:
    result: list[dict] = []
    for record in records:
        default_type = next((key for key, value in CSL_TYPES.items()
                             if value == record["type"] and key in {
                                 "article-journal", "book", "chapter", "paper-conference",
                                 "thesis", "report", "webpage", "document", "proceedings"}), "document")
        output_type = (record["source_type"] if record["source_format"] == "csl-json" and
                       record["source_type"] in CSL_TYPES else default_type)
        item: dict[str, Any] = {"id": record["conversion_id"], "type": output_type}
        if record["title"]:
            item["title"] = record["title"]
        if record["authors"]:
            item["author"] = [csl_author(author) for author in record["authors"]]
        if record["date_parts"] is not None:
            item["issued"] = {"date-parts": copy.deepcopy(record["date_parts"])}
        elif record["year"]:
            item["issued"] = ({"date-parts": [[int(record["year"])]]}
                              if re.fullmatch(r"[0-9]+", record["year"])
                              else {"literal": record["year"]})
        for key, target in (("doi", "DOI"), ("pmid", "PMID"), ("arxiv", "arXiv"),
                            ("venue", "container-title"), ("volume", "volume"),
                            ("issue", "issue"), ("pages", "page"),
                            ("article_number", "article-number")):
            if record[key]:
                item[target] = record[key]
        result.append(item)
    return json_bytes(result)


def add_target_limitations(records: list[dict], target: str) -> None:
    for record in records:
        if target != "csl-json" and record["date_parts"] is not None:
            if record["date_parts"][0][1:]:
                add_unmapped(record, "issued.date-parts", [record["date_parts"][0][1:]],
                             f"{target} output conservatively retains only the publication year")
            if len(record["date_parts"]) > 1:
                add_unmapped(record, "issued.date-parts", record["date_parts"][1:],
                             f"{target} output cannot represent additional date-parts ranges")
        if target != "csl-json" and record["source_format"] == "csl-json" and record["source_type"] in {
                "article", "article-magazine", "article-newspaper"}:
            add_unmapped(record, "type", [record["source_type"]],
                         f"{target} output does not retain this CSL article subtype")
        if target != "bibtex" and record["source_format"] == "bibtex" and record["source_type"] in {
                "mastersthesis", "phdthesis"}:
            add_unmapped(record, "@type", [record["source_type"]],
                         f"{target} output does not retain the thesis subtype")
        if target != "csl-json":
            for index, author in enumerate(record["authors"]):
                extras = {key: value for key, value in author.items()
                          if key not in {"family", "given", "literal"}}
                if extras:
                    add_unmapped(record, f"author[{index}]", [extras],
                                 f"{target} output cannot safely represent additional structured name particles/suffixes")


def public_record(record: dict) -> dict:
    return {key: copy.deepcopy(record.get(key)) for key in (
        "source_index", "source_format", "source_id", "source_type", "type", "title",
        "authors", "year", "date_parts", "date_literal", "doi", "pmid", "arxiv",
        "venue", "volume", "issue", "pages", "article_number", "locator", "raw_record",
        "conversion_id") if key in record}


def conversion_report_record(record: dict) -> dict:
    return {
        "record_index": record["source_index"] + 1,
        "record_id": record["conversion_id"],
        "source_locator": record["locator"],
        "raw_record": copy.deepcopy(record["raw_record"]),
        "mapped_fields": copy.deepcopy(record["mapped_fields"]),
        "unmapped_fields": copy.deepcopy(record["unmapped_fields"]),
        "warnings": list(dict.fromkeys(record["warnings"])),
    }


def run_convert(args: argparse.Namespace) -> int:
    require_distinct([("input", args.input), ("output", args.output), ("report", args.report)])
    records, source = parse_library(args.input, args.from_format)
    assign_conversion_ids(records)
    add_target_limitations(records, args.to)
    if args.to == "bibtex":
        output_data = serialize_bibtex(records)
    elif args.to == "ris":
        output_data = serialize_ris(records)
    else:
        output_data = serialize_csl_json(records)
    report_records = [conversion_report_record(record) for record in records]
    lossless_issues = sum(bool(record["unmapped_fields"]) for record in report_records)
    warning_count = sum(len(record["warnings"]) for record in report_records)
    report = {
        "schema_version": CONVERSION_REPORT_SCHEMA,
        "status": "pass_with_warnings" if warning_count else "pass",
        "input": source,
        "output": {"path": str(absolute(args.output)), "format": args.to,
                   "sha256": sha256_bytes(output_data), "encoding": "utf-8", "newline": "lf"},
        "counts": {"input_records": len(records), "output_records": len(records),
                   "records_with_unmapped_fields": lossless_issues, "warnings": warning_count},
        "records": report_records,
        "warnings": [f"{record['source_locator']}: {warning}"
                     for record in report_records for warning in record["warnings"]],
        "require_lossless": bool(args.require_lossless),
        "scope": "Syntax conversion only; no journal-style rendering, identity inference, or external metadata verification.",
    }
    atomic_write_bytes(args.output, output_data)
    write_json_atomic(args.report, report)
    print(json.dumps({"status": report["status"], "output": str(args.output),
                      "records": len(records)}, ensure_ascii=False))
    return 2 if args.require_lossless and lossless_issues else 0


# ---------------------------------------------------------------------------
# Manuscript source lines and bibliography extraction


def source_lines(text: str) -> list[dict]:
    lines: list[dict] = []
    position = 0
    while position < len(text):
        newline = text.find("\n", position)
        if newline < 0:
            content_end = len(text)
            end = len(text)
        else:
            content_end = newline - 1 if newline > position and text[newline - 1] == "\r" else newline
            end = newline + 1
        lines.append({"start": position, "end": content_end, "end_with_newline": end,
                      "text": text[position:content_end]})
        position = end
    return lines


BIB_HEADING_RE = re.compile(r"^(?:references|bibliography|参考文献)\s*[:：]?$", re.IGNORECASE)
BIB_ENTRY_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?:(?P<bracket>\[(?P<bracket_number>[0-9]+)\])|"
    r"(?P<fullwidth>［(?P<fullwidth_number>[0-9]+)］)|"
    r"(?P<dot>(?P<dot_number>[0-9]+)\.))(?P<separator>[ \t]*)(?P<text>.*)$"
)


def bibliography_heading(line: str, manuscript_format: str) -> bool:
    candidate = line.strip()
    if manuscript_format == "markdown":
        match = re.fullmatch(r"#{1,6}[ \t]+(.+?)[ \t]*#*", candidate)
        if match:
            candidate = match.group(1).strip()
    return BIB_HEADING_RE.fullmatch(candidate) is not None


def parse_bibliography_tail(lines: list[dict], heading_index: int, text: str) -> dict | None:
    index = heading_index + 1
    while index < len(lines) and not lines[index]["text"].strip():
        index += 1
    if index >= len(lines) or BIB_ENTRY_RE.match(lines[index]["text"]) is None:
        return None
    entries: list[dict] = []
    current: dict | None = None
    while index < len(lines):
        line = lines[index]
        if not line["text"].strip():
            index += 1
            continue
        match = BIB_ENTRY_RE.match(line["text"])
        if match:
            if current is not None:
                entries.append(current)
            style = "bracket" if match.group("bracket") else "fullwidth_bracket" if match.group("fullwidth") else "dot"
            number_text = (match.group("bracket_number") or match.group("fullwidth_number") or
                           match.group("dot_number"))
            prefix_length = match.start("text")
            current = {
                "number": int(number_text), "prefix_style": style,
                "indent": match.group("indent"), "separator": match.group("separator"),
                "prefix": line["text"][:prefix_length], "formatted_text": match.group("text"),
                "start": line["start"], "end": line["end"], "last_line_end": line["end"],
            }
        else:
            require(current is not None, "internal bibliography parser state error")
            if not re.match(r"^[ \t]+\S", line["text"]):
                return None
            current["formatted_text"] += text[current["last_line_end"]:line["end"]]
            current["end"] = line["end"]
            current["last_line_end"] = line["end"]
        index += 1
    if current is not None:
        entries.append(current)
    if not entries or any(not str(entry["formatted_text"]).strip() for entry in entries):
        return None
    styles = {entry["prefix_style"] for entry in entries}
    require(len(styles) == 1, "mixed bibliography prefix styles are not supported")
    return {"entries": entries, "heading_index": heading_index}


def find_bibliography(lines: list[dict], text: str, manuscript_format: str) -> dict | None:
    fenced: set[int] = set()
    if manuscript_format == "markdown":
        active_fence: tuple[str, int] | None = None
        for index, line in enumerate(lines):
            if active_fence is not None:
                fenced.add(index)
                if is_fence_close(line["text"], *active_fence):
                    active_fence = None
            else:
                fence = markdown_fence(line["text"])
                if fence:
                    fenced.add(index)
                    active_fence = fence
    found: dict | None = None
    for index, line in enumerate(lines):
        if index not in fenced and bibliography_heading(line["text"], manuscript_format):
            candidate = parse_bibliography_tail(lines, index, text)
            if candidate is not None:
                found = candidate
    return found


def markdown_fence(line: str) -> tuple[str, int] | None:
    match = re.match(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$", line)
    return (match.group(1)[0], len(match.group(1))) if match else None


def is_fence_close(line: str, character: str, length: int) -> bool:
    return re.fullmatch(rf"[ ]{{0,3}}{re.escape(character)}{{{length},}}[ \t]*", line) is not None


def make_origin(path: Path, start: int, end: int, text: str, **extra: Any) -> dict:
    return {"path": str(absolute(path)), "start": start, "end": end,
            "original_text": text[start:end], **extra}


def block_id(index: int) -> str:
    return f"block-{index + 1:04d}"


def visible_identifiers(formatted_text: str) -> tuple[dict[str, str], list[str]]:
    result = {"doi": "", "pmid": "", "arxiv_id": ""}
    warnings: list[str] = []
    patterns = {
        "doi": re.compile(r"(?i)(?<![0-9a-z])(10\.[0-9]{4,9}/[^\s<>]+)"),
        "pmid": re.compile(r"(?i)(?:\bpmid:\s*|https?://pubmed\.ncbi\.nlm\.nih\.gov/)([1-9][0-9]*)"),
        "arxiv_id": re.compile(r"(?i)(?:\barxiv:\s*|https?://arxiv\.org/(?:abs|pdf)/)([a-z0-9./-]+)"),
    }
    for key, pattern in patterns.items():
        kind = "arxiv" if key == "arxiv_id" else key
        values = []
        for match in pattern.finditer(formatted_text):
            normalized = normalize_identifier(kind, match.group(1))
            if normalized and normalized not in values:
                values.append(normalized)
        if len(values) == 1:
            result[key] = values[0]
        elif len(values) > 1:
            warnings.append(f"multiple distinct {kind} identifiers; none selected automatically")
    return result, warnings


def stable_reference_ids(entries: list[dict]) -> list[str]:
    counts: Counter[str] = Counter()
    result = []
    for entry in entries:
        digest = sha256_text(entry["formatted_text"])
        counts[digest] += 1
        result.append(f"ref-{digest}" + (f"-{counts[digest]}" if counts[digest] > 1 else ""))
    return result


def extract_workspace(path: Path, raw: bytes, case_id: str,
                      manuscript_format: str | None = None) -> dict:
    text, encoding = decode_utf8(raw, path, "manuscript")
    newline = newline_metadata(text)
    if manuscript_format is None:
        suffix = path.suffix.casefold()
        require(suffix in {".txt", ".md", ".markdown"},
                f"manuscript must be a .txt, .md, or .markdown file: {path}")
        manuscript_format = "markdown" if suffix in {".md", ".markdown"} else "txt"
    require(manuscript_format in {"txt", "markdown"}, f"unsupported manuscript format: {manuscript_format}")
    lines = source_lines(text)
    bibliography = find_bibliography(lines, text, manuscript_format)
    body_limit = lines[bibliography["heading_index"]]["start"] if bibliography else len(text)

    blocks: list[dict] = []
    block_spans: list[dict] = []
    section = ""
    index = 0
    body_lines = [line for line in lines if line["start"] < body_limit]
    while index < len(body_lines):
        line = body_lines[index]
        if not line["text"].strip():
            index += 1
            continue
        fence = markdown_fence(line["text"]) if manuscript_format == "markdown" else None
        heading = (re.fullmatch(r"[ ]{0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*", line["text"])
                   if manuscript_format == "markdown" else None)
        if fence:
            start_index = index
            index += 1
            while index < len(body_lines) and not is_fence_close(body_lines[index]["text"], *fence):
                index += 1
            if index < len(body_lines):
                index += 1
            last = body_lines[index - 1]
            kind = "code"
            parse_numeric = False
            reason = "Markdown fenced code block"
        elif heading:
            start_index = index
            last = line
            index += 1
            kind = "heading"
            parse_numeric = True
            reason = ""
            section = heading.group(2).strip()
        else:
            start_index = index
            index += 1
            while index < len(body_lines):
                candidate = body_lines[index]
                if not candidate["text"].strip():
                    break
                if manuscript_format == "markdown" and (markdown_fence(candidate["text"]) or
                        re.fullmatch(r"[ ]{0,3}#{1,6}[ \t]+.+?", candidate["text"])):
                    break
                index += 1
            last = body_lines[index - 1]
            kind = "paragraph"
            parse_numeric = True
            reason = ""
        start = body_lines[start_index]["start"]
        end = last["end"]
        identifier = block_id(len(blocks))
        origin = make_origin(path, start, end, text)
        block = {"block_id": identifier, "text": text[start:end], "section": section,
                 "kind": kind, "parse_numeric_citations": parse_numeric,
                 "exclude_spans": [], "origin": origin}
        if reason:
            block["exclusion_reason"] = reason
        blocks.append(block)
        block_spans.append({"role": "block", "block_id": identifier, **copy.deepcopy(origin)})

    references: list[dict] = []
    visible_entries: list[dict] = []
    bibliography_manifest: dict | None = None
    import_warnings: list[str] = []
    if bibliography:
        entries = bibliography["entries"]
        seen_formatted: dict[str, int] = {}
        for entry in entries:
            formatted = entry["formatted_text"]
            if formatted in seen_formatted:
                raise InputError(
                    f"exact duplicate visible bibliography entries at original numbers "
                    f"{seen_formatted[formatted]} and {entry['number']} cannot be tracked safely; "
                    "resolve them through the manual dedup workflow before import")
            seen_formatted[formatted] = entry["number"]
        identifiers = stable_reference_ids(entries)
        entry_manifest = []
        for entry, reference_id in zip(entries, identifiers):
            origin = make_origin(Path(path), entry["start"], entry["end"], text,
                                 prefix_style=entry["prefix_style"], prefix=entry["prefix"],
                                 visible_number=entry["number"])
            locator = f"bibliography entry at characters {entry['start']}:{entry['end']}"
            extracted, warnings = visible_identifiers(entry["formatted_text"])
            import_warnings.extend(f"{reference_id}: {warning}" for warning in warnings)
            references.append({
                "reference_id": reference_id, "canonical_id": reference_id,
                "number": entry["number"], "in_bibliography": True,
                "title": "", "authors": [], "year": "", **extracted,
                "venue": "", "volume": "", "issue": "", "pages": "", "article_number": "",
                "origin": {"path": str(absolute(path)), "locator": locator, **{key: value for key, value in origin.items() if key != "path"}},
                "verification": {"status": "unverified", "checked_fields": [],
                                 "field_comparisons": {}, "reason": "visible bibliography and local library only"},
                "merge_evidence": None,
            })
            visible_entries.append({"reference_id": reference_id, "number": entry["number"],
                                    "formatted_text": entry["formatted_text"],
                                    "origin": copy.deepcopy(origin)})
            entry_manifest.append({"role": "bibliography_entry", "reference_id": reference_id,
                                   **copy.deepcopy(origin)})
        heading_line = lines[bibliography["heading_index"]]
        first, last = entries[0], entries[-1]
        region_origin = make_origin(path, first["start"], last["end"], text,
                                    prefix_style=first["prefix_style"])
        bibliography_manifest = {
            "heading": make_origin(path, heading_line["start"], heading_line["end"], text),
            "region": region_origin,
            "prefix_style": first["prefix_style"],
            "prefix": {"indent": first["indent"], "separator": first["separator"]},
            "entry_order": [{"reference_id": reference_id, "number": entry["number"]}
                            for reference_id, entry in zip(identifiers, entries)],
            "entry_spans": entry_manifest,
        }

    source_path = absolute(path)
    manifest = {
        "manifest_version": "citation-io/v1",
        "source": {"path": str(source_path), "sha256": sha256_bytes(raw),
                   "format": manuscript_format, "encoding": encoding, "newline": newline,
                   "size_bytes": len(raw), "span_encoding": "Unicode code points after optional BOM; [start,end)"},
        "blocks": [{"block_id": block["block_id"], "kind": block["kind"],
                    "section": block["section"], "parse_numeric_citations": block["parse_numeric_citations"],
                    "start": block["origin"]["start"], "end": block["origin"]["end"],
                    "original_text": block["origin"]["original_text"]}
                   for block in blocks],
        "source_spans": block_spans + (bibliography_manifest["entry_spans"] if bibliography_manifest else []),
        "bibliography": bibliography_manifest,
        "library": None,
        "report_information": {"schema_version": IMPORT_REPORT_SCHEMA, "warnings": import_warnings},
    }
    return {
        "schema_version": SCHEMA, "case_id": case_id, "citation_mode": "numeric",
        "source_artifact": None,
        "numeric_style": {"sort": True, "collapse_ranges": False, "delimiter": ", ", "range_dash": "–"},
        "blocks": blocks, "references": references, "bibliography_entries": visible_entries,
        "citation_links": [], "allow_uncited_bibliography": False,
        "library_records": [], "io_manifest": manifest,
    }


# ---------------------------------------------------------------------------
# Import and exact-DOI library binding


def library_record_for_import(record: dict, source: dict) -> dict:
    raw_identity = json.dumps(record["raw_record"], ensure_ascii=False, sort_keys=True, default=str)
    digest = sha256_text(f"{source['format']}\0{record['source_index']}\0{raw_identity}")
    return {
        "library_record_id": f"lib-{digest[:24]}",
        **public_record(record),
        "origin": {"path": source["path"], "locator": record["locator"]},
        "binding_status": "unresolved", "bound_reference_id": None,
        "binding_basis": None,
    }


def bind_exact_dois(workspace: dict, records: list[dict], library_records: list[dict]) -> tuple[int, list[str]]:
    visible_by_doi: dict[str, list[dict]] = {}
    for reference in workspace["references"]:
        doi = normalize_identifier("doi", reference.get("doi"))
        if doi:
            visible_by_doi.setdefault(doi, []).append(reference)
    library_by_doi: dict[str, list[tuple[dict, dict]]] = {}
    for record, imported in zip(records, library_records):
        doi = normalize_identifier("doi", record.get("doi"))
        if doi:
            library_by_doi.setdefault(doi, []).append((record, imported))
    bound = 0
    warnings: list[str] = []
    for doi in sorted(set(visible_by_doi) | set(library_by_doi)):
        visible = visible_by_doi.get(doi, [])
        library = library_by_doi.get(doi, [])
        if len(visible) == 1 and len(library) == 1:
            reference = visible[0]
            record, imported = library[0]
            reference["visible_metadata"] = {"title": "", "authors": [], "year": "",
                                             "doi": reference.get("doi", "")}
            for source_key, target_key in (("title", "title"), ("authors", "authors"), ("year", "year"),
                                           ("pmid", "pmid"), ("arxiv", "arxiv_id"), ("venue", "venue"),
                                           ("volume", "volume"), ("issue", "issue"), ("pages", "pages"),
                                           ("article_number", "article_number")):
                if record.get(source_key):
                    reference[target_key] = copy.deepcopy(record[source_key])
            reference["doi"] = doi
            reference["library_provenance"] = {
                "library_record_id": imported["library_record_id"],
                "origin": copy.deepcopy(imported["origin"]), "binding_basis": "unique exact normalized DOI",
            }
            imported["binding_status"] = "bound"
            imported["bound_reference_id"] = reference["reference_id"]
            imported["binding_basis"] = "unique exact normalized DOI"
            bound += 1
        elif visible and library:
            warnings.append(f"DOI {doi} is not unique across visible entries/library records; no binding made")
    return bound, warnings


def run_import(args: argparse.Namespace) -> int:
    require_distinct([("case", args.case), ("manuscript", args.manuscript), ("library", args.library),
                      ("workspace output", args.output), ("report", args.report)])
    case = load_json(args.case, "case")
    require(isinstance(case, dict), "case root must be a JSON object")
    case_id = case.get("case_id")
    require(isinstance(case_id, str) and bool(case_id.strip()), "case_id must be a non-empty string")
    manuscript_raw = read_bytes(args.manuscript, "manuscript")
    workspace = extract_workspace(args.manuscript, manuscript_raw, case_id)
    workspace["io_manifest"]["case"] = {"path": str(absolute(args.case))}
    require(bool(workspace["blocks"]), "manuscript has no body blocks before the bibliography")
    records, library_source = parse_library(args.library)
    library_records = [library_record_for_import(record, library_source) for record in records]
    bound, binding_warnings = bind_exact_dois(workspace, records, library_records)
    workspace["library_records"] = library_records
    warnings = workspace["io_manifest"]["report_information"]["warnings"] + binding_warnings
    if len(workspace["references"]) == 0:
        warnings.append("no terminal numeric bibliography was detected")
    unresolved = sum(record["binding_status"] == "unresolved" for record in library_records)
    workspace["io_manifest"]["library"] = {
        **library_source,
        "import_records": [{"library_record_id": record["library_record_id"],
                            "source_locator": record["locator"],
                            "binding_status": record["binding_status"],
                            "bound_reference_id": record["bound_reference_id"]}
                           for record in library_records],
        "report_information": {"schema_version": IMPORT_REPORT_SCHEMA,
                               "bound_records": bound, "unresolved_records": unresolved},
    }
    workspace["io_manifest"]["report_information"] = {
        "schema_version": IMPORT_REPORT_SCHEMA,
        "status": "pass_with_warnings" if warnings or unresolved else "pass",
        "warnings": warnings, "bound_records": bound, "unresolved_records": unresolved,
    }
    workspace_hash = write_json_atomic(args.output, workspace)
    report = {
        "schema_version": IMPORT_REPORT_SCHEMA, "case_id": case_id,
        "status": workspace["io_manifest"]["report_information"]["status"],
        "source": copy.deepcopy(workspace["io_manifest"]["source"]),
        "workspace": {"path": str(absolute(args.output)), "sha256": workspace_hash},
        "library": copy.deepcopy(workspace["io_manifest"]["library"]),
        "counts": {"blocks": len(workspace["blocks"]), "visible_references": len(workspace["references"]),
                   "library_records": len(records), "bound_records": bound,
                   "unresolved_records": unresolved, "warnings": len(warnings)},
        "warnings": warnings, "errors": [],
        "scope": "Deterministic extraction and exact-DOI binding only; citation candidates are not classified and metadata remains unverified.",
    }
    write_json_atomic(args.report, report)
    print(json.dumps({"status": report["status"], "workspace": str(args.output),
                      "references": len(workspace["references"])}, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------------------
# Verified apply and fresh final extraction


def validate_original_span(span: Any, text: str, context: str) -> None:
    require(isinstance(span, dict), f"{context}: origin/span must be an object")
    require(all(key in span for key in ("start", "end", "original_text")),
            f"{context}: span requires start, end, and original_text")
    start, end = span["start"], span["end"]
    require(isinstance(start, int) and not isinstance(start, bool) and
            isinstance(end, int) and not isinstance(end, bool) and 0 <= start <= end <= len(text),
            f"{context}: out-of-range or invalid span {start}:{end} for source length {len(text)}")
    require(isinstance(span["original_text"], str) and text[start:end] == span["original_text"],
            f"{context}: original span is stale or does not match source bytes/text")


def validate_exclusion_span(span: Any, text: str, context: str) -> None:
    require(isinstance(span, dict), f"{context}: exclusion must be an object")
    start, end = span.get("start"), span.get("end")
    require(isinstance(start, int) and not isinstance(start, bool) and
            isinstance(end, int) and not isinstance(end, bool) and 0 <= start < end <= len(text),
            f"{context}: exclusion span is out of range")
    require(bool(str(span.get("reason") or "").strip()), f"{context}: exclusion needs a reason")


def validate_all_manifest_spans(value: Any, text: str, context: str = "io_manifest") -> int:
    count = 0
    if isinstance(value, dict):
        if any(key in value for key in ("start", "end", "original_text")):
            validate_original_span(value, text, context)
            count += 1
        for key, child in value.items():
            count += validate_all_manifest_spans(child, text, f"{context}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            count += validate_all_manifest_spans(child, text, f"{context}[{index}]")
    return count


def synchronize_revised_sections(workspace: dict, manifest: dict) -> None:
    """Derive Markdown section labels from revised heading text, in block order."""
    if manifest.get("source", {}).get("format") != "markdown":
        return
    section = ""
    for index, block in enumerate(workspace.get("blocks", [])):
        if not isinstance(block, dict):
            continue
        if block.get("kind") == "heading":
            text = block.get("text")
            require(isinstance(text, str), f"blocks[{index}]: heading text must be a string")
            heading = re.fullmatch(r"[ ]{0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*", text)
            require(heading is not None,
                    f"block {block.get('block_id', index)}: revised heading is not one Markdown heading")
            section = heading.group(2).strip()
        block["section"] = section


def validate_renumbered_workspace(workspace: dict, source_text: str) -> tuple[dict, list[dict], list[dict]]:
    require(isinstance(workspace, dict), "workspace root must be an object")
    require(workspace.get("schema_version") == SCHEMA, f"schema_version must be {SCHEMA}")
    require(workspace.get("citation_mode") == "numeric", "citation_mode must be numeric")
    require(isinstance(workspace.get("case_id"), str) and workspace["case_id"], "case_id must be a non-empty string")
    manifest = workspace.get("io_manifest")
    require(isinstance(manifest, dict) and manifest.get("manifest_version") == "citation-io/v1",
            "apply requires io_manifest created by citation_io.py import")
    blocks = workspace.get("blocks")
    references = workspace.get("references")
    entries = workspace.get("bibliography_entries")
    require(isinstance(blocks, list) and blocks, "blocks must be a non-empty array")
    require(isinstance(references, list), "references must be an array")
    require(isinstance(entries, list), "bibliography_entries must be an array")
    original_blocks = manifest.get("blocks")
    require(isinstance(original_blocks, list) and len(original_blocks) == len(blocks),
            "block insertion/deletion or missing original block structure is unsupported")
    synchronize_revised_sections(workspace, manifest)
    previous_end = 0
    for index, (block, original) in enumerate(zip(blocks, original_blocks)):
        require(isinstance(block, dict) and isinstance(original, dict), f"blocks[{index}] must be objects")
        identifier = block.get("block_id")
        require(identifier == original.get("block_id"), f"blocks[{index}] block_id/order differs from import")
        for field in ("kind", "parse_numeric_citations"):
            require(block.get(field) == original.get(field), f"block {identifier}: {field} cannot change during apply")
        require(isinstance(block.get("section"), str), f"block {identifier}: section must be a string")
        if manifest["source"]["format"] != "markdown":
            require(block["section"] == original.get("section"),
                    f"block {identifier}: section cannot change during apply")
        require(isinstance(block.get("text"), str), f"block {identifier}: text must be a string")
        origin = block.get("origin")
        validate_original_span(origin, source_text, f"block {identifier} origin")
        require(origin["start"] >= previous_end, f"block {identifier}: overlapping or out-of-order body spans")
        for field in ("start", "end", "original_text"):
            require(origin.get(field) == original.get(field),
                    f"block {identifier}: origin differs from imported source span")
        previous_end = origin["end"]
        require(not re.search(r"\r(?!\n)", block["text"]), f"block {identifier}: unsupported lone CR in replacement text")
        newline = manifest["source"]["newline"]
        if newline == "crlf":
            require(not re.search(r"(?<!\r)\n", block["text"]), f"block {identifier}: LF would violate original CRLF convention")
        elif newline == "lf":
            require("\r\n" not in block["text"], f"block {identifier}: CRLF would violate original LF convention")

    bibliography = manifest.get("bibliography")
    require(isinstance(bibliography, dict), "import had no visible bibliography; apply cannot construct one")
    region = bibliography.get("region")
    validate_original_span(region, source_text, "bibliography region")
    require(previous_end <= region["start"], "body blocks overlap the bibliography region")
    original_order = bibliography.get("entry_order")
    require(isinstance(original_order, list), "bibliography entry_order is missing")
    original_ids: list[str] = []
    for item in original_order:
        require(isinstance(item, dict) and isinstance(item.get("reference_id"), str), "invalid original bibliography entry order")
        original_ids.append(item["reference_id"])
    require(len(set(original_ids)) == len(original_ids), "duplicate stable reference ID in imported bibliography")
    require(bool(entries), "final visible bibliography must retain at least one imported entry")
    visible_ids: list[str] = []
    for index, entry in enumerate(entries):
        require(isinstance(entry, dict), f"bibliography_entries[{index}] must be an object")
        reference_id = entry.get("reference_id")
        require(isinstance(reference_id, str), f"bibliography_entries[{index}] has an invalid reference_id")
        visible_ids.append(reference_id)
    require(len(set(visible_ids)) == len(visible_ids), "final visible bibliography repeats a reference ID")
    require(set(visible_ids).issubset(original_ids),
            "final visible bibliography adds an ID not present at import")
    imported_spans = bibliography.get("entry_spans")
    require(isinstance(imported_spans, list) and len(imported_spans) == len(original_ids),
            "imported bibliography entry spans are missing")
    imported_span_by_id = {span.get("reference_id"): span for span in imported_spans if isinstance(span, dict)}
    require(set(imported_span_by_id) == set(original_ids), "imported bibliography span identities are inconsistent")
    numbers: list[int] = []
    reference_by_id: dict[str, dict] = {}
    for index, reference in enumerate(references):
        require(isinstance(reference, dict), f"references[{index}] must be an object")
        reference_id = reference.get("reference_id")
        require(isinstance(reference_id, str) and bool(reference_id),
                f"references[{index}] has an invalid reference_id")
        require(reference_id not in reference_by_id, f"duplicate reference record: {reference_id}")
        reference_by_id[reference_id] = reference
    require(set(reference_by_id) == set(original_ids),
            "reference records must retain every imported ID and cannot add records during apply")
    final_ids = set(visible_ids)
    for index, entry in enumerate(entries):
        reference_id = entry["reference_id"]
        require(reference_id in reference_by_id, f"bibliography entry has unknown reference {reference_id}")
        require(isinstance(entry.get("formatted_text"), str) and entry["formatted_text"].strip(),
                f"bibliography entry {reference_id}: formatted_text must be non-empty")
        number = entry.get("number")
        require(isinstance(number, int) and not isinstance(number, bool) and number > 0,
                f"bibliography entry {reference_id}: number must be a positive integer")
        numbers.append(number)
        reference = reference_by_id[reference_id]
        require(reference.get("number") == number and reference.get("in_bibliography") is True,
                f"bibliography/reference number or inclusion mismatch for {reference_id}")
        require(reference.get("canonical_id", reference_id) == reference_id,
                f"visible bibliography entry {reference_id} must be canonical, not an alias")
        validate_original_span(entry.get("origin"), source_text, f"bibliography entry {reference_id} origin")
        imported_origin = imported_span_by_id[reference_id]
        for field in ("start", "end", "original_text", "prefix_style", "prefix"):
            require(entry["origin"].get(field) == imported_origin.get(field),
                    f"bibliography entry {reference_id}: origin differs from imported source span")
        # citation_audit renumber changes numbers only.  Arbitrary visible-text rewriting
        # would invalidate the content-derived stable ID and is deliberately out of scope.
        prefix = entry["origin"].get("prefix", "")
        original_entry = entry["origin"]["original_text"]
        require(original_entry.startswith(prefix), f"bibliography entry {reference_id}: original prefix is stale")
        original_formatted = original_entry[len(prefix):]
        require(entry["formatted_text"] == original_formatted,
                f"bibliography entry {reference_id}: formatted_text changes are unsupported; edit through a reviewed workflow")

    for reference_id, reference in reference_by_id.items():
        imported_origin = imported_span_by_id[reference_id]
        reference_origin = reference.get("origin")
        validate_original_span(reference_origin, source_text, f"reference {reference_id} origin")
        for field in ("start", "end", "original_text"):
            require(reference_origin.get(field) == imported_origin.get(field),
                    f"reference {reference_id}: origin differs from its imported bibliography span")
        canonical_id = reference.get("canonical_id", reference_id)
        require(isinstance(canonical_id, str) and canonical_id in reference_by_id,
                f"reference {reference_id}: unknown canonical_id {canonical_id}")
        canonical = reference_by_id[canonical_id]
        require(canonical.get("canonical_id", canonical_id) == canonical_id,
                f"reference {reference_id}: canonical_id must point directly to a canonical record")
        if reference_id not in final_ids:
            require(reference.get("in_bibliography") is False and reference.get("number") is None,
                    f"excluded reference {reference_id} must have in_bibliography=false and number=null")
            if canonical_id != reference_id:
                require(canonical_id in final_ids,
                        f"alias {reference_id}: canonical target must remain in the final visible bibliography")
                merge = reference.get("merge_evidence")
                require(isinstance(merge, dict) and bool(str(merge.get("reason") or "").strip()) and
                        bool(str(merge.get("evidence") or "").strip()),
                        f"alias {reference_id}: merge_evidence requires non-empty reason and evidence")

    entry_by_id = {entry["reference_id"]: entry for entry in entries}
    previous_entry_end = region["start"]
    for reference_id in original_ids:
        if reference_id not in entry_by_id:
            continue
        origin = entry_by_id[reference_id]["origin"]
        require(origin["start"] >= previous_entry_end and origin["end"] <= region["end"],
                f"bibliography entry {reference_id}: overlapping or out-of-range bibliography spans")
        require(origin.get("prefix_style") == bibliography.get("prefix_style"),
                f"bibliography entry {reference_id}: unsupported prefix-style change")
        previous_entry_end = origin["end"]
    require(len(set(numbers)) == len(numbers), "duplicate renumbered bibliography numbers")
    require(sorted(numbers) == list(range(1, len(numbers) + 1)),
            "renumbered bibliography numbers must be contiguous 1..N")
    return manifest, blocks, entries


def render_prefix(style: str, number: int, indent: str, separator: str) -> str:
    if style == "bracket":
        return f"{indent}[{number}]{separator}"
    if style == "fullwidth_bracket":
        return f"{indent}［{number}］{separator}"
    if style == "dot":
        return f"{indent}{number}.{separator}"
    raise InputError(f"unsupported bibliography prefix style: {style}")


def render_bibliography(entries: list[dict], bibliography: dict, newline: str) -> str:
    style = bibliography.get("prefix_style")
    prefix = bibliography.get("prefix")
    require(isinstance(prefix, dict), "bibliography prefix metadata is missing")
    indent, separator = prefix.get("indent"), prefix.get("separator")
    require(isinstance(indent, str) and isinstance(separator, str), "invalid bibliography indentation/separator")
    rendered = []
    for entry in sorted(entries, key=lambda item: item["number"]):
        formatted = entry["formatted_text"]
        if newline:
            formatted = formatted.replace("\r\n", "\n").replace("\n", newline)
        else:
            require("\n" not in formatted and "\r" not in formatted,
                    "cannot render multiline bibliography into a source with no newline convention")
        rendered.append(render_prefix(style, entry["number"], indent, separator) + formatted)
    return newline.join(rendered)


def check_nonoverlap(edits: list[tuple[int, int, str, str]]) -> None:
    previous_end = -1
    previous_name = ""
    for start, end, _, name in sorted(edits, key=lambda item: (item[0], item[1])):
        require(start >= previous_end, f"overlapping source edit spans: {previous_name} and {name}")
        previous_end = end
        previous_name = name


def verify_fresh_against_renumbered(fresh: dict, workspace: dict) -> None:
    expected_blocks = workspace["blocks"]
    actual_blocks = fresh["blocks"]
    require(len(actual_blocks) == len(expected_blocks), "verification failed: body block count changed after write")
    for expected, actual in zip(expected_blocks, actual_blocks):
        for field in ("block_id", "kind", "section", "parse_numeric_citations", "text"):
            require(actual.get(field) == expected.get(field),
                    f"verification failed: body block {expected.get('block_id')} differs in {field}")
    expected_entries = sorted(workspace["bibliography_entries"], key=lambda item: item["number"])
    actual_entries = fresh["bibliography_entries"]
    require(len(actual_entries) == len(expected_entries), "verification failed: bibliography entry count changed after write")
    for expected, actual in zip(expected_entries, actual_entries):
        for field in ("reference_id", "number", "formatted_text"):
            require(actual.get(field) == expected.get(field),
                    f"verification failed: visible bibliography entry {expected.get('reference_id')} differs in {field}")


def carry_safe_metadata(fresh: dict, workspace: dict, output: Path, output_hash: str) -> None:
    fresh["numeric_style"] = copy.deepcopy(workspace.get("numeric_style", fresh["numeric_style"]))
    fresh["allow_uncited_bibliography"] = workspace.get("allow_uncited_bibliography", False)
    old_entries = {entry["reference_id"]: entry for entry in workspace["bibliography_entries"]}
    old_references = {reference["reference_id"]: reference for reference in workspace["references"]}
    new_entries = {entry["reference_id"]: entry for entry in fresh["bibliography_entries"]}
    final_ids = set(new_entries)
    protected = {"reference_id", "number", "in_bibliography", "origin"}
    for reference in fresh["references"]:
        reference_id = reference["reference_id"]
        old = old_references.get(reference_id)
        old_entry = old_entries.get(reference_id)
        new_entry = new_entries.get(reference_id)
        if old is None or old_entry is None or new_entry is None:
            continue
        if old_entry["formatted_text"] != new_entry["formatted_text"]:
            continue
        for key, value in old.items():
            if key not in protected:
                reference[key] = copy.deepcopy(value)

    # Fresh text extraction can see only retained visible entries.  Carry the
    # validated excluded/canonical/alias records without inventing fresh spans.
    carried_ids = set(final_ids)
    for reference_id, old in old_references.items():
        if reference_id not in final_ids:
            fresh["references"].append(copy.deepcopy(old))
            carried_ids.add(reference_id)

    # Fresh extraction intentionally supplies no occurrence classifications or links.
    fresh.pop("citation_occurrences", None)
    fresh.pop("duplicate_candidates", None)
    fresh.pop("number_map", None)
    fresh["citation_links"] = []
    carried_library = []
    for record in workspace.get("library_records", []):
        if not isinstance(record, dict):
            continue
        if record.get("binding_status") != "bound":
            carried_library.append(copy.deepcopy(record))
            continue
        reference_id = record.get("bound_reference_id")
        if reference_id not in carried_ids:
            continue
        if reference_id in final_ids:
            if (reference_id not in old_entries or
                    old_entries[reference_id]["formatted_text"] != new_entries[reference_id]["formatted_text"]):
                continue
        carried_library.append(copy.deepcopy(record))
    fresh["library_records"] = carried_library
    if isinstance(workspace["io_manifest"].get("case"), dict):
        fresh["io_manifest"]["case"] = copy.deepcopy(workspace["io_manifest"]["case"])
    if isinstance(workspace["io_manifest"].get("library"), dict):
        fresh["io_manifest"]["library"] = copy.deepcopy(workspace["io_manifest"]["library"])
    fresh["io_manifest"]["report_information"] = {
        "schema_version": APPLY_REPORT_SCHEMA,
        "status": "fresh extraction complete; prepare and classification required",
        "occurrence_classifications_carried": False, "citation_links_carried": False,
    }
    fresh["source_artifact"] = {"path": str(absolute(output)), "sha256": output_hash,
                                "extraction_method": "citation_io.py fresh UTF-8 text/Markdown re-extraction"}


def apply_failure_report(path: Path, case_id: str, error: Exception,
                         source: dict | None = None, *, output_promoted: bool = False,
                         final_workspace_written: bool = False) -> None:
    report = {
        "schema_version": APPLY_REPORT_SCHEMA, "case_id": case_id, "status": "fail",
        "source": source, "counts": {"body_blocks_changed": 0, "bibliography_entries": 0,
                                      "original_spans_verified": 0, "errors": 1},
        "verification": {"output_promoted": output_promoted,
                         "final_workspace_written": final_workspace_written},
        "errors": [{"code": "post_promotion_failure" if output_promoted else "apply_rejected",
                    "message": str(error)}],
        "warnings": (["The verified output remains promoted; finalization did not complete."]
                     if output_promoted else []),
    }
    write_json_atomic(path, report)


def run_apply(args: argparse.Namespace) -> int:
    require_distinct([("workspace", args.workspace), ("output", args.output),
                      ("report", args.report), ("final-workspace", args.final_workspace)])
    workspace: dict = {}
    source_info: dict | None = None
    protected_named: list[tuple[str, Path]] = [("workspace", args.workspace)]
    output_promoted = False
    final_workspace_written = False
    try:
        loaded = load_json(args.workspace, "workspace")
        require(isinstance(loaded, dict), "workspace root must be an object")
        workspace = loaded
        manifest = workspace.get("io_manifest")
        require(isinstance(manifest, dict), "apply requires io_manifest from import")
        source_info = manifest.get("source") if isinstance(manifest.get("source"), dict) else None
        require(source_info is not None, "io_manifest.source is missing")
        source_path_value = source_info.get("path")
        require(isinstance(source_path_value, str) and bool(source_path_value.strip()),
                "io_manifest.source.path is missing")
        source_path = Path(source_path_value)
        protected_named = [("workspace", args.workspace), ("original manuscript", source_path)]
        for role, key in (("library", "library"), ("case", "case")):
            provenance = manifest.get(key)
            if isinstance(provenance, dict) and isinstance(provenance.get("path"), str) and provenance["path"].strip():
                protected_named.append((role, Path(provenance["path"])))
        require_distinct([*protected_named, ("output", args.output), ("report", args.report),
                          ("final-workspace", args.final_workspace)])
        original_raw = read_bytes(source_path, "original manuscript")
        require(sha256_bytes(original_raw) == source_info.get("sha256"),
                f"stale original source SHA-256: {source_path}")
        source_text, encoding = decode_utf8(original_raw, source_path, "original manuscript")
        require(encoding == source_info.get("encoding"), "original source encoding metadata differs")
        require(newline_metadata(source_text) == source_info.get("newline"), "original source newline metadata differs")
        manifest, blocks, entries = validate_renumbered_workspace(workspace, source_text)
        span_count = validate_all_manifest_spans(workspace["io_manifest"], source_text)
        # Also validate origins attached outside the additive manifest.
        for block in blocks:
            validate_original_span(block["origin"], source_text, f"block {block['block_id']} origin")
        for entry in entries:
            validate_original_span(entry["origin"], source_text,
                                   f"bibliography entry {entry['reference_id']} origin")

        bibliography = manifest["bibliography"]
        region = bibliography["region"]
        newline = newline_characters(manifest["source"]["newline"])
        replacement_bibliography = render_bibliography(entries, bibliography, newline)
        edits: list[tuple[int, int, str, str]] = []
        changed = 0
        for block in blocks:
            if block["text"] != block["origin"]["original_text"]:
                edits.append((block["origin"]["start"], block["origin"]["end"], block["text"], block["block_id"]))
                changed += 1
        edits.append((region["start"], region["end"], replacement_bibliography, "bibliography"))
        check_nonoverlap(edits)
        revised_text = source_text
        for start, end, replacement, _ in sorted(edits, key=lambda item: item[0], reverse=True):
            require(source_text[start:end] is not None, "internal source span error")
            revised_text = revised_text[:start] + replacement + revised_text[end:]
        output_data = (BOM if encoding == "utf-8-sig" else b"") + revised_text.encode("utf-8")

        for role, destination in (("output", args.output), ("final-workspace", args.final_workspace),
                                  ("report", args.report)):
            preflight_file_destination(destination, role)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        descriptor = None
        temporary: Path | None = None
        try:
            descriptor, temporary_name = tempfile.mkstemp(prefix=f".{args.output.name}.",
                                                          suffix=args.output.suffix or ".txt",
                                                          dir=args.output.parent)
            temporary = Path(temporary_name)
            with os.fdopen(descriptor, "wb") as handle:
                descriptor = None
                handle.write(output_data)
                handle.flush()
                os.fsync(handle.fileno())
            reread = temporary.read_bytes()
            require(reread == output_data, "verification failed: temporary output bytes differ after re-read")
            fresh = extract_workspace(args.output, reread, workspace["case_id"], manifest["source"]["format"])
            verify_fresh_against_renumbered(fresh, workspace)
            output_hash = sha256_bytes(reread)
            carry_safe_metadata(fresh, workspace, args.output, output_hash)
            # Preserve only validated exclusion spans, not occurrence classifications.
            old_blocks = {block["block_id"]: block for block in workspace["blocks"]}
            for block in fresh["blocks"]:
                exclusions = old_blocks[block["block_id"]].get("exclude_spans", [])
                require(isinstance(exclusions, list), f"block {block['block_id']}: exclude_spans must be an array")
                for exclusion in exclusions:
                    validate_exclusion_span(exclusion, block["text"], f"block {block['block_id']} exclusion")
                block["exclude_spans"] = copy.deepcopy(exclusions)
            # All checks that can reject the write happen before this promotion.
            os.replace(temporary, args.output)
            output_promoted = True
            temporary = None
        finally:
            if descriptor is not None:
                os.close(descriptor)
            if temporary is not None and temporary.exists():
                temporary.unlink()

        promoted_bytes = read_bytes(args.output, "promoted output")
        require(sha256_bytes(promoted_bytes) == output_hash,
                "promoted output hash differs from verified temporary output")
        final_workspace = extract_workspace(args.output, promoted_bytes, workspace["case_id"], manifest["source"]["format"])
        verify_fresh_against_renumbered(final_workspace, workspace)
        carry_safe_metadata(final_workspace, workspace, args.output, output_hash)
        old_blocks = {block["block_id"]: block for block in workspace["blocks"]}
        for block in final_workspace["blocks"]:
            block["exclude_spans"] = copy.deepcopy(old_blocks[block["block_id"]].get("exclude_spans", []))
        final_hash = write_json_atomic(args.final_workspace, final_workspace)
        final_workspace_written = True
        report = {
            "schema_version": APPLY_REPORT_SCHEMA, "case_id": workspace["case_id"], "status": "pass",
            "source": {"path": str(absolute(source_path)), "sha256": sha256_bytes(original_raw)},
            "output": {"path": str(absolute(args.output)), "sha256": output_hash},
            "final_workspace": {"path": str(absolute(args.final_workspace)), "sha256": final_hash},
            "counts": {"body_blocks_total": len(blocks), "body_blocks_changed": changed,
                       "bibliography_entries": len(entries), "edits_applied": len(edits),
                       "original_spans_verified": span_count + len(blocks) + len(entries), "errors": 0},
            "hashes": {"original_source": sha256_bytes(original_raw), "verified_output": output_hash,
                       "final_workspace": final_hash},
            "verification": {"original_source_hash": True, "original_spans": True,
                             "temporary_output_reread": True, "body_blocks_match": True,
                             "visible_bibliography_match": True, "output_promoted": True,
                             "promoted_output_reread": True, "fresh_final_extraction": True,
                             "final_workspace_written": True,
                             "occurrence_classifications_carried": False, "citation_links_carried": False},
            "errors": [], "warnings": ["Run prepare, classify every candidate, and reconstruct citation_links on the final workspace."],
        }
        write_json_atomic(args.report, report)
        print(json.dumps({"status": "pass", "output": str(args.output),
                          "final_workspace": str(args.final_workspace)}, ensure_ascii=False))
        return 0
    except (InputError, OSError) as exc:
        # A report is written only when its destination is independent of every
        # known protected input and is itself a file/nonexistent destination.
        safe_report = True
        try:
            if os.path.lexists(args.report) and not args.report.is_file():
                safe_report = False
            for _, protected_path in protected_named:
                if paths_alias(args.report, protected_path):
                    safe_report = False
                    break
        except (InputError, OSError):
            safe_report = False
        if safe_report:
            try:
                apply_failure_report(args.report, str(workspace.get("case_id", "")), exc, source_info,
                                     output_promoted=output_promoted,
                                     final_workspace_written=final_workspace_written)
            except (InputError, OSError):
                pass
        if output_promoted:
            raise PostPromotionError(str(exc)) from exc
        if isinstance(exc, InputError):
            raise
        raise InputError(str(exc)) from exc


# ---------------------------------------------------------------------------
# CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    importer = subparsers.add_parser("import", help="extract a numeric workspace and import a local library")
    importer.add_argument("--case", required=True, type=Path)
    importer.add_argument("--manuscript", required=True, type=Path)
    importer.add_argument("--library", required=True, type=Path)
    importer.add_argument("--output", required=True, type=Path)
    importer.add_argument("--report", required=True, type=Path)

    applier = subparsers.add_parser("apply", help="verify and atomically apply a renumbered workspace")
    applier.add_argument("--workspace", required=True, type=Path)
    applier.add_argument("--output", required=True, type=Path)
    applier.add_argument("--report", required=True, type=Path)
    applier.add_argument("--final-workspace", required=True, type=Path)

    converter = subparsers.add_parser("convert", help="loss-aware BibTeX/RIS/CSL-JSON syntax conversion")
    converter.add_argument("--input", required=True, type=Path)
    converter.add_argument("--from", dest="from_format", required=True,
                           choices=["auto", "bibtex", "ris", "csl-json"])
    converter.add_argument("--output", required=True, type=Path)
    converter.add_argument("--to", required=True, choices=["bibtex", "ris", "csl-json"])
    converter.add_argument("--report", required=True, type=Path)
    converter.add_argument("--require-lossless", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "import":
            return run_import(args)
        if args.command == "apply":
            return run_apply(args)
        return run_convert(args)
    except PostPromotionError as exc:
        print(f"error after output promotion: {exc}", file=sys.stderr)
        return 2
    except (InputError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Prepare, atomically renumber, and audit a normalized citation workspace.

This standard-library tool does not parse manuscripts or verify semantic support.
It checks the agent-produced representation against the actual final manuscript.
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
from collections import defaultdict


SCHEMA = "citation-workspace/v1"
SUPPORT_VALUES = {"direct", "partial", "background", "contradicted", "unsupported", "unverified"}
NUMBER = r"[0-9]+"
ITEM = rf"{NUMBER}(?:\s*[-–—]\s*{NUMBER})?"
MARKER_RE = re.compile(
    rf"(?P<open>[\[［])(?P<body>{ITEM}(?:\s*[,，;；]\s*{ITEM})*)(?P<close>[\]］])"
)
DOI_PREFIX_RE = re.compile(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", re.IGNORECASE)


class InputError(ValueError):
    """A readable, user-correctable input error."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise InputError(message)


def load_json(path: Path) -> dict:
    require(path.is_file(), f"input file does not exist: {path}")
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise InputError(f"invalid JSON in {path}: line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    except UnicodeDecodeError as exc:
        raise InputError(f"input is not valid UTF-8: {path}: {exc}") from exc
    require(isinstance(data, dict), "workspace root must be a JSON object")
    return data


def write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def validate_workspace(data: dict) -> tuple[list[dict], list[dict], list[dict]]:
    require(data.get("schema_version") == SCHEMA, f"schema_version must be {SCHEMA}")
    require(isinstance(data.get("case_id"), str) and bool(data["case_id"].strip()), "case_id must be a non-empty string")
    require(data.get("citation_mode") == "numeric", "citation_mode must be 'numeric'; use a manual audit for other modes")
    blocks = data.get("blocks")
    references = data.get("references")
    links = data.get("citation_links", [])
    entries = data.get("bibliography_entries", [])
    require(isinstance(blocks, list) and bool(blocks), "blocks must be a non-empty array")
    require(isinstance(references, list), "references must be an array")
    require(isinstance(links, list), "citation_links must be an array")
    require(isinstance(entries, list), "bibliography_entries must be an array")
    require(isinstance(data.get("allow_uncited_bibliography", False), bool),
            "allow_uncited_bibliography must be boolean")
    artifact = data.get("source_artifact")
    require(artifact is None or isinstance(artifact, dict), "source_artifact must be an object when supplied")

    block_ids = set()
    for index, block in enumerate(blocks):
        require(isinstance(block, dict), f"blocks[{index}] must be an object")
        block_id = block.get("block_id")
        require(isinstance(block_id, str) and bool(block_id.strip()), f"blocks[{index}].block_id must be non-empty")
        require(block_id not in block_ids, f"duplicate block_id: {block_id}")
        require("@" not in block_id, f"block_id cannot contain '@': {block_id}")
        block_ids.add(block_id)
        text = block.get("text")
        require(isinstance(text, str), f"block {block_id}: text must be a string")
        require(isinstance(block.get("parse_numeric_citations"), bool),
                f"block {block_id}: parse_numeric_citations must be explicitly true or false")
        excluded = block.get("exclude_spans", [])
        require(isinstance(excluded, list), f"block {block_id}: exclude_spans must be an array")
        previous_end = 0
        for span in excluded:
            require(isinstance(span, dict), f"block {block_id}: exclusion spans must be objects")
            start, end = span.get("start"), span.get("end")
            require(isinstance(start, int) and not isinstance(start, bool) and
                    isinstance(end, int) and not isinstance(end, bool) and 0 <= start < end <= len(text),
                    f"block {block_id}: invalid exclusion span {start}:{end}")
            require(start >= previous_end, f"block {block_id}: exclusion spans overlap")
            require(bool(str(span.get("reason") or "").strip()), f"block {block_id}: exclusion span needs a reason")
            previous_end = end

    reference_ids = set()
    for index, reference in enumerate(references):
        require(isinstance(reference, dict), f"references[{index}] must be an object")
        reference_id = reference.get("reference_id")
        require(isinstance(reference_id, str) and bool(reference_id.strip()), f"references[{index}].reference_id must be non-empty")
        require(reference_id not in reference_ids, f"duplicate reference_id: {reference_id}")
        reference_ids.add(reference_id)
        canonical_id = reference.get("canonical_id", reference_id)
        require(isinstance(canonical_id, str) and bool(canonical_id.strip()), f"reference {reference_id}: canonical_id must be non-empty")
        number = reference.get("number")
        require(number is None or (isinstance(number, int) and not isinstance(number, bool) and number > 0),
                f"reference {reference_id}: number must be null or a positive integer")
        require(isinstance(reference.get("in_bibliography"), bool),
                f"reference {reference_id}: in_bibliography must be boolean")
        require(isinstance(reference.get("authors", []), list), f"reference {reference_id}: authors must be an array")
        require(reference.get("origin") is None or isinstance(reference["origin"], dict),
                f"reference {reference_id}: origin must be an object")
        verification = reference.get("verification")
        require(verification is None or isinstance(verification, dict),
                f"reference {reference_id}: verification must be an object")
        if isinstance(verification, dict):
            require(verification.get("status") in {"verified", "unverified", "mismatch"},
                    f"reference {reference_id}: invalid verification status")
            require(isinstance(verification.get("checked_fields", []), list),
                    f"reference {reference_id}: checked_fields must be an array")
            require(isinstance(verification.get("field_comparisons", {}), dict),
                    f"reference {reference_id}: field_comparisons must be an object")

    for reference in references:
        canonical_id = reference.get("canonical_id", reference["reference_id"])
        require(canonical_id in reference_ids,
                f"reference {reference['reference_id']}: unknown canonical_id {canonical_id}")
        canonical = next(item for item in references if item["reference_id"] == canonical_id)
        require(canonical.get("canonical_id", canonical_id) == canonical_id,
                f"reference {reference['reference_id']}: canonical_id must point directly to a canonical record")

    for index, entry in enumerate(entries):
        require(isinstance(entry, dict), f"bibliography_entries[{index}] must be an object")
        require(entry.get("reference_id") in reference_ids, f"bibliography_entries[{index}] has unknown reference_id")
        require(isinstance(entry.get("formatted_text"), str) and bool(entry["formatted_text"].strip()),
                f"bibliography_entries[{index}].formatted_text must be non-empty")
        number = entry.get("number")
        require(isinstance(number, int) and not isinstance(number, bool) and number > 0,
                f"bibliography_entries[{index}].number must be a positive integer")

    for index, link in enumerate(links):
        require(isinstance(link, dict), f"citation_links[{index}] must be an object")
        require(isinstance(link.get("occurrence_id"), str) and bool(link["occurrence_id"]),
                f"citation_links[{index}].occurrence_id must be non-empty")
        assessments = link.get("assessments")
        require(isinstance(assessments, list), f"citation_links[{index}].assessments must be an array")
        for assessment in assessments:
            require(isinstance(assessment, dict) and isinstance(assessment.get("reference_id"), str),
                    f"citation_links[{index}] assessments must contain reference_id")
            require(isinstance(assessment.get("evidence", []), list),
                    f"citation_links[{index}] evidence must be an array")
    return blocks, references, links


def normalize_identifier(kind: str, value: object) -> str | None:
    if value is None:
        return None
    text = unicodedata.normalize("NFKC", str(value)).strip()
    if kind == "doi":
        text = DOI_PREFIX_RE.sub("", text).strip().strip("<>").casefold()
        return text if re.fullmatch(r"10\.[0-9]{4,9}/\S+", text) else None
    if kind == "pmid":
        text = re.sub(r"^(?:pmid:\s*|https?://pubmed\.ncbi\.nlm\.nih\.gov/)", "", text, flags=re.IGNORECASE).strip("/ ").casefold()
        return text if re.fullmatch(r"[1-9][0-9]*", text) else None
    if kind == "arxiv":
        text = re.sub(r"^(?:arxiv:\s*|https?://arxiv\.org/(?:abs|pdf)/)", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\.pdf$", "", text, flags=re.IGNORECASE).strip("/ ").casefold()
        text = re.sub(r"v[0-9]+$", "", text)
        valid = re.fullmatch(r"[0-9]{4}\.[0-9]{4,5}", text) or re.fullmatch(r"[a-z-]+(?:\.[a-z-]+)?/[0-9]{7}", text)
        return text if valid else None
    raise InputError(f"unsupported identifier type: {kind}")


def normalize_doi(value: object) -> str | None:
    return normalize_identifier("doi", value)


def normalized_text(value: object) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).casefold()
    return "".join(character for character in text if character.isalnum())


def first_author(reference: dict) -> str:
    authors = reference.get("authors")
    if not isinstance(authors, list) or not authors:
        return ""
    author = authors[0]
    if isinstance(author, dict):
        value = author.get("family") or author.get("literal") or author.get("name") or ""
    else:
        value = author
    return normalized_text(value)


def publication_year(reference: dict) -> str:
    match = re.search(r"(?:19|20|21)[0-9]{2}", str(reference.get("year") or ""))
    return match.group(0) if match else ""


def identifier_inputs(reference: dict) -> list[tuple[str, object]]:
    supplied = [("doi", reference.get("doi")), ("pmid", reference.get("pmid")), ("arxiv", reference.get("arxiv_id"))]
    extra = reference.get("identifiers", [])
    require(isinstance(extra, list), f"reference {reference['reference_id']}: identifiers must be an array")
    for item in extra:
        require(isinstance(item, dict) and isinstance(item.get("type"), str),
                f"reference {reference['reference_id']}: identifier entries must contain type and value")
        kind = item["type"].strip().casefold()
        require(kind in {"doi", "pmid", "arxiv"}, f"reference {reference['reference_id']}: unsupported identifier type {kind}")
        supplied.append((kind, item.get("value")))
    return supplied


def record_identifiers(reference: dict) -> dict[str, str]:
    identifiers: dict[str, str] = {}
    for kind, value in identifier_inputs(reference):
        normalized = normalize_identifier(kind, value)
        if normalized:
            previous = identifiers.get(kind)
            require(previous is None or previous == normalized,
                  f"reference {reference['reference_id']}: conflicting {kind} values")
            identifiers[kind] = normalized
    return identifiers


def duplicate_candidates(references: list[dict]) -> list[dict]:
    groups: dict[tuple[str, str], dict[str, dict]] = defaultdict(dict)
    for reference in references:
        for kind, value in record_identifiers(reference).items():
            groups[(kind, value)][reference["reference_id"]] = reference
        title = normalized_text(reference.get("title"))
        author = first_author(reference)
        year = publication_year(reference)
        if title and author and year:
            key = f"{title}|{author}|{year}"
            groups[("title_first_author_year", key)][reference["reference_id"]] = reference

    candidates = []
    for (basis, value), records_by_id in groups.items():
        records = list(records_by_id.values())
        if len(records) < 2:
            continue
        ids = list(records_by_id)
        canonical_ids = sorted({record.get("canonical_id", record["reference_id"]) for record in records})
        candidates.append({
            "basis": basis,
            "normalized_value": value,
            "reference_ids": ids,
            "canonical_ids": canonical_ids,
            "resolved": len(canonical_ids) == 1,
        })
    return sorted(candidates, key=lambda item: (item["basis"], item["normalized_value"]))


def parse_marker_numbers(body: str, context: str) -> list[int]:
    numbers: list[int] = []
    for item in re.split(r"\s*[,，;；]\s*", body.strip()):
        range_match = re.fullmatch(rf"({NUMBER})\s*[-–—]\s*({NUMBER})", item)
        if range_match:
            start, end = (int(value) for value in range_match.groups())
            require(start <= end, f"{context}: descending citation range: {item}")
            require(end - start <= 1000, f"{context}: citation range is too large: {item}")
            values = range(start, end + 1)
        else:
            require(re.fullmatch(NUMBER, item) is not None, f"{context}: invalid citation item: {item}")
            values = (int(item),)
        for value in values:
            if value not in numbers:
                numbers.append(value)
    return numbers


def extract_occurrences(blocks: list[dict]) -> list[dict]:
    occurrences = []
    for block in blocks:
        if not block["parse_numeric_citations"]:
            continue
        text = block["text"]
        excluded = block.get("exclude_spans", [])
        for match in MARKER_RE.finditer(text):
            containing = [span for span in excluded if span["start"] <= match.start() and match.end() <= span["end"]]
            if containing:
                continue
            partial_overlap = any(match.start() < span["end"] and span["start"] < match.end() for span in excluded)
            require(not partial_overlap, f"block {block['block_id']} at {match.start()}: citation candidate partially overlaps an exclusion")
            context = f"block {block['block_id']} at {match.start()}"
            opening, closing = match.group("open"), match.group("close")
            require((opening == "[" and closing == "]") or (opening == "［" and closing == "］"),
                    f"{context}: mismatched citation delimiters")
            numbers = parse_marker_numbers(match.group("body"), context)
            occurrences.append({
                "occurrence_id": f"{block['block_id']}@{match.start()}",
                "block_id": block["block_id"],
                "start": match.start(),
                "end": match.end(),
                "marker": match.group(0),
                "numbers": numbers,
                "is_citation": None,
            })
    return occurrences


def occurrence_structure(occurrence: dict) -> dict:
    return {key: occurrence.get(key) for key in ("occurrence_id", "block_id", "start", "end", "marker", "numbers")}


def reconcile_occurrences(data: dict, strict: bool) -> tuple[list[dict], bool]:
    blocks, _, _ = validate_workspace(data)
    fresh = extract_occurrences(blocks)
    stored = data.get("citation_occurrences")
    if not isinstance(stored, list):
        if strict:
            raise InputError("run prepare and classify every candidate before renumbering")
        return fresh, True
    stale = len(stored) != len(fresh) or any(
        not isinstance(old, dict) or occurrence_structure(old) != occurrence_structure(new)
        for old, new in zip(stored, fresh)
    )
    if stale:
        if strict:
            raise InputError("stored citation_occurrences are stale; run prepare and classify candidates again")
        return fresh, True
    reconciled = copy.deepcopy(fresh)
    for target, approved in zip(reconciled, stored):
        classification = approved.get("is_citation")
        require(classification is None or isinstance(classification, bool),
                f"{target['occurrence_id']}: is_citation must be true, false, or null")
        target["is_citation"] = classification
    return reconciled, False


def bibliography_map(references: list[dict], strict: bool) -> dict[int, dict]:
    mapping: dict[int, dict] = {}
    for reference in references:
        if not reference["in_bibliography"]:
            continue
        number = reference.get("number")
        if number is None:
            message = f"bibliography reference {reference['reference_id']} has null number"
            if strict:
                raise InputError(message)
            continue
        if number in mapping:
            message = f"duplicate bibliography number {number}: {mapping[number]['reference_id']} and {reference['reference_id']}"
            if strict:
                raise InputError(message)
            continue
        mapping[number] = reference
    return mapping


def checked_bibliography_entries(data: dict, references: list[dict]) -> dict[str, dict]:
    expected = {reference["reference_id"]: reference for reference in references if reference["in_bibliography"]}
    entries = data.get("bibliography_entries", [])
    require(len(entries) == len(expected),
            f"visible bibliography has {len(entries)} entries but {len(expected)} canonical records are marked for inclusion")
    result = {}
    for entry in entries:
        reference_id = entry["reference_id"]
        require(reference_id in expected, f"visible bibliography contains non-canonical or excluded record {reference_id}")
        require(reference_id not in result, f"visible bibliography repeats {reference_id}")
        require(entry["number"] == expected[reference_id].get("number"),
                f"visible bibliography number differs from record for {reference_id}")
        result[reference_id] = entry
    return result


def prepare(data: dict) -> dict:
    result = copy.deepcopy(data)
    blocks, references, _ = validate_workspace(result)
    result["citation_occurrences"] = extract_occurrences(blocks)
    result["duplicate_candidates"] = duplicate_candidates(references)
    return result


def style_options(data: dict) -> dict:
    style = data.get("numeric_style", {})
    require(isinstance(style, dict), "numeric_style must be an object")
    options = {
        "sort": style.get("sort", True),
        "collapse_ranges": style.get("collapse_ranges", False),
        "delimiter": style.get("delimiter", ", "),
        "range_dash": style.get("range_dash", "–"),
    }
    require(isinstance(options["sort"], bool) and isinstance(options["collapse_ranges"], bool),
            "numeric_style sort and collapse_ranges must be boolean")
    require(isinstance(options["delimiter"], str) and isinstance(options["range_dash"], str),
            "numeric_style delimiter and range_dash must be strings")
    require(options["delimiter"] in {",", ", ", "，", "， ", ";", "; ", "；", "； "},
            "numeric_style delimiter is not a supported citation separator")
    require(options["range_dash"] in {"-", "–", "—"},
            "numeric_style range_dash must be '-', '–', or '—'")
    require("\n" not in options["delimiter"] and "\n" not in options["range_dash"],
            "numeric_style delimiters cannot contain newlines")
    return options


def collapse_numbers(numbers: list[int]) -> list[tuple[int, int]]:
    if not numbers:
        return []
    ordered = sorted(set(numbers))
    ranges = []
    start = previous = ordered[0]
    for number in ordered[1:]:
        if number == previous + 1:
            previous = number
            continue
        ranges.append((start, previous))
        start = previous = number
    ranges.append((start, previous))
    return ranges


def format_marker(opening: str, numbers: list[int], options: dict) -> str:
    if options["collapse_ranges"]:
        parts = [str(start) if start == end else f"{start}{options['range_dash']}{end}"
                 for start, end in collapse_numbers(numbers)]
    else:
        parts = [str(number) for number in numbers]
    closing = "]" if opening == "[" else "］"
    return opening + options["delimiter"].join(parts) + closing


def renumber(data: dict) -> dict:
    result = copy.deepcopy(data)
    blocks, references, links = validate_workspace(result)
    options = style_options(result)
    occurrences, _ = reconcile_occurrences(result, strict=True)
    pending = [item["occurrence_id"] for item in occurrences if item["is_citation"] is None]
    require(not pending, f"unclassified numeric candidates: {', '.join(pending)}")
    old_map = bibliography_map(references, strict=True)
    entries = checked_bibliography_entries(result, references)

    first_seen = []
    for occurrence in occurrences:
        if not occurrence["is_citation"]:
            continue
        for number in occurrence["numbers"]:
            require(number in old_map,
                    f"{occurrence['occurrence_id']}: citation number {number} has no bibliography record")
            if number not in first_seen:
                first_seen.append(number)
    uncited = [number for number in old_map if number not in first_seen]
    if uncited and not result.get("allow_uncited_bibliography", False):
        raise InputError(f"uncited bibliography numbers require explicit resolution: {sorted(uncited)}")
    first_seen.extend(sorted(uncited))
    mapping = {old: new for new, old in enumerate(first_seen, start=1)}

    blocks_by_id = {block["block_id"]: block for block in blocks}
    occurrences_by_block: dict[str, list[dict]] = defaultdict(list)
    for occurrence in occurrences:
        occurrences_by_block[occurrence["block_id"]].append(occurrence)
    expected_new_numbers = {}
    for block_id, block_occurrences in occurrences_by_block.items():
        block = blocks_by_id[block_id]
        text = block["text"]
        for occurrence in reversed(block_occurrences):
            if not occurrence["is_citation"]:
                continue
            new_numbers = [mapping[number] for number in occurrence["numbers"]]
            new_numbers = list(dict.fromkeys(new_numbers))
            if options["sort"]:
                new_numbers.sort()
            replacement = format_marker(occurrence["marker"][0], new_numbers, options)
            reparsed = parse_marker_numbers(replacement[1:-1], f"round-trip {occurrence['occurrence_id']}")
            require(reparsed == new_numbers,
                    f"round-trip changed citation identity at {occurrence['occurrence_id']}: {reparsed} != {new_numbers}")
            expected_new_numbers[occurrence["occurrence_id"]] = new_numbers
            text = text[:occurrence["start"]] + replacement + text[occurrence["end"]:]
            delta = len(replacement) - (occurrence["end"] - occurrence["start"])
            for span in block.get("exclude_spans", []):
                if span["end"] <= occurrence["start"]:
                    continue
                if span["start"] >= occurrence["end"]:
                    span["start"] += delta
                    span["end"] += delta
                else:
                    raise InputError(f"approved citation overlaps an exclusion at {occurrence['occurrence_id']}")
        block["text"] = text

    number_map = []
    for old in first_seen:
        reference = old_map[old]
        new = mapping[old]
        reference["number"] = new
        entries[reference["reference_id"]]["number"] = new
        number_map.append({"reference_id": reference["reference_id"], "old_number": old, "new_number": new})
    result["bibliography_entries"] = sorted(entries.values(), key=lambda entry: entry["number"])

    new_occurrences = extract_occurrences(blocks)
    require(len(new_occurrences) == len(occurrences), "internal error: occurrence count changed during renumbering")
    occurrence_id_map = {}
    for old_occurrence, new_occurrence in zip(occurrences, new_occurrences):
        require(old_occurrence["block_id"] == new_occurrence["block_id"],
                "internal error: block order changed during renumbering")
        new_occurrence["is_citation"] = old_occurrence["is_citation"]
        if old_occurrence["is_citation"]:
            require(new_occurrence["numbers"] == expected_new_numbers[old_occurrence["occurrence_id"]],
                    f"post-write citation identity mismatch at {old_occurrence['occurrence_id']}")
        else:
            require(new_occurrence["marker"] == old_occurrence["marker"] and new_occurrence["numbers"] == old_occurrence["numbers"],
                    f"non-citation numeric text changed at {old_occurrence['occurrence_id']}")
        occurrence_id_map[old_occurrence["occurrence_id"]] = new_occurrence["occurrence_id"]
    seen_links = set()
    for link in links:
        old_id = link["occurrence_id"]
        require(old_id in occurrence_id_map, f"citation link refers to missing occurrence: {old_id}")
        require(old_id not in seen_links, f"duplicate citation link before renumbering: {old_id}")
        require(next(item for item in occurrences if item["occurrence_id"] == old_id)["is_citation"],
                f"citation link targets a non-citation candidate: {old_id}")
        seen_links.add(old_id)
        link["occurrence_id"] = occurrence_id_map[old_id]

    result["citation_occurrences"] = new_occurrences
    result["number_map"] = number_map
    result["duplicate_candidates"] = duplicate_candidates(references)
    result["source_artifact"] = None
    return result


def issue(issues: list[dict], severity: str, code: str, message: str, **locations: object) -> None:
    record = {"severity": severity, "code": code, "message": message}
    if locations:
        record["locations"] = locations
    issues.append(record)


def audit(data: dict, verify_artifact: bool = False) -> dict:
    blocks, references, links = validate_workspace(data)
    issues: list[dict] = []
    occurrences, stale = reconcile_occurrences(data, strict=False)
    if "citation_occurrences" not in data:
        issue(issues, "error", "missing_prepared_occurrences", "run prepare and classify every numeric candidate")
    elif stale:
        issue(issues, "error", "stale_occurrences", "stored occurrences differ from final text; run prepare and classify again")
    for occurrence in occurrences:
        if occurrence["is_citation"] is None:
            issue(issues, "error", "unclassified_numeric_candidate",
                  f"{occurrence['occurrence_id']} must be classified as citation or non-citation",
                  occurrence_id=occurrence["occurrence_id"])
    citations = [item for item in occurrences if item["is_citation"] is True]

    references_by_id = {reference["reference_id"]: reference for reference in references}
    number_map = bibliography_map(references, strict=False)
    seen_numbers: dict[int, str] = {}
    for reference in references:
        reference_id = reference["reference_id"]
        canonical_id = reference.get("canonical_id", reference_id)
        number = reference.get("number")
        for kind, raw_value in identifier_inputs(reference):
            if raw_value is not None and str(raw_value).strip() and normalize_identifier(kind, raw_value) is None:
                issue(issues, "error", "invalid_supplied_identifier",
                      f"{reference_id} supplies an invalid {kind}: {raw_value}", reference_id=reference_id)
        if reference["in_bibliography"]:
            if number is None:
                issue(issues, "error", "missing_bibliography_number", f"{reference_id} has no number", reference_id=reference_id)
            elif number in seen_numbers:
                issue(issues, "error", "duplicate_bibliography_number",
                      f"number {number} is shared by {seen_numbers[number]} and {reference_id}", reference_id=reference_id)
            else:
                seen_numbers[number] = reference_id
        if canonical_id != reference_id:
            if reference["in_bibliography"] or number is not None:
                issue(issues, "error", "alias_still_in_bibliography",
                      f"alias {reference_id} must have in_bibliography=false and number=null", reference_id=reference_id)
            merge = reference.get("merge_evidence")
            if not isinstance(merge, dict) or not str(merge.get("reason") or "").strip() or not str(merge.get("evidence") or "").strip():
                issue(issues, "error", "missing_merge_evidence",
                      f"alias {reference_id} lacks merge reason and evidence", reference_id=reference_id)

    visible_entries = data.get("bibliography_entries", [])
    visible_by_id: dict[str, dict] = {}
    for entry in data.get("bibliography_entries", []):
        reference_id = entry["reference_id"]
        if reference_id in visible_by_id:
            issue(issues, "error", "duplicate_visible_bibliography_entry", f"visible bibliography repeats {reference_id}", reference_id=reference_id)
            continue
        visible_by_id[reference_id] = entry
        reference = references_by_id[reference_id]
        if not reference["in_bibliography"] or reference.get("canonical_id", reference_id) != reference_id:
            issue(issues, "error", "noncanonical_visible_entry", f"visible bibliography contains excluded or alias {reference_id}", reference_id=reference_id)
        elif entry["number"] != reference.get("number"):
            issue(issues, "error", "visible_number_mismatch", f"visible number differs from record for {reference_id}", reference_id=reference_id)
    for reference in references:
        reference_id = reference["reference_id"]
        if reference["in_bibliography"] and reference_id not in visible_by_id:
            issue(issues, "error", "missing_visible_bibliography_entry", f"visible bibliography lacks {reference_id}", reference_id=reference_id)
    visible_sequence = [entry["number"] for entry in visible_entries]
    if visible_sequence != sorted(visible_sequence):
        issue(issues, "error", "visible_bibliography_order",
              f"visible bibliography must be ordered by ascending new number, got {visible_sequence}")
    actual_numbers = sorted(number_map)
    if actual_numbers != list(range(1, len(actual_numbers) + 1)):
        issue(issues, "error", "noncontiguous_bibliography", f"bibliography numbers must be 1..N, got {actual_numbers}")

    first_seen = []
    for occurrence in citations:
        for number in occurrence["numbers"]:
            if number not in number_map:
                issue(issues, "error", "unresolved_citation_number",
                      f"{occurrence['occurrence_id']} cites missing bibliography number {number}",
                      occurrence_id=occurrence["occurrence_id"])
            elif number not in first_seen:
                first_seen.append(number)
    for expected, number in enumerate(first_seen, start=1):
        if number != expected:
            issue(issues, "error", "non_first_appearance_numbering",
                  f"number {number} should be {expected} by first appearance", number=number)
    cited_numbers = set(first_seen)
    for number, reference in number_map.items():
        if number not in cited_numbers and not data.get("allow_uncited_bibliography", False):
            issue(issues, "error", "uncited_bibliography_record",
                  f"bibliography number {number} ({reference['reference_id']}) is not cited",
                  reference_id=reference["reference_id"])

    for reference in references:
        reference_id = reference["reference_id"]
        if not reference["in_bibliography"]:
            continue
        origin = reference.get("origin")
        if not isinstance(origin, dict) or not str(origin.get("path") or "").strip() or not str(origin.get("locator") or "").strip():
            issue(issues, "error", "missing_origin", f"{reference_id} lacks source path and record locator", reference_id=reference_id)
        for field in ("title", "authors", "year"):
            if not reference.get(field):
                issue(issues, "warning", "missing_metadata", f"{reference_id} lacks {field}", reference_id=reference_id)
        verification = reference.get("verification")
        status = verification.get("status") if isinstance(verification, dict) else None
        if status == "mismatch":
            issue(issues, "error", "metadata_mismatch", f"{reference_id} has a reported metadata mismatch", reference_id=reference_id)
        elif status != "verified":
            issue(issues, "warning", "metadata_unverified", f"{reference_id} metadata is not verified", reference_id=reference_id)
        else:
            for field in ("source", "checked_at", "record_locator"):
                if not str(verification.get(field) or "").strip():
                    issue(issues, "error", "incomplete_verification_provenance",
                          f"{reference_id} verified status lacks {field}", reference_id=reference_id)
            comparisons = verification.get("field_comparisons", {})
            supplied_kinds = {kind for kind, raw in identifier_inputs(reference) if raw is not None and str(raw).strip()}
            required_comparisons = ["title", "authors", "year", *sorted(supplied_kinds)]
            for field in required_comparisons:
                if comparisons.get(field) != "match":
                    issue(issues, "error", "unverified_field_comparison",
                          f"{reference_id} requires an explicit matching comparison for {field}", reference_id=reference_id)

    candidates = duplicate_candidates(references)
    for candidate in candidates:
        if candidate["resolved"]:
            continue
        severity = "error" if candidate["basis"] in {"doi", "pmid", "arxiv"} else "warning"
        issue(issues, severity, "unresolved_duplicate_candidate",
              f"{candidate['basis']} candidate remains across canonical records: {', '.join(candidate['reference_ids'])}",
              reference_ids=candidate["reference_ids"])

    artifact = data.get("source_artifact")
    artifact_checked = False
    if not isinstance(artifact, dict):
        issue(issues, "error", "missing_source_artifact_binding", "source_artifact must bind the final editable artifact")
    else:
        for field in ("path", "sha256", "extraction_method"):
            if not str(artifact.get(field) or "").strip():
                issue(issues, "error", "incomplete_source_artifact_binding", f"source_artifact lacks {field}")
        valid_hash = re.fullmatch(r"[0-9a-f]{64}", str(artifact.get("sha256") or "")) is not None
        if not valid_hash:
            issue(issues, "error", "invalid_source_artifact_hash", "source_artifact.sha256 must be lowercase SHA-256")
        if verify_artifact and str(artifact.get("path") or "").strip():
            artifact_path = Path(artifact["path"])
            if not artifact_path.is_file():
                issue(issues, "error", "missing_source_artifact", f"final artifact does not exist: {artifact_path}")
            elif valid_hash:
                digest = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
                artifact_checked = True
                if digest != artifact["sha256"]:
                    issue(issues, "error", "source_artifact_hash_mismatch", "final artifact hash differs from the audited extraction")

    links_by_occurrence: dict[str, dict] = {}
    occurrence_by_id = {occurrence["occurrence_id"]: occurrence for occurrence in occurrences}
    for link in links:
        occurrence_id = link["occurrence_id"]
        if occurrence_id not in occurrence_by_id or occurrence_by_id[occurrence_id]["is_citation"] is not True:
            issue(issues, "error", "stale_citation_link", f"link targets missing or non-citation occurrence {occurrence_id}", occurrence_id=occurrence_id)
            continue
        if occurrence_id in links_by_occurrence:
            issue(issues, "error", "duplicate_citation_link", f"multiple links target {occurrence_id}", occurrence_id=occurrence_id)
            continue
        links_by_occurrence[occurrence_id] = link

    for occurrence in citations:
        occurrence_id = occurrence["occurrence_id"]
        link = links_by_occurrence.get(occurrence_id)
        if link is None:
            issue(issues, "error", "missing_claim_evidence_link", f"{occurrence_id} has no claim/evidence mapping", occurrence_id=occurrence_id)
            continue
        if not str(link.get("claim") or "").strip():
            issue(issues, "error", "missing_claim", f"{occurrence_id} has no claim text", occurrence_id=occurrence_id)
        canonical_ids = []
        assessed = set()
        for assessment in link["assessments"]:
            reference_id = assessment["reference_id"]
            reference = references_by_id.get(reference_id)
            if reference is None:
                issue(issues, "error", "unknown_link_reference", f"{occurrence_id} links unknown {reference_id}", occurrence_id=occurrence_id)
                continue
            if reference_id in assessed:
                issue(issues, "error", "duplicate_source_assessment", f"{occurrence_id} assesses {reference_id} more than once", occurrence_id=occurrence_id)
                continue
            assessed.add(reference_id)
            canonical_id = reference.get("canonical_id", reference_id)
            if canonical_id not in canonical_ids:
                canonical_ids.append(canonical_id)
            if reference_id != canonical_id:
                issue(issues, "warning", "alias_in_final_link", f"{occurrence_id} should use canonical {canonical_id}", occurrence_id=occurrence_id)
            if not str(assessment.get("role") or "").strip():
                issue(issues, "error", "missing_source_role", f"{occurrence_id} lacks the distinct role of {reference_id}", occurrence_id=occurrence_id)
            support = assessment.get("support")
            if support not in SUPPORT_VALUES:
                issue(issues, "error", "invalid_support", f"{occurrence_id} has invalid support for {reference_id}", occurrence_id=occurrence_id)
            elif support in {"unsupported", "contradicted"}:
                issue(issues, "error", "unsupported_claim", f"{occurrence_id} marks {reference_id} as {support}", occurrence_id=occurrence_id)
            elif support in {"partial", "unverified"}:
                issue(issues, "warning", "claim_requires_review", f"{occurrence_id} marks {reference_id} as {support}", occurrence_id=occurrence_id)
            evidence_items = assessment.get("evidence", [])
            if support in {"direct", "partial", "background", "contradicted"} and not evidence_items:
                issue(issues, "error", "missing_source_evidence", f"{occurrence_id} lacks evidence for {reference_id}", occurrence_id=occurrence_id)
            for evidence in evidence_items:
                if not isinstance(evidence, dict) or any(not str(evidence.get(field) or "").strip() for field in ("path", "locator", "quote")):
                    issue(issues, "error", "invalid_source_evidence", f"{occurrence_id} has incomplete evidence for {reference_id}", occurrence_id=occurrence_id)
        expected_ids = [number_map[number]["reference_id"] for number in occurrence["numbers"] if number in number_map]
        if set(canonical_ids) != set(expected_ids):
            issue(issues, "error", "citation_identity_mismatch",
                  f"{occurrence_id} assessed references do not match its numeric marker", occurrence_id=occurrence_id)

    errors = sum(item["severity"] == "error" for item in issues)
    warnings = sum(item["severity"] == "warning" for item in issues)
    status = "fail" if errors else ("pass_with_warnings" if warnings else "pass")
    return {
        "schema_version": "citation-audit/v1",
        "case_id": data["case_id"],
        "status": status,
        "summary": {
            "blocks": len(blocks),
            "numeric_candidates": len(occurrences),
            "citation_occurrences": len(citations),
            "excluded_numeric_candidates": sum(item["is_citation"] is False for item in occurrences),
            "bibliography_records": sum(reference["in_bibliography"] for reference in references),
            "alias_records": sum(reference.get("canonical_id", reference["reference_id"]) != reference["reference_id"] for reference in references),
            "errors": errors,
            "warnings": warnings,
        },
        "issues": issues,
        "citation_occurrences": occurrences,
        "duplicate_candidates": candidates,
        "source_artifact": {"checked_against_file": artifact_checked, "binding": artifact},
        "scope": "Structure, visible-list, artifact-hash and supplied-evidence audit; source quotations and semantic support still require source review.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("prepare", "renumber", "audit"):
        subparser = subparsers.add_parser(command)
        subparser.add_argument("--input", required=True, type=Path)
        subparser.add_argument("--output", required=True, type=Path)
        if command == "audit":
            subparser.add_argument("--require-pass", action="store_true")
    args = parser.parse_args(argv)
    try:
        require(args.input.resolve() != args.output.resolve(), "input and output paths must differ")
        data = load_json(args.input)
        if args.command == "prepare":
            result = prepare(data)
            exit_code = 0
        elif args.command == "renumber":
            result = renumber(data)
            exit_code = 0
        else:
            result = audit(data, verify_artifact=True)
            exit_code = 0 if result["status"] == "pass" else 2 if args.require_pass else 0
        write_json_atomic(args.output, result)
        print(json.dumps({"status": result.get("status", "completed"), "output": str(args.output)}, ensure_ascii=False))
        return exit_code
    except (InputError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

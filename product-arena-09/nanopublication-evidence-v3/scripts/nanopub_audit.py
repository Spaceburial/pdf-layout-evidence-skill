#!/usr/bin/env python3
"""Deterministic validator for nanopub-result/v1 JSON records.

This tool checks structure, identifiers, contract-field presence, quotation identity,
source hashes, duplicates, and selected status contradictions. It does not judge
scientific entailment and never modifies the result or source files.
"""

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCHEMA_VERSION = "nanopub-result/v1"
STATUSES = {"success", "partial", "unanswerable", "refused", "failed"}
POLARITIES = {"positive", "negative"}
MODALITIES = {"asserted", "suggested", "hypothesized", "recommended"}
CLAIM_TYPES = {
    "own_result",
    "cited_prior_work",
    "author_interpretation",
    "hypothesis",
    "recommendation",
    "method",
    "definition",
    "background",
    "limitation",
}
SUPPORT_TYPES = {"direct", "indirect", "contradicting", "context"}
EXTRACTION_METHODS = {"text", "ocr", "visual", "manual"}
VERIFICATION_TYPES = {"exact", "normalized_whitespace", "ocr", "visual", "unverified"}
NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_.\-−])[-+−]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?|\.\d+)(?:\s*[×xX]\s*10(?:\^|\*\*)?[-+−]?\d+|[eE][-+−]?\d+)?(?![A-Za-z0-9_.])"
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class Audit:
    def __init__(self) -> None:
        self.errors: List[Dict[str, str]] = []
        self.warnings: List[Dict[str, str]] = []
        self.evidence_matches: List[Dict[str, Any]] = []
        self.source_hashes: Dict[str, str] = {}
        self.source_blocks: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def error(self, code: str, path: str, message: str) -> None:
        self.errors.append({"code": code, "path": path, "message": message})

    def warning(self, code: str, path: str, message: str) -> None:
        self.warnings.append({"code": code, "path": path, "message": message})


def reject_nonfinite_json_constant(value: str) -> None:
    raise ValueError("Non-standard JSON numeric constant is forbidden: " + value)


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle, parse_constant=reject_nonfinite_json_constant)


def normalize_text(value: str) -> str:
    # Normalize inline whitespace only. Form feeds are page boundaries, not
    # interchangeable line wrapping; retaining them prevents cross-page splices.
    return re.sub(r"[^\S\f]+", " ", value).strip()


def normalized_match_pages(text: str, quote: str) -> List[int]:
    """Return one page number per normalized, strictly within-page match."""
    normalized_quote = normalize_text(quote)
    if not normalized_quote or "\f" in normalized_quote:
        return []
    matches: List[int] = []
    for page_number, page in enumerate(text.split("\f"), 1):
        normalized_page = normalize_text(page)
        matches.extend([page_number] * len(exact_positions(normalized_page, normalized_quote)))
    return matches


def normalize_for_duplicate(value: str) -> str:
    return normalize_text(unicodedata.normalize("NFKC", value)).casefold()


def require_fields(value: Any, fields: Sequence[str], path: str, audit: Audit) -> bool:
    if not isinstance(value, dict):
        audit.error("type_error", path, "Expected a JSON object.")
        return False
    valid = True
    for field in fields:
        if field not in value:
            audit.error("missing_field", path + "." + field, "Required field is absent.")
            valid = False
    return valid


def label_of(value: Any) -> Optional[str]:
    if isinstance(value, str) and value.strip():
        return value
    if isinstance(value, dict) and isinstance(value.get("label"), str) and value["label"].strip():
        return value["label"]
    return None


def exact_positions(text: str, quote: str) -> List[int]:
    positions: List[int] = []
    start = 0
    while True:
        found = text.find(quote, start)
        if found < 0:
            return positions
        positions.append(found)
        start = found + max(1, len(quote))


def match_quote(text: str, quote: str) -> Tuple[str, int, Optional[int]]:
    positions = exact_positions(text, quote)
    if positions:
        return "exact", len(positions), positions[0]
    normalized_pages = normalized_match_pages(text, quote)
    if normalized_pages:
        return "normalized_whitespace", len(normalized_pages), None
    return "not_found", 0, None


def normalized_number(token: str) -> str:
    return token.replace("−", "-").replace(" ", "").replace(",", "").casefold()


def contract_specifications(contract: Any) -> Tuple[Dict[str, Any], bool]:
    """Return original field specifications without discarding types or enums."""
    if contract is None:
        return {}, True
    if isinstance(contract, list):
        specifications: Dict[str, Any] = {}
        for item in contract:
            if isinstance(item, str):
                specifications[item] = {}
            elif isinstance(item, dict):
                name = item.get("name", item.get("field"))
                if not isinstance(name, str) or not name:
                    return {}, False
                specifications[name] = item
            else:
                return {}, False
        return specifications, True
    if not isinstance(contract, dict):
        return {}, False
    for container in ("properties", "fields"):
        if container in contract:
            fields = contract[container]
            if isinstance(fields, dict):
                return dict(fields), True
            if isinstance(fields, list):
                return contract_specifications(fields)
            return {}, False
    if "type" in contract and len(contract) <= 2:
        return {}, True
    # A plain mapping of field name to a description or field specification.
    return dict(contract), True


def json_type_matches(value: Any, type_name: str) -> bool:
    if type_name == "object":
        return isinstance(value, dict)
    if type_name == "array":
        return isinstance(value, list)
    if type_name == "string":
        return isinstance(value, str)
    if type_name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if type_name == "boolean":
        return isinstance(value, bool)
    if type_name == "null":
        return value is None
    return True


def validate_schema_value(value: Any, specification: Any, path: str, audit: Audit) -> None:
    """Validate a documented JSON-Schema subset: type, enum, required, properties, items."""
    if isinstance(specification, str) and specification in {"object", "array", "string", "integer", "number", "boolean", "null"}:
        specification = {"type": specification}
    if not isinstance(specification, dict):
        return
    declared_type = specification.get("type")
    if isinstance(declared_type, str) and not json_type_matches(value, declared_type):
        audit.error("contract_type_error", path, "Expected original contract type {}.".format(declared_type))
        return
    if isinstance(declared_type, list) and not any(json_type_matches(value, item) for item in declared_type if isinstance(item, str)):
        audit.error("contract_type_error", path, "Value does not match any original contract type.")
        return
    if isinstance(specification.get("enum"), list) and value not in specification["enum"]:
        audit.error("contract_enum_error", path, "Value is outside the original contract enum.")
    if isinstance(value, dict):
        required = specification.get("required")
        if isinstance(required, list):
            for field in required:
                if isinstance(field, str) and field not in value:
                    audit.error("missing_contract_field", path + "." + field, "A nested required contract field is absent.")
        properties = specification.get("properties")
        if isinstance(properties, dict):
            for field, child_spec in properties.items():
                if field in value:
                    validate_schema_value(value[field], child_spec, path + "." + field, audit)
    if isinstance(value, list) and isinstance(specification.get("items"), dict):
        for index, item in enumerate(value):
            validate_schema_value(item, specification["items"], "{}[{}]".format(path, index), audit)


def validate_contract(contract: Any, result: Dict[str, Any], audit: Audit) -> Dict[str, Any]:
    if isinstance(contract, dict) and isinstance(contract.get("required"), list):
        for field in contract["required"]:
            if isinstance(field, str) and field not in result:
                audit.error("missing_contract_field", field, "A root-required original contract field is absent.")
    specifications, recognized = contract_specifications(contract)
    if not recognized:
        audit.warning("unparsed_output_contract", "output_contract", "Automatically checking this contract shape is unsupported; verify every original field and type manually.")
        return {}
    for field, specification in specifications.items():
        if field not in result:
            audit.error("missing_contract_field", field, "An original output_contract field is absent from result.json.")
            continue
        validate_schema_value(result[field], specification, field, audit)
    return specifications


def meaningful_entries(value: Any) -> bool:
    if not isinstance(value, list):
        return False
    for item in value:
        if isinstance(item, str) and not item.strip():
            return False
        if isinstance(item, (dict, list)) and not item:
            return False
        if item is None:
            return False
    return True


def load_vocabulary(path: Path) -> Dict[str, Any]:
    value = load_json(path)
    if not isinstance(value, dict) or not isinstance(value.get("relations"), dict):
        raise ValueError("Vocabulary must be an object containing a 'relations' object.")
    return value["relations"]


def parse_source_argument(argument: str) -> Tuple[str, Path]:
    if "=" not in argument:
        raise ValueError("Source must use SOURCE_ID=UTF8_TEXT_PATH syntax.")
    source_id, raw_path = argument.split("=", 1)
    source_id = source_id.strip()
    if not source_id or not raw_path.strip():
        raise ValueError("Source ID and path must both be nonempty.")
    return source_id, Path(raw_path.strip())


def load_source_texts(arguments: Sequence[str], audit: Audit) -> Dict[str, str]:
    texts: Dict[str, str] = {}
    for argument in arguments:
        try:
            source_id, path = parse_source_argument(argument)
        except ValueError as exc:
            audit.error("invalid_source_argument", argument, str(exc))
            continue
        if source_id in texts:
            audit.error("duplicate_source_input", source_id, "Source text was supplied more than once.")
            continue
        try:
            raw = path.read_bytes()
            texts[source_id] = raw.decode("utf-8")
            audit.source_hashes[source_id] = hashlib.sha256(raw).hexdigest()
            block_index_path = path.with_name(source_id + ".blocks.json")
            if block_index_path.is_file():
                block_index = load_json(block_index_path)
                if not isinstance(block_index, dict) or block_index.get("extracted_text_sha256") != audit.source_hashes[source_id]:
                    raise ValueError("Adjacent block index is stale or does not match the extracted-text hash.")
                blocks = block_index.get("blocks") if isinstance(block_index, dict) else None
                if not isinstance(blocks, list):
                    raise ValueError("Adjacent block index has no blocks array: {}".format(block_index_path))
                block_map: Dict[str, Dict[str, Any]] = {}
                for block in blocks:
                    if not isinstance(block, dict) or not isinstance(block.get("source_block_id"), str):
                        raise ValueError("Adjacent block index contains an invalid block record.")
                    block_id = block["source_block_id"]
                    if block_id in block_map:
                        raise ValueError("Adjacent block index contains duplicate source_block_id: {}".format(block_id))
                    block_map[block_id] = block
                audit.source_blocks[source_id] = block_map
        except (OSError, UnicodeError, ValueError) as exc:
            audit.error("source_unreadable", source_id, str(exc))
    return texts


def validate_sources(result: Dict[str, Any], source_texts: Dict[str, str], audit: Audit) -> Dict[str, Dict[str, Any]]:
    sources = result.get("sources")
    if not isinstance(sources, list):
        audit.error("type_error", "sources", "Expected an array.")
        return {}
    registry: Dict[str, Dict[str, Any]] = {}
    required = ("source_id", "title", "authors", "year", "version", "identifiers", "locator", "content_sha256", "extracted_text_sha256")
    for index, source in enumerate(sources):
        path = "sources[{}]".format(index)
        if not require_fields(source, required, path, audit):
            continue
        source_id = source.get("source_id")
        if not isinstance(source_id, str) or not source_id.strip():
            audit.error("invalid_source_id", path + ".source_id", "Expected a nonempty string.")
            continue
        if source_id in registry:
            audit.error("duplicate_source_id", path + ".source_id", "Source IDs must be unique.")
            continue
        registry[source_id] = source
        if source.get("title") is not None and not isinstance(source.get("title"), str):
            audit.error("type_error", path + ".title", "Expected a string or null.")
        if source.get("year") is not None and (not isinstance(source.get("year"), (int, str)) or isinstance(source.get("year"), bool)):
            audit.error("type_error", path + ".year", "Expected an integer, string, or null.")
        if source.get("version") is not None and not isinstance(source.get("version"), str):
            audit.error("type_error", path + ".version", "Expected a string or null.")
        if not isinstance(source.get("authors"), list) or not all(isinstance(x, str) for x in source.get("authors", [])):
            audit.error("type_error", path + ".authors", "Expected an array of strings.")
        if not isinstance(source.get("identifiers"), dict):
            audit.error("type_error", path + ".identifiers", "Expected an object, possibly empty.")
        if not isinstance(source.get("locator"), str) or not source.get("locator", "").strip():
            audit.error("invalid_locator", path + ".locator", "A reopenable source locator is required.")
        for hash_field in ("content_sha256", "extracted_text_sha256"):
            recorded_hash = source.get(hash_field)
            if recorded_hash is not None and (
                not isinstance(recorded_hash, str) or not SHA256_RE.fullmatch(recorded_hash)
            ):
                audit.error("invalid_source_hash", path + "." + hash_field, "Expected 64 lowercase hexadecimal digits or null.")
        if source_id in source_texts:
            actual_text_hash = audit.source_hashes[source_id]
            recorded_text_hash = source.get("extracted_text_sha256")
            if recorded_text_hash is None:
                audit.warning("extracted_text_hash_missing", path + ".extracted_text_sha256", "The extracted-text hash is available in the report; record it separately from the original-file content_sha256.")
            elif isinstance(recorded_text_hash, str) and recorded_text_hash != actual_text_hash:
                audit.error("extracted_text_hash_mismatch", path + ".extracted_text_sha256", "Recorded extracted-text hash does not match the supplied UTF-8 text.")
    for source_id in source_texts:
        if source_id not in registry:
            audit.error("unregistered_source_text", source_id, "A supplied text source has no matching source record.")
    return registry


def validate_location(location: Any, path: str, audit: Audit) -> None:
    if not isinstance(location, dict):
        audit.error("type_error", path, "Expected a location object.")
        return
    locator_keys = (
        "page",
        "printed_page",
        "section",
        "paragraph",
        "figure",
        "table",
        "cell",
        "source_block_id",
        "char_start",
    )
    def meaningful(value: Any) -> bool:
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, int) and not isinstance(value, bool):
            return value >= 0
        return False
    if not any(meaningful(location.get(key)) for key in locator_keys):
        audit.error("insufficient_location", path, "At least one meaningful page, section, figure/table, block, or offset locator is required.")
    has_page = meaningful(location.get("page")) or meaningful(location.get("printed_page"))
    has_section = meaningful(location.get("section"))
    has_paragraph = meaningful(location.get("paragraph"))
    has_block = meaningful(location.get("source_block_id"))
    has_offsets = location.get("char_start") is not None and location.get("char_end") is not None
    has_visual = any(meaningful(location.get(key)) for key in ("figure", "table", "cell"))
    sufficiently_precise = (
        has_offsets
        or has_block
        or (has_page and (has_section or has_paragraph or has_visual))
        or (has_section and has_paragraph)
        or (has_visual and has_section)
    )
    if not sufficiently_precise:
        audit.error("imprecise_location", path, "Use offsets, a source block, page plus section/paragraph/visual locator, or section plus paragraph; a page or section alone is insufficient.")
    if location.get("page") is not None and (
        not isinstance(location.get("page"), int) or isinstance(location.get("page"), bool) or location.get("page") < 1
    ):
        audit.error("invalid_page", path + ".page", "A PDF page index must be a positive integer; use printed_page for printed labels.")
    if location.get("paragraph") is not None and not (
        (isinstance(location.get("paragraph"), int) and not isinstance(location.get("paragraph"), bool) and location.get("paragraph") >= 1)
        or (isinstance(location.get("paragraph"), str) and location.get("paragraph").strip())
    ):
        audit.error("invalid_paragraph", path + ".paragraph", "Expected a positive integer or nonempty label.")
    for key in ("printed_page", "section", "figure", "table", "cell", "source_block_id"):
        value = location.get(key)
        if value is not None and not meaningful(value):
            audit.error("invalid_location_component", path + "." + key, "Expected a nonempty string or nonnegative integer.")
    has_start = location.get("char_start") is not None
    has_end = location.get("char_end") is not None
    if has_start != has_end:
        audit.error("incomplete_offsets", path, "char_start and char_end must be supplied together.")
    if has_start and has_end:
        start = location.get("char_start")
        end = location.get("char_end")
        if not isinstance(start, int) or not isinstance(end, int) or isinstance(start, bool) or isinstance(end, bool) or start < 0 or end <= start:
            audit.error("invalid_offsets", path, "Offsets must be zero-based integers with char_end greater than char_start.")


def validate_evidence(
    evidence: Any,
    path: str,
    assertion_id: str,
    registry: Dict[str, Dict[str, Any]],
    source_texts: Dict[str, str],
    audit: Audit,
    evidence_seen: Dict[str, str],
) -> str:
    required = ("evidence_id", "source_id", "quote", "location", "support", "extraction_method", "verification")
    if not require_fields(evidence, required, path, audit):
        return "invalid"
    evidence_id = evidence.get("evidence_id")
    if not isinstance(evidence_id, str) or not evidence_id.strip():
        audit.error("invalid_evidence_id", path + ".evidence_id", "Expected a nonempty string.")
        evidence_id = None
    else:
        canonical = json.dumps(evidence, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if evidence_id in evidence_seen and evidence_seen[evidence_id] != canonical:
            audit.error("evidence_id_collision", path + ".evidence_id", "The same evidence ID refers to different content.")
        evidence_seen[evidence_id] = canonical
    source_id = evidence.get("source_id")
    if not isinstance(source_id, str) or not source_id.strip():
        audit.error("unknown_evidence_source", path + ".source_id", "Evidence source_id must be a nonempty string.")
        source_id = None
    elif source_id not in registry:
        audit.error("unknown_evidence_source", path + ".source_id", "Evidence must reference a registered source.")
    quote = evidence.get("quote")
    if not isinstance(quote, str) or not quote.strip():
        audit.error("invalid_quote", path + ".quote", "A nonempty verbatim quotation is required.")
        quote = None
    elif len(normalize_text(quote)) < 20:
        audit.warning("very_short_quote", path + ".quote", "Check that this short span contains the subject, relation, object, and essential qualifiers.")
    if isinstance(quote, str) and "\f" in quote:
        audit.error("cross_page_quote", path + ".quote", "Split evidence at the form-feed page boundary; do not combine separate pages into one quotation.")
    validate_location(evidence.get("location"), path + ".location", audit)
    location = evidence.get("location")
    if not isinstance(location, dict):
        location = {}
    support = evidence.get("support")
    if not isinstance(support, str) or support not in SUPPORT_TYPES:
        audit.error("invalid_support", path + ".support", "Unsupported evidence relation.")
    extraction_method = evidence.get("extraction_method")
    if not isinstance(extraction_method, str) or extraction_method not in EXTRACTION_METHODS:
        audit.error("invalid_extraction_method", path + ".extraction_method", "Unsupported extraction method.")
    verification = evidence.get("verification")
    if not isinstance(verification, str) or verification not in VERIFICATION_TYPES:
        audit.error("invalid_verification", path + ".verification", "Unsupported verification state.")
    if quote is not None and source_id in source_texts:
        text = source_texts[source_id]
        match_type, count, position = match_quote(text, quote)
        match_record: Dict[str, Any] = {
            "assertion_id": assertion_id,
            "evidence_id": evidence_id,
            "source_id": source_id,
            "match": match_type,
            "match_count": count,
            "char_start": position,
        }
        audit.evidence_matches.append(match_record)
        if match_type == "not_found":
            audit.error("quote_not_found", path + ".quote", "Quotation is not present in the supplied source text, including whitespace-normalized matching.")
        elif match_type == "normalized_whitespace" and verification == "exact":
            audit.error("verification_overclaim", path + ".verification", "Only whitespace-normalized matching succeeded; do not label the quote exact.")
        elif match_type == "exact" and verification != "exact":
            audit.warning("verification_underclaim", path + ".verification", "The supplied text supports exact verification.")
        if count > 1 and location.get("char_start") is None and location.get("page") is None:
            audit.warning("ambiguous_quote", path + ".quote", "The quote occurs more than once; add offsets or a page that disambiguates it.")
        if match_type == "exact":
            declared_page = location.get("page")
            if isinstance(declared_page, int) and not isinstance(declared_page, bool):
                actual_pages = {text.count("\f", 0, found) + 1 for found in exact_positions(text, quote)}
                if declared_page not in actual_pages:
                    audit.error("page_quote_mismatch", path + ".location.page", "Declared page does not contain the exact quotation in the supplied page-delimited text.")
            if location.get("char_start") is not None and location.get("char_end") is not None:
                start = location["char_start"]
                end = location["char_end"]
                if isinstance(start, int) and isinstance(end, int) and not isinstance(start, bool) and not isinstance(end, bool):
                    if end > len(text) or text[start:end] != quote:
                        audit.error("offset_quote_mismatch", path + ".location", "The supplied character range does not reproduce the quote.")
        elif match_type == "normalized_whitespace":
            declared_page = location.get("page")
            if isinstance(declared_page, int) and not isinstance(declared_page, bool):
                actual_pages = set(normalized_match_pages(text, quote))
                if declared_page not in actual_pages:
                    audit.error("page_quote_mismatch", path + ".location.page", "Declared page does not contain the within-page whitespace-normalized quotation.")
            if location.get("char_start") is not None:
                audit.warning("offsets_not_checked_for_normalized_quote", path + ".location", "Character offsets cannot be validated against whitespace-normalized matching; retain page/section locators and review them manually.")
        block_id = location.get("source_block_id")
        if block_id is not None:
            block_map = audit.source_blocks.get(source_id)
            if block_map is None:
                audit.warning("block_index_unavailable", path + ".location.source_block_id", "No adjacent preparer block index was supplied; verify this block ID manually.")
            elif not isinstance(block_id, str) or block_id not in block_map:
                audit.error("unknown_source_block", path + ".location.source_block_id", "The declared source_block_id is absent from the preparer index.")
            else:
                block = block_map[block_id]
                block_text = block.get("text")
                if not isinstance(block_text, str) or normalize_text(quote) not in normalize_text(block_text):
                    audit.error("block_quote_mismatch", path + ".location.source_block_id", "The quotation is not contained in the declared source block.")
                if isinstance(block.get("page"), int) and isinstance(location.get("page"), int) and block["page"] != location["page"]:
                    audit.error("block_page_mismatch", path + ".location.source_block_id", "The source block and declared page disagree.")
    return support if isinstance(support, str) and support in SUPPORT_TYPES else "invalid"


def assertion_duplicate_key(assertion: Dict[str, Any]) -> str:
    obj = assertion.get("object")
    if isinstance(obj, dict):
        object_value: Any = {
            "label": obj.get("label"),
            "value": obj.get("value"),
            "unit": obj.get("unit"),
        }
    else:
        object_value = obj
    key = {
        "subject": label_of(assertion.get("subject")),
        "predicate": assertion.get("predicate"),
        "object": object_value,
        "polarity": assertion.get("polarity"),
        "modality": assertion.get("modality"),
        "scope": assertion.get("scope"),
        "conditions": assertion.get("conditions"),
        "claim_type": assertion.get("claim_type"),
    }
    return normalize_for_duplicate(json.dumps(key, ensure_ascii=False, sort_keys=True))


def validate_assertions(
    result: Dict[str, Any],
    registry: Dict[str, Dict[str, Any]],
    source_texts: Dict[str, str],
    relations: Dict[str, Any],
    audit: Audit,
) -> List[Dict[str, Any]]:
    assertions = result.get("assertions")
    if assertions is None and isinstance(result.get("nanopublications"), list):
        assertions = result["nanopublications"]
    if not isinstance(assertions, list):
        audit.error("type_error", "assertions", "Expected an array (or a nanopublications array).")
        return []
    required = (
        "assertion_id",
        "identifier",
        "statement",
        "subject",
        "predicate",
        "object",
        "polarity",
        "modality",
        "claim_type",
        "scope",
        "conditions",
        "evidence",
        "confidence",
        "uncertainty",
    )
    ids: Dict[str, int] = {}
    identifiers: Dict[str, int] = {}
    statements: Dict[str, int] = {}
    triples: Dict[str, int] = {}
    evidence_seen: Dict[str, str] = {}
    valid_assertions: List[Dict[str, Any]] = []
    for index, assertion in enumerate(assertions):
        path = "assertions[{}]".format(index)
        if not require_fields(assertion, required, path, audit):
            continue
        valid_assertions.append(assertion)
        assertion_id = assertion.get("assertion_id")
        if not isinstance(assertion_id, str) or not assertion_id.strip():
            audit.error("invalid_assertion_id", path + ".assertion_id", "Expected a nonempty string.")
            assertion_id = "unknown-{}".format(index)
        elif assertion_id in ids:
            audit.error("duplicate_assertion_id", path + ".assertion_id", "First occurrence is assertions[{}].".format(ids[assertion_id]))
        else:
            ids[assertion_id] = index
        identifier = assertion.get("identifier")
        if not isinstance(identifier, str) or not identifier.startswith("local:") or not identifier[6:].strip():
            audit.error("invalid_local_identifier", path + ".identifier", "Use an explicit local: identifier; do not imply publication or a Trusty URI.")
        elif identifier in identifiers:
            audit.error("duplicate_identifier", path + ".identifier", "First occurrence is assertions[{}].".format(identifiers[identifier]))
        else:
            identifiers[identifier] = index
        statement = assertion.get("statement")
        if not isinstance(statement, str) or not statement.strip():
            audit.error("invalid_statement", path + ".statement", "Expected a nonempty self-contained proposition.")
        else:
            normalized_statement = normalize_for_duplicate(statement)
            if normalized_statement in statements:
                audit.error("duplicate_statement", path + ".statement", "Duplicates assertions[{}].".format(statements[normalized_statement]))
            else:
                statements[normalized_statement] = index
        if label_of(assertion.get("subject")) is None:
            audit.error("invalid_subject", path + ".subject", "Use a nonempty string or an object with a nonempty label.")
        if label_of(assertion.get("object")) is None:
            audit.error("invalid_object", path + ".object", "Use a nonempty string or an object with a nonempty label.")
        predicate = assertion.get("predicate")
        if not isinstance(predicate, str) or predicate not in relations:
            audit.error("unknown_predicate", path + ".predicate", "Predicate must be a string from the controlled vocabulary.")
        if predicate == "other":
            if not isinstance(assertion.get("predicate_raw"), str) or not assertion.get("predicate_raw", "").strip():
                audit.error("missing_raw_predicate", path + ".predicate_raw", "The other predicate requires the original relation wording.")
            if not isinstance(assertion.get("mapping_rationale"), str) or not assertion.get("mapping_rationale", "").strip():
                audit.error("missing_mapping_rationale", path + ".mapping_rationale", "Explain why no controlled predicate fits.")
        polarity = assertion.get("polarity")
        if not isinstance(polarity, str) or polarity not in POLARITIES:
            audit.error("invalid_polarity", path + ".polarity", "Expected positive or negative.")
        modality = assertion.get("modality")
        if not isinstance(modality, str) or modality not in MODALITIES:
            audit.error("invalid_modality", path + ".modality", "Unsupported modality.")
        claim_type = assertion.get("claim_type")
        if not isinstance(claim_type, str) or claim_type not in CLAIM_TYPES:
            audit.error("invalid_claim_type", path + ".claim_type", "Unsupported claim origin or type.")
        scope = assertion.get("scope")
        if scope is not None and not isinstance(scope, str):
            audit.error("type_error", path + ".scope", "Expected a string or null.")
        conditions = assertion.get("conditions")
        if not isinstance(conditions, list) or not all(isinstance(x, str) for x in conditions):
            audit.error("type_error", path + ".conditions", "Expected an array of strings.")
        confidence = assertion.get("confidence")
        if not isinstance(confidence, dict) or not isinstance(confidence.get("level"), str) or confidence.get("level") not in {"high", "medium", "low"} or not isinstance(confidence.get("basis"), str) or not confidence.get("basis", "").strip():
            audit.error("invalid_confidence", path + ".confidence", "Expected level high/medium/low and a concrete nonempty basis.")
        if not meaningful_entries(assertion.get("uncertainty")):
            audit.error("type_error", path + ".uncertainty", "Expected an array without blank entries.")
        duplicate_key = assertion_duplicate_key(assertion)
        if duplicate_key in triples:
            audit.warning("possible_duplicate_assertion", path, "Normalized subject–relation–object–scope duplicates assertions[{}].".format(triples[duplicate_key]))
        else:
            triples[duplicate_key] = index
        evidence_list = assertion.get("evidence")
        if not isinstance(evidence_list, list) or not evidence_list:
            audit.error("missing_evidence", path + ".evidence", "Every recorded assertion needs at least one evidence span.")
            continue
        supports: List[str] = []
        for evidence_index, evidence in enumerate(evidence_list):
            supports.append(
                validate_evidence(
                    evidence,
                    path + ".evidence[{}]".format(evidence_index),
                    assertion_id,
                    registry,
                    source_texts,
                    audit,
                    evidence_seen,
                )
            )
        if not any(item in {"direct", "indirect"} for item in supports):
            audit.error("no_supporting_evidence", path + ".evidence", "Context or contradiction alone cannot establish the assertion.")
        if "direct" not in supports and "indirect" in supports:
            audit.warning("indirect_only", path + ".evidence", "Review the inference and disclose its residual uncertainty.")
            if not assertion.get("uncertainty"):
                audit.error("undisclosed_indirect_inference", path + ".uncertainty", "Indirect-only evidence requires a nonempty assertion-specific uncertainty.")
            if isinstance(confidence, dict) and confidence.get("level") == "high":
                audit.warning("indirect_high_confidence", path + ".confidence", "Indirect-only evidence must not use high confidence; use medium or low with an inference basis.")
        if "contradicting" in supports and result.get("status") == "success":
            resolution = assertion.get("conflict_resolution")
            if not isinstance(resolution, str) or not resolution.strip():
                audit.error("conflict_marked_success", path + ".evidence", "Opposing evidence requires a concrete conflict_resolution before case-level success.")
        if isinstance(statement, str) and source_texts:
            evidence_numbers = set()
            for evidence in evidence_list:
                if not isinstance(evidence, dict) or not isinstance(evidence.get("support"), str) or evidence.get("support") not in {"direct", "indirect"}:
                    continue
                quote = evidence.get("quote")
                if isinstance(quote, str):
                    evidence_numbers.update(normalized_number(item) for item in NUMBER_RE.findall(quote))
            for number in NUMBER_RE.findall(statement):
                if normalized_number(number) not in evidence_numbers:
                    audit.warning("number_not_in_evidence", path + ".statement", "Numeric token '{}' is not present as a complete token in direct/indirect evidence; verify its derivation and units.".format(number))
    return valid_assertions


def validate_result(
    result: Any,
    case: Any,
    source_texts: Dict[str, str],
    relations: Dict[str, Any],
    audit: Audit,
) -> None:
    if not isinstance(result, dict):
        audit.error("type_error", "$", "Result root must be a JSON object.")
        return
    specifications: Dict[str, Any] = {}
    has_contract = isinstance(case, dict) and "output_contract" in case
    if case is not None:
        if not isinstance(case, dict):
            audit.error("type_error", "case.json", "Case root must be a JSON object.")
        else:
            if "case_id" in case:
                original_case_id = case.get("case_id")
                result_case_id = result.get("case_id")
                if type(result_case_id) is not type(original_case_id) or result_case_id != original_case_id:
                    audit.error("case_id_mismatch", "case_id", "Result case_id differs in value or JSON type from case.json.")
            if "output_contract" in case:
                specifications = validate_contract(case.get("output_contract"), result, audit)
    if "case_id" not in result or result.get("case_id") in (None, ""):
        audit.error("missing_case_id", "case_id", "The original case_id must be preserved.")

    def contract_allows(field: str, expected_type: str) -> bool:
        specification = specifications.get(field)
        if not isinstance(specification, dict) or "type" not in specification:
            return True
        declared = specification["type"]
        return declared == expected_type or (isinstance(declared, list) and expected_type in declared)

    status_spec = specifications.get("status")
    status_enum = status_spec.get("enum") if isinstance(status_spec, dict) else None
    status_allows_canonical = contract_allows("status", "string") and (
        not isinstance(status_enum, list) or any(item in STATUSES for item in status_enum)
    )
    canonical_compatible = status_allows_canonical and all(
        contract_allows(field, "array") for field in ("sources", "assertions", "nanopublications", "uncertainties", "change_records")
    )
    has_assertion_key = "assertions" in result or "nanopublications" in result
    # Field names alone do not establish canonical semantics. A custom contract may
    # legitimately use assertions/sources arrays with entirely different item shapes.
    # Canonical deep validation therefore requires an explicit schema marker whenever
    # an original output contract exists; without a contract, an assertion key opts in.
    canonical = (
        result.get("schema_version") == SCHEMA_VERSION
        or (has_assertion_key and not has_contract and canonical_compatible)
    )
    if not canonical:
        audit.warning("canonical_checks_not_run", "schema_version", "The custom contract takes precedence or no compatible canonical assertion shape was detected; canonical source/assertion checks were not applied.")
        return
    for field in ("status", "sources", "uncertainties", "change_records"):
        if field not in result:
            audit.error("missing_field", field, "Required canonical run/result field is absent.")
    if "assertions" not in result and "nanopublications" not in result:
        audit.error("missing_field", "assertions", "Provide assertions or the canonical nanopublications alias.")
    status = result.get("status")
    if isinstance(status_enum, list):
        # The original enum was already checked and takes precedence.
        pass
    elif not isinstance(status, str) or status not in STATUSES:
        audit.error("invalid_status", "status", "Unsupported canonical run status.")
    if not meaningful_entries(result.get("uncertainties")):
        audit.error("type_error", "uncertainties", "Expected an array without blank entries.")
    if not meaningful_entries(result.get("change_records")) or not result.get("change_records"):
        audit.error("invalid_change_records", "change_records", "At least one truthful, nonblank processing record is required.")
    registry = validate_sources(result, source_texts, audit)
    assertions = validate_assertions(result, registry, source_texts, relations, audit)
    if assertions and not source_texts:
        audit.warning("quotation_recheck_not_run", "assertions", "No UTF-8 source text was supplied; only self-reported quotation verification is present.")
    if status == "success" and not assertions:
        audit.error("empty_success", "assertions", "A successful extraction must contain assertions.")
    if isinstance(status, str) and status in {"partial", "unanswerable", "refused", "failed"} and not result.get("uncertainties"):
        audit.error("unexplained_status", "uncertainties", "This status requires a concrete limitation, reason, or failure record.")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    temporary.replace(path)


def run(args: argparse.Namespace) -> int:
    audit = Audit()
    try:
        result = load_json(args.result)
        case = load_json(args.case) if args.case else None
        relations = load_vocabulary(args.vocabulary)
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        print("Input error: {}".format(exc), file=sys.stderr)
        return 2
    source_texts = load_source_texts(args.source, audit)
    try:
        validate_result(result, case, source_texts, relations, audit)
    except (TypeError, AttributeError, KeyError, IndexError) as exc:
        audit.error("malformed_input", "$", "Validation could not safely inspect the supplied JSON types: {}".format(exc))
    report = {
        "schema_version": "nanopub-validation/v1",
        "result": str(args.result),
        "valid": not audit.errors,
        "error_count": len(audit.errors),
        "warning_count": len(audit.warnings),
        "errors": audit.errors,
        "warnings": audit.warnings,
        "evidence_matches": audit.evidence_matches,
        "extracted_text_sha256": audit.source_hashes,
        "semantic_support_checked": False,
        "semantic_note": "Quotation identity and structure do not prove that evidence semantically supports an assertion; manual source review remains required.",
    }
    if args.report:
        try:
            write_json(args.report, report)
        except OSError as exc:
            print("Cannot write report: {}".format(exc), file=sys.stderr)
            return 2
    print(json.dumps({
        "valid": report["valid"],
        "errors": report["error_count"],
        "warnings": report["warning_count"],
        "evidence_rechecked": len(audit.evidence_matches),
        "report": str(args.report) if args.report else None,
    }, ensure_ascii=False))
    if audit.errors or (args.strict and audit.warnings):
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    skill_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate", help="Validate a result without modifying it.")
    validate.add_argument("--result", type=Path, required=True, help="Path to result.json.")
    validate.add_argument("--case", type=Path, help="Optional case.json for case_id and output_contract checks.")
    validate.add_argument("--source", action="append", default=[], help="UTF-8 extracted text as SOURCE_ID=PATH; repeat for multiple sources.")
    validate.add_argument("--vocabulary", type=Path, default=skill_root / "references" / "relation-vocabulary.json", help="Controlled relation vocabulary JSON.")
    validate.add_argument("--report", type=Path, help="Optional machine-readable validation report.")
    validate.add_argument("--strict", action="store_true", help="Return nonzero for warnings as well as errors.")
    validate.set_defaults(handler=run)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())

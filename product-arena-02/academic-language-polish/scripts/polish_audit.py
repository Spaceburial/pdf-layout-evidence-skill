#!/usr/bin/env python3
"""Deterministic contract and protected-token audit for academic language polishing.

Requires Python 3.10+. This tool does not judge semantic equivalence or edit text.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Callable

NUMBER_CORE = r"[-+−]?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?"
UNIT_PATTERN = (
    r"wt%|vol%|%|°\s?C|°\s?F|℃|kg|mg|µg|μg|ng|km|cm|mm|µm|μm|nm|"
    r"ms|µs|μs|ns|min|Hz|kHz|MHz|GHz|Pa|kPa|MPa|GPa|kN|kJ|MJ|"
    r"kW|MW|mV|kV|mA|mmol|µmol|μmol|mol|mM|µM|μM|mL|µL|μL|"
    r"K|g|m|s|h|N|J|W|V|A|M|L"
)
NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_.])" + NUMBER_CORE + r"%?(?![\d]|\.\d)"
)
MEASUREMENT_RE = re.compile(
    r"(?<![A-Za-z0-9_.])(?P<number>" + NUMBER_CORE + r")\s*(?P<unit>" + UNIT_PATTERN + r")(?![A-Za-z])"
)
CITATION_RE = re.compile(r"\[\s*\d+(?:\s*(?:,|–|—|-)\s*\d+)*\s*\]")
COMMAND_RE = re.compile(
    r"\\(?:cite\w*|ref|eqref|label|autoref|cref|Cref)\*?"
    r"(?:\s*\[[^\]\n]*\]){0,2}\s*\{[^{}]*\}"
)
CROSSREF_RE = re.compile(
    r"\b(?:Figure|Fig\.?|Table|Equation|Eq\.?)\s*(?P<en_num>\d+(?:\.\d+)*)"
    r"(?:\((?P<en_paren>[A-Za-z])\)|(?P<en_suffix>[A-Za-z])?)(?![A-Za-z0-9.])|"
    r"(?P<zh_kind>[图表])\s*(?P<zh_num>\d+(?:\.\d+)*)"
    r"(?:\((?P<zh_paren>[A-Za-z])\)|(?P<zh_suffix>[A-Za-z])?)(?![A-Za-z0-9.])",
    re.IGNORECASE,
)
MATH_RE = re.compile(
    r"\$\$.*?\$\$|(?<!\\)\$(?:\\.|[^$\n\\])*?(?<!\\)\$|\\\(.*?\\\)|\\\[.*?\\\]",
    re.DOTALL,
)
MATH_ENV_RE = re.compile(
    r"\\begin\{(?P<env>equation\*?|align\*?|gather\*?|multline\*?|alignat\*?|eqnarray\*?)\}"
    r".*?\\end\{(?P=env)\}",
    re.DOTALL,
)
CODE_RE = re.compile(r"`[^`\n]*`")
ALLOWED_STATUS = {"success", "partial", "failed"}
ALLOWED_CHANGE_STATUS = {"changed", "unchanged", "needs_confirmation"}
JSON_TYPES = {
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
    "array": list,
    "object": dict,
    "null": type(None),
}
GLOSSARY_COLUMNS = {
    "concept_id",
    "source_term",
    "target_term",
    "abbreviation",
    "allowed_variants",
    "forbidden_variants",
    "source_locator",
    "note",
}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def read_json(path: Path) -> Any:
    return json.loads(read_text(path))


def compact(items: list[str], limit: int = 20) -> list[str]:
    return items[:limit] + ([f"... {len(items) - limit} more"] if len(items) > limit else [])


def counter_delta(source: Counter[str], revised: Counter[str]) -> tuple[list[str], list[str]]:
    missing = list((source - revised).elements())
    added = list((revised - source).elements())
    return compact(missing), compact(added)


def normalize_crossrefs(text: str) -> Counter[str]:
    normalized: list[str] = []
    for match in CROSSREF_RE.finditer(text):
        whole = match.group(0)
        number = match.group("en_num") or match.group("zh_num")
        suffix = (
            match.group("en_suffix") or match.group("en_paren")
            or match.group("zh_suffix") or match.group("zh_paren") or ""
        )
        if re.match(r"(?:Figure|Fig\.?|图)", whole, re.IGNORECASE):
            kind = "figure"
        elif re.match(r"(?:Table|表)", whole, re.IGNORECASE):
            kind = "table"
        else:
            kind = "equation"
        normalized.append(f"{kind}:{number}{suffix.lower()}")
    return Counter(normalized)


def regex_counter(pattern: re.Pattern[str]) -> Callable[[str], Counter[str]]:
    return lambda text: Counter(match.group(0) for match in pattern.finditer(text))


def measurement_units(text: str) -> Counter[str]:
    """Compare number–unit pairs so swapping values between units is detectable."""
    pairs: list[str] = []
    for match in MEASUREMENT_RE.finditer(text):
        number = match.group("number").replace("−", "-")
        unit = re.sub(r"\s+", "", match.group("unit")).replace("µ", "μ")
        pairs.append(f"{number} {unit}")
    return Counter(pairs)


def math_spans(text: str) -> Counter[str]:
    spans = [match.group(0) for match in MATH_RE.finditer(text)]
    spans.extend(match.group(0) for match in MATH_ENV_RE.finditer(text))
    return Counter(spans)


def term_count(text: str, term: str) -> int:
    if not term:
        return 0
    if re.fullmatch(r"[A-Za-z0-9_]+(?:[ -][A-Za-z0-9_]+)*", term):
        pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.UNICODE)
        return len(pattern.findall(text))
    return text.count(term)


def result_value(
    result: dict[str, Any], canonical: str, alias: str, expected: Any, contract_names: set[str]
) -> Any:
    """Use only the alias when the original contract owns the canonical name."""
    value = result.get(canonical)
    alias_value = result.get(alias)
    if canonical in contract_names:
        return alias_value
    if isinstance(value, expected):
        return value
    if isinstance(alias_value, expected):
        return alias_value
    return value if value is not None else alias_value


def extract_contract_fields(contract: Any) -> tuple[list[tuple[str, Any]], list[str]]:
    """Return field descriptors and non-fatal schema warnings."""
    warnings: list[str] = []
    if isinstance(contract, list):
        fields: list[tuple[str, Any]] = []
        for index, item in enumerate(contract):
            if isinstance(item, str):
                fields.append((item, None))
            elif isinstance(item, dict):
                name = item.get("name") or item.get("field") or item.get("key")
                if isinstance(name, str) and name:
                    fields.append((name, item))
                else:
                    warnings.append(f"output_contract[{index}] has no name/field/key; type not inferred")
            else:
                warnings.append(f"output_contract[{index}] is not a string or object")
        return fields, warnings
    if isinstance(contract, dict):
        if contract and all(
            isinstance(descriptor, dict) and isinstance(descriptor.get("type"), (str, list))
            for descriptor in contract.values()
        ):
            return list(contract.items()), warnings
        if "fields" in contract and isinstance(contract["fields"], (dict, list)):
            return extract_contract_fields(contract["fields"])
        is_object_schema = (
            isinstance(contract.get("properties"), dict)
            or "required" in contract
            or contract.get("type") == "object"
        )
        if is_object_schema:
            properties = contract.get("properties") if isinstance(contract.get("properties"), dict) else {}
            required = contract.get("required", [])
            if not isinstance(required, list) or not all(isinstance(name, str) for name in required):
                raise ValueError("output_contract required must be an array of strings")
            names = list(properties)
            names.extend(name for name in required if name not in properties)
            return [(name, properties.get(name, {})) for name in names], warnings
        return list(contract.items()), warnings
    warnings.append("output_contract is not an object or array; automatic field audit skipped")
    return [], warnings


def matches_declared_type(value: Any, declared: Any) -> bool | None:
    if isinstance(declared, list):
        outcomes = [matches_declared_type(value, item) for item in declared]
        known = [outcome for outcome in outcomes if outcome is not None]
        return any(known) if known else None
    if not isinstance(declared, str) or declared not in JSON_TYPES:
        return None
    if declared == "integer" and isinstance(value, bool):
        return False
    if declared == "number" and isinstance(value, bool):
        return False
    return isinstance(value, JSON_TYPES[declared])


CONTRACT_RECORD_FIELDS = (
    "change_records", "changes", "sentence_changes", "edits", "revisions", "modifications", "change_list"
)
ORIGINAL_KEYS = ("original", "original_text", "before", "source_text", "source")
REVISED_KEYS = ("revised", "revised_text", "after", "edited", "target_text", "polished")


def looks_like_sentence_ledger(value: Any) -> bool:
    if not isinstance(value, list):
        return False
    if not value:
        return True
    return any(
        isinstance(record, dict) and any(key in record for key in ORIGINAL_KEYS)
        for record in value
    )


def first_value(record: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in record:
            return record[key]
    return None


def normalize_contract_record(record: Any) -> Any:
    """Adapt a contract-owned record without changing the delivered contract value."""
    if not isinstance(record, dict):
        return record
    original = first_value(record, ORIGINAL_KEYS)
    revised = first_value(record, REVISED_KEYS)
    source_id = first_value(record, ("source_id", "sentence_id", "sourceId", "id"))
    change_type = record.get("change_type", record.get("type"))
    if isinstance(change_type, str):
        change_type = [] if change_type.lower() in {"unchanged", "none", "no_change"} else [change_type]
    change_status = record.get("status")
    type_marker = change_type[0].lower() if (
        isinstance(change_type, list) and len(change_type) == 1 and isinstance(change_type[0], str)
    ) else ""
    if change_status in (None, ""):
        if record.get("needs_confirmation") is True or type_marker == "needs_confirmation":
            change_status = "needs_confirmation"
        else:
            change_status = "unchanged" if original == revised else "changed"
    evidence = first_value(record, ("evidence", "source_reference", "source_locator", "source"))
    if evidence in (None, ""):
        evidence = source_id
    location = first_value(record, ("location", "source_locator", "locator"))
    if location in (None, ""):
        location = evidence
    return {
        **record,
        "source_id": source_id,
        "location": location,
        "original": original,
        "revised": revised,
        "change_type": change_type,
        "reason": first_value(record, ("reason", "rationale", "explanation", "change_reason")),
        "evidence": evidence,
        "status": change_status,
    }


def resolve_change_records(
    result: dict[str, Any], result_path: Path, contract_names: set[str]
) -> tuple[list[Any], str | None, str | None]:
    for name in CONTRACT_RECORD_FIELDS:
        if name in contract_names and looks_like_sentence_ledger(result.get(name)):
            return result[name], None, name
    records = result.get("change_records")
    if "change_records" not in contract_names and isinstance(records, list):
        return records, None, None
    pointer = result.get("change_records_path")
    if "change_records" not in contract_names and pointer is None and isinstance(records, str):
        pointer = records
    if isinstance(pointer, str) and pointer:
        external_path = Path(pointer)
        if not external_path.is_absolute():
            external_path = result_path.parent / external_path
        payload = read_json(external_path)
        if isinstance(payload, dict):
            payload = payload.get("change_records")
        if not isinstance(payload, list):
            raise ValueError("external change records must be a JSON array or contain change_records array")
        return payload, str(external_path), None
    return [], None, None


def audit_glossary(path: Path, source: str, revised: str) -> tuple[list[str], list[str], dict[str, int]]:
    errors: list[str] = []
    warnings: list[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or [])
        missing_columns = sorted(GLOSSARY_COLUMNS - columns)
        if missing_columns:
            raise ValueError(f"glossary missing columns: {missing_columns}")
        rows: list[dict[str | None, Any]] = []
        for row in reader:
            if None in row:
                raise ValueError(f"glossary row {reader.line_num} has excess columns")
            if any(isinstance(value, str) and value.strip() for value in row.values()):
                rows.append(row)
    targets: dict[str, set[str]] = {}
    forbidden_hits = 0
    preferred_absent = 0
    for index, row in enumerate(rows, start=2):
        concept = (row.get("concept_id") or "").strip()
        source_term = (row.get("source_term") or "").strip()
        target = (row.get("target_term") or "").strip()
        locator = (row.get("source_locator") or "").strip()
        if not concept or not source_term or not target or not locator:
            errors.append(f"glossary row {index} lacks concept_id/source_term/target_term/source_locator")
            continue
        targets.setdefault(concept, set()).add(target)
        forbidden = [item.strip() for item in (row.get("forbidden_variants") or "").split("|") if item.strip()]
        for variant in forbidden:
            count = term_count(revised, variant)
            if count:
                forbidden_hits += count
                errors.append(f"forbidden term {variant!r} from {concept} occurs {count} time(s) in revised text")
        allowed = [item.strip() for item in (row.get("allowed_variants") or "").split("|") if item.strip()]
        abbreviation = (row.get("abbreviation") or "").strip()
        accepted = [target, abbreviation] + allowed
        if term_count(source, source_term) and not any(term_count(revised, item) for item in accepted):
            preferred_absent += 1
            warnings.append(f"source term {source_term!r} occurs but no accepted target form for {concept} was found")
    for concept, variants in sorted(targets.items()):
        if len(variants) > 1:
            errors.append(f"conflicting target terms for {concept}: {sorted(variants)}")
    return errors, warnings, {
        "rows": len(rows),
        "conflicting_concepts": sum(len(variants) > 1 for variants in targets.values()),
        "forbidden_hits": forbidden_hits,
        "preferred_absent": preferred_absent,
    }


def run_audit(args: argparse.Namespace) -> dict[str, Any]:
    source_path = Path(args.source).resolve()
    revised_path = Path(args.revised).resolve()
    case_path = Path(args.case).resolve()
    result_path = Path(args.result).resolve()
    source = read_text(source_path)
    revised = read_text(revised_path)
    case = read_json(case_path)
    result = read_json(result_path)
    if not source.strip():
        raise ValueError("source text is empty")
    if not revised.strip():
        raise ValueError("revised text is empty")
    if not isinstance(case, dict) or not isinstance(result, dict):
        raise ValueError("case and result JSON roots must be objects")

    errors: list[str] = []
    warnings: list[str] = []
    checks: dict[str, Any] = {}

    extractors: dict[str, Callable[[str], Counter[str]]] = {
        "numbers": regex_counter(NUMBER_RE),
        "units": measurement_units,
        "numeric_citations": regex_counter(CITATION_RE),
        "latex_commands": regex_counter(COMMAND_RE),
        "cross_references": normalize_crossrefs,
        "math_spans": math_spans,
        "inline_code": regex_counter(CODE_RE),
    }
    for name, extractor in extractors.items():
        source_tokens = extractor(source)
        revised_tokens = extractor(revised)
        missing, added = counter_delta(source_tokens, revised_tokens)
        passed = not missing and not added
        checks[name] = {
            "source_count": sum(source_tokens.values()),
            "revised_count": sum(revised_tokens.values()),
            "missing": missing,
            "added": added,
            "passed": passed,
        }
        if not passed:
            errors.append(f"{name} differ: missing={missing}, added={added}")

    contract_fields, contract_warnings = extract_contract_fields(case.get("output_contract"))
    contract_names = {name for name, _ in contract_fields}
    warnings.extend(contract_warnings)

    case_id = case.get("case_id")
    if case_id is None:
        errors.append("case.json has no case_id")
    elif result.get("case_id") != case_id:
        errors.append("result case_id differs from case.json")
    status = result_value(result, "status", "delivery_status", str, contract_names)
    if not isinstance(status, str) or status not in ALLOWED_STATUS:
        errors.append("status or delivery_status must be success, partial, or failed")

    field_results: dict[str, Any] = {}
    for name, descriptor in contract_fields:
        present = name in result
        field_result: dict[str, Any] = {"present": present, "type_checked": False}
        if not present:
            errors.append(f"missing original output_contract field: {name}")
        elif isinstance(descriptor, dict) and "type" in descriptor:
            type_ok = matches_declared_type(result[name], descriptor["type"])
            if type_ok is False:
                errors.append(f"output_contract field {name} has wrong declared type")
                field_result["type_checked"] = True
            elif type_ok is True:
                field_result["type_checked"] = True
        field_results[name] = field_result
    checks["output_contract"] = field_results

    sources = result_value(result, "sources", "source_records", list, contract_names)
    if not isinstance(sources, list) or not sources:
        errors.append("sources or source_records must be a non-empty array")
    else:
        for index, item in enumerate(sources):
            if not isinstance(item, (str, dict)) or not item:
                errors.append(f"sources[{index}] is empty or has unsupported type")
    uncertainty = result_value(result, "uncertainty", "uncertainties", list, contract_names)
    if not isinstance(uncertainty, list):
        errors.append("uncertainty or uncertainties must be an array; use [] when empty")

    records, external_records, ledger_field = resolve_change_records(result, result_path, contract_names)
    if ledger_field is not None:
        records = [normalize_contract_record(record) for record in records]
    if not records:
        errors.append("no change_records were found")
    record_counts = {"changed": 0, "unchanged": 0, "needs_confirmation": 0}
    seen_source_ids: set[str] = set()
    for index, record in enumerate(records):
        prefix = f"change_records[{index}]"
        if not isinstance(record, dict):
            errors.append(f"{prefix} must be an object")
            continue
        for key in ("source_id", "location", "original", "revised", "reason", "evidence", "status"):
            if key not in record or record[key] in (None, ""):
                errors.append(f"{prefix} missing {key}")
        if not isinstance(record.get("change_type"), list):
            errors.append(f"{prefix}.change_type must be an array")
        change_status = record.get("status")
        if not isinstance(change_status, str) or change_status not in ALLOWED_CHANGE_STATUS:
            errors.append(f"{prefix} has invalid status")
            continue
        source_id = record.get("source_id")
        if isinstance(source_id, str) and source_id:
            if source_id in seen_source_ids:
                errors.append(f"{prefix} duplicates source_id {source_id}")
            seen_source_ids.add(source_id)
        record_counts[change_status] += 1
        original = record.get("original")
        revised_record = record.get("revised")
        if not isinstance(original, str) or not isinstance(revised_record, str):
            errors.append(f"{prefix} original/revised must be strings")
            continue
        if original not in source:
            errors.append(f"{prefix} original text does not occur verbatim in --source")
        if revised_record not in revised:
            errors.append(f"{prefix} revised text does not occur verbatim in --revised")
        if change_status == "unchanged" and original != revised_record:
            errors.append(f"{prefix} is marked unchanged but text differs")
        if change_status == "changed" and original == revised_record:
            warnings.append(f"{prefix} is marked changed but text is identical")
        if change_status == "changed" and not record.get("change_type"):
            errors.append(f"{prefix} is changed but has no change_type")
    if record_counts["needs_confirmation"] and status == "success":
        errors.append("success cannot contain needs_confirmation records")
    checks["change_records"] = {
        "count": len(records), "external_path": external_records, "contract_field": ledger_field, **record_counts
    }

    coverage = result_value(result, "coverage", "coverage_audit", dict, contract_names)
    if not isinstance(coverage, dict):
        errors.append("coverage or coverage_audit must be an object")
    else:
        valid_counts: dict[str, int] = {}
        for key in ("total", "changed", "unchanged", "needs_confirmation", "remaining"):
            declared = coverage.get(key)
            if not isinstance(declared, int) or isinstance(declared, bool) or declared < 0:
                errors.append(f"coverage.{key} must be a present non-negative integer")
            else:
                valid_counts[key] = declared
        if "total" in valid_counts and "remaining" in valid_counts:
            if valid_counts["total"] != len(records) + valid_counts["remaining"]:
                errors.append("coverage.total must equal change record count plus remaining")
        for key, actual in record_counts.items():
            if key in valid_counts and valid_counts[key] != actual:
                errors.append(f"coverage.{key}={valid_counts[key]} but records contain {actual}")
        if valid_counts.get("remaining", 0) and status == "success":
            errors.append("success cannot have remaining source units")

    main_artifact = result_value(result, "main_artifact", "main_artifact_path", str, contract_names)
    if not isinstance(main_artifact, str) or not main_artifact:
        errors.append("main_artifact or main_artifact_path must be a non-empty path string")
    else:
        artifact_path = Path(main_artifact)
        if not artifact_path.is_absolute():
            artifact_path = result_path.parent / artifact_path
        if not artifact_path.is_file():
            errors.append(f"main_artifact does not exist: {artifact_path}")
        elif artifact_path.resolve() != revised_path:
            errors.append("main_artifact and --revised must identify the same final artifact")

    inline_text_fields = [
        name for name in ("polished_text", "revised_text", "edited_text", "polished", "edited")
        if name in contract_names and isinstance(result.get(name), str)
    ]
    inline_binding = {}
    for name in inline_text_fields:
        matches = result[name] == revised
        inline_binding[name] = matches
        if not matches:
            errors.append(f"contract inline field {name} differs from the final revised artifact")
    checks["inline_main_text"] = inline_binding

    verification = result_value(result, "verification", "verification_audit", dict, contract_names)
    if not isinstance(verification, dict) or not verification:
        errors.append("verification or verification_audit must be a non-empty object recording performed and unperformed checks")

    glossary_summary: dict[str, int] | None = None
    if args.glossary:
        glossary_errors, glossary_warnings, glossary_summary = audit_glossary(
            Path(args.glossary).resolve(), source, revised
        )
        errors.extend(glossary_errors)
        warnings.extend(glossary_warnings)

    return {
        "schema_version": "academic-language-polish-audit/v1",
        "status": "failed" if errors else ("passed_with_warnings" if warnings else "passed"),
        "source": str(source_path),
        "revised": str(revised_path),
        "case": str(case_path),
        "result": str(result_path),
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
        "glossary": glossary_summary,
        "scope_note": "Deterministic surface and top-level contract checks only; nested output schemas, semantic equivalence, complete source coverage, and scientific correctness require separate review.",
    }


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="UTF-8 source text")
    parser.add_argument("--revised", required=True, help="UTF-8 polished text")
    parser.add_argument("--case", required=True, help="Original case.json")
    parser.add_argument("--result", required=True, help="Structured result.json")
    parser.add_argument("--glossary", help="Optional filled terminology CSV")
    parser.add_argument("--report", required=True, help="Output audit JSON")
    args = parser.parse_args()
    report_path = Path(args.report).resolve()
    try:
        report = run_audit(args)
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError, csv.Error) as exc:
        report = {
            "schema_version": "academic-language-polish-audit/v1",
            "status": "error",
            "errors": [f"{type(exc).__name__}: {exc}"],
            "warnings": [],
            "scope_note": "Audit could not be completed; no semantic or scientific conclusion is implied.",
        }
        write_report(report_path, report)
        print(json.dumps({"status": report["status"], "errors": report["errors"]}, ensure_ascii=False))
        return 1
    write_report(report_path, report)
    print(json.dumps({
        "status": report["status"],
        "errors": len(report["errors"]),
        "warnings": len(report["warnings"]),
        "report": str(report_path),
    }, ensure_ascii=False))
    return 2 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Audit evidence-grounded methods-chapter deliverables using only stdlib."""

import argparse
import json
from pathlib import Path
import sys

CATEGORIES = (
    "steps",
    "experimental_setup",
    "parameters",
    "data",
    "controls",
    "reproducibility_limitations",
)
COVERAGE_STATES = {"supported", "missing", "conflict", "not_applicable"}
STATUSES = {"success", "partial", "failed"}
UNCERTAINTY_KINDS = {"missing", "conflict", "unverifiable", "execution"}
GENERIC_FIELDS = ("status", "artifacts", "sources", "uncertainty", "changes")
SCHEMA_KEYS = {
    "$schema", "$id", "title", "description", "version", "format",
    "required", "additionalProperties", "type", "fields",
}
TEXT_SUFFIXES = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini",
    ".cfg", ".csv", ".tsv", ".py", ".sh", ".log", ".html", ".tex",
}


def load_json(path, label):
    try:
        with Path(path).open("r", encoding="utf-8-sig") as handle:
            value = json.load(handle)
    except FileNotFoundError:
        raise ValueError(f"{label} not found: {path}")
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} is not readable UTF-8 JSON: {path}: {exc}")
    if not isinstance(value, dict):
        raise ValueError(f"{label} must contain a JSON object: {path}")
    return value


def parse_contract(contract):
    """Return top-level field names and descriptors; never discard business names."""
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            descriptors = contract["properties"]
            return list(descriptors), descriptors
        if "fields" in contract and set(contract).issubset(SCHEMA_KEYS):
            fields = contract["fields"]
            is_descriptor = isinstance(fields, dict) and "type" in fields
            if isinstance(fields, list) or (isinstance(fields, dict) and not is_descriptor):
                if isinstance(fields, dict):
                    return list(fields), fields
                return parse_contract(fields)
        return list(contract), contract
    if isinstance(contract, list):
        names = []
        descriptors = {}
        for index, item in enumerate(contract):
            if isinstance(item, str) and item:
                names.append(item)
            elif isinstance(item, dict):
                name = next(
                    (item[key] for key in ("name", "key", "field")
                     if isinstance(item.get(key), str) and item[key]),
                    None,
                )
                if name is None:
                    raise ValueError(f"output_contract[{index}] lacks a string name/key/field")
                names.append(name)
                descriptors[name] = item
            else:
                raise ValueError(f"output_contract[{index}] must be a field name or object")
        return names, descriptors
    raise ValueError("output_contract must be an object or an array")


def json_type_matches(value, declared):
    checks = {
        "string": lambda item: isinstance(item, str),
        "number": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
        "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
        "boolean": lambda item: isinstance(item, bool),
        "array": lambda item: isinstance(item, list),
        "object": lambda item: isinstance(item, dict),
        "null": lambda item: item is None,
    }
    if isinstance(declared, list):
        return any(json_type_matches(value, item) for item in declared)
    if not isinstance(declared, str):
        return False
    return checks.get(declared, lambda item: True)(value)


def resolve_path(path_text, root):
    path = Path(path_text)
    candidate = path if path.is_absolute() else Path(root) / path
    try:
        return candidate.resolve()
    except OSError:
        return candidate.absolute()


def contained_in(path, root):
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def normalized(text):
    return " ".join(text.split())


def check_quote(path, quote, label, errors):
    if path.suffix.lower() not in TEXT_SUFFIXES or not path.is_file():
        return
    try:
        if path.stat().st_size > 4 * 1024 * 1024:
            return
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        errors.append(f"{label} text is unreadable: {path}: {exc}")
        return
    if normalized(quote) not in normalized(content):
        errors.append(f"{label} quote not found in {path}")


def parse_field_map(values, errors):
    mapping = {field: field for field in GENERIC_FIELDS}
    for value in values:
        generic, separator, actual = value.partition("=")
        if not separator or generic not in mapping or not actual:
            errors.append(f"invalid --field-map {value!r}; expected generic=actual")
            continue
        mapping[generic] = actual
    return mapping


def audit_contract(case, result, explicit_fields, errors):
    case_id = case.get("case_id")
    if case_id is None:
        errors.append("case.json lacks case_id")
    elif result.get("case_id") != case_id:
        errors.append("result.case_id does not exactly match case.json")

    descriptors = {}
    scope = "top_level"
    if explicit_fields:
        fields = list(dict.fromkeys(explicit_fields))
        scope = "explicit_fields_only"
        if "output_contract" in case:
            try:
                auto_fields, descriptors = parse_contract(case["output_contract"])
            except ValueError:
                auto_fields = []
            omitted = [field for field in auto_fields if field not in fields]
            for field in omitted:
                errors.append(f"contract field omitted from --contract-field checks: {field}")
            if auto_fields and not omitted:
                scope = "top_level"
    else:
        if "output_contract" not in case:
            errors.append("case.json lacks output_contract")
            return scope
        try:
            fields, descriptors = parse_contract(case["output_contract"])
        except ValueError as exc:
            errors.append(f"cannot parse output_contract: {exc}; list every field with --contract-field")
            return "unverified"
        if not fields:
            errors.append("output_contract yielded no fields; list every field with --contract-field")
            return "unverified"

    for field in fields:
        if field not in result:
            errors.append(f"missing output_contract field: {field}")
            continue
        descriptor = descriptors.get(field)
        if isinstance(descriptor, dict) and "type" in descriptor:
            if not json_type_matches(result[field], descriptor["type"]):
                errors.append(f"field {field} does not match declared type {descriptor['type']}")
    return scope


def artifact_path(item):
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        return item.get("path")
    return None


def audit_common_result(result, output_root, mapping, errors):
    missing = [f"{generic}->{actual}" for generic, actual in mapping.items() if actual not in result]
    for item in missing:
        errors.append(f"missing generic result information: {item}")
    if missing:
        return None

    status = result[mapping["status"]]
    if status not in STATUSES:
        errors.append("status must be success, partial, or failed")
    values = {}
    for generic in ("sources", "uncertainty", "changes", "artifacts"):
        value = result[mapping[generic]]
        if not isinstance(value, list):
            errors.append(f"{mapping[generic]} must be an array")
            value = []
        values[generic] = value
    values["status"] = status

    if status in {"success", "partial"} and not values["artifacts"]:
        errors.append(f"{status} result must reference at least one artifact")
    if status == "success":
        if not values["sources"]:
            errors.append("success result must contain sources")
        if not values["changes"]:
            errors.append("success result must contain change/addition records")
        if values["uncertainty"]:
            errors.append("success cannot retain open uncertainty; use partial or resolve the items")
    if status in {"partial", "failed"} and not values["uncertainty"]:
        errors.append(f"{status} result must identify uncertainty or failure details")

    for index, item in enumerate(values["sources"]):
        if isinstance(item, str) and item.strip():
            continue
        if not isinstance(item, dict):
            errors.append(f"sources[{index}] must be nonempty text or an object")
            continue
        if not item.get("path") or not item.get("locator"):
            errors.append(f"sources[{index}] needs path and locator")
        if "fact_ids" in item and not isinstance(item["fact_ids"], list):
            errors.append(f"sources[{index}].fact_ids must be an array")

    for index, item in enumerate(values["uncertainty"]):
        if not isinstance(item, dict):
            errors.append(f"uncertainty[{index}] must be an object")
            continue
        if not item.get("id"):
            errors.append(f"uncertainty[{index}] lacks id")
        if item.get("kind") not in UNCERTAINTY_KINDS:
            errors.append(f"uncertainty[{index}].kind is invalid")
        if not item.get("affects"):
            errors.append(f"uncertainty[{index}] needs affects")
        if not item.get("question") and not item.get("detail"):
            errors.append(f"uncertainty[{index}] needs question or detail")

    for index, item in enumerate(values["changes"]):
        if isinstance(item, str) and item.strip():
            continue
        if not isinstance(item, dict):
            errors.append(f"changes[{index}] must be nonempty text or an object")
            continue
        action = item.get("action")
        if not action or not item.get("target"):
            errors.append(f"changes[{index}] needs action and target")
        if "evidence_ids" in item and not isinstance(item["evidence_ids"], list):
            errors.append(f"changes[{index}].evidence_ids must be an array")
        if action in {"modified", "revised", "aligned", "deleted", "removed"}:
            if "before" not in item or "after" not in item:
                errors.append(f"changes[{index}] {action} needs before and after")
        if action == "derived" and not item.get("formula"):
            errors.append(f"changes[{index}] derived needs formula")

    root = Path(output_root).resolve()
    for index, artifact in enumerate(values["artifacts"]):
        path_text = artifact_path(artifact)
        if not isinstance(path_text, str) or not path_text:
            errors.append(f"artifacts[{index}] must be a path or an object with a path")
            continue
        path = resolve_path(path_text, root)
        if not contained_in(path, root):
            errors.append(f"artifact escapes output root: {path_text}")
        elif not path.is_file() or path.stat().st_size == 0:
            errors.append(f"artifact is missing or empty: {path_text}")
    return values


def audit_evidence(evidence, common, case_id, input_root, output_root, errors):
    if evidence.get("case_id") != case_id:
        errors.append("evidence.case_id does not match case.json")
    facts = evidence.get("facts")
    coverage = evidence.get("coverage")
    mappings = evidence.get("mappings")
    if not isinstance(facts, list):
        errors.append("evidence.facts must be an array")
        facts = []
    if not isinstance(coverage, dict):
        errors.append("evidence.coverage must be an object")
        coverage = {}
    if not isinstance(mappings, list):
        errors.append("evidence.mappings must be an array")
        mappings = []

    fact_ids = set()
    for index, fact in enumerate(facts):
        if not isinstance(fact, dict):
            errors.append(f"facts[{index}] must be an object")
            continue
        fact_id = fact.get("id")
        if not isinstance(fact_id, str) or not fact_id:
            errors.append(f"facts[{index}] lacks a nonempty id")
        elif fact_id in fact_ids:
            errors.append(f"duplicate fact id: {fact_id}")
        else:
            fact_ids.add(fact_id)
        if fact.get("category") not in CATEGORIES:
            errors.append(f"facts[{index}].category is invalid")
        if not fact.get("name"):
            errors.append(f"facts[{index}] lacks name")
        if "value" not in fact or fact["value"] is None:
            errors.append(f"facts[{index}] needs a known non-null value")
        source = fact.get("source")
        if not isinstance(source, dict):
            errors.append(f"facts[{index}].source must be an object")
            continue
        for key in ("path", "locator", "quote"):
            if not isinstance(source.get(key), str) or not source.get(key).strip():
                errors.append(f"facts[{index}].source.{key} must be nonempty")
        if input_root and isinstance(source.get("path"), str) and source["path"]:
            source_path = resolve_path(source["path"], input_root)
            if not source_path.is_file():
                errors.append(f"source file not found for fact {fact_id or index}: {source['path']}")
            elif isinstance(source.get("quote"), str) and source["quote"]:
                check_quote(source_path, source["quote"], f"source for {fact_id or index}", errors)

    uncertainty_ids = {
        item.get("id") for item in common["uncertainty"]
        if isinstance(item, dict) and item.get("id")
    }
    unresolved = []
    for category in CATEGORIES:
        entry = coverage.get(category)
        if not isinstance(entry, dict):
            errors.append(f"coverage.{category} must be an object")
            continue
        state = entry.get("state")
        if state not in COVERAGE_STATES:
            errors.append(f"coverage.{category}.state is invalid")
            continue
        refs = entry.get("fact_ids")
        if not isinstance(refs, list):
            errors.append(f"coverage.{category}.fact_ids must be an array")
            refs = []
        for ref in refs:
            if ref not in fact_ids:
                errors.append(f"coverage.{category} references unknown fact id: {ref}")
        if state == "supported" and not refs:
            errors.append(f"coverage.{category} is supported without fact_ids")
        if state == "not_applicable" and not entry.get("note"):
            errors.append(f"coverage.{category} not_applicable needs a reason")
        if state in {"missing", "conflict"}:
            unresolved.append(category)
            refs = entry.get("uncertainty_ids")
            if not isinstance(refs, list) or not refs:
                errors.append(f"coverage.{category} {state} needs uncertainty_ids")
            else:
                for ref in refs:
                    if ref not in uncertainty_ids:
                        errors.append(f"coverage.{category} references unknown uncertainty id: {ref}")
    if common["status"] == "success" and unresolved:
        errors.append("success conflicts with missing/conflict coverage: " + ", ".join(unresolved))

    mapped_fact_ids = set()
    output_root = Path(output_root).resolve()
    for index, mapping in enumerate(mappings):
        if not isinstance(mapping, dict):
            errors.append(f"mappings[{index}] must be an object")
            continue
        output = mapping.get("output")
        refs = mapping.get("fact_ids")
        if not isinstance(output, dict):
            errors.append(f"mappings[{index}].output must be an object")
            continue
        for key in ("path", "locator", "quote"):
            if not isinstance(output.get(key), str) or not output.get(key).strip():
                errors.append(f"mappings[{index}].output.{key} must be nonempty")
        if not isinstance(refs, list) or not refs:
            errors.append(f"mappings[{index}].fact_ids must be a nonempty array")
            refs = []
        for ref in refs:
            if ref not in fact_ids:
                errors.append(f"mappings[{index}] references unknown fact id: {ref}")
            mapped_fact_ids.add(ref)
        if isinstance(output.get("path"), str) and output["path"]:
            output_path = resolve_path(output["path"], output_root)
            if not contained_in(output_path, output_root) or not output_path.is_file():
                errors.append(f"mappings[{index}] output file is invalid: {output['path']}")
            elif isinstance(output.get("quote"), str) and output["quote"]:
                check_quote(output_path, output["quote"], f"mappings[{index}]", errors)

    for category, entry in coverage.items():
        if isinstance(entry, dict) and entry.get("state") == "supported":
            for ref in entry.get("fact_ids", []):
                if ref in fact_ids and ref not in mapped_fact_ids:
                    errors.append(f"supported fact lacks final-output mapping: {ref}")

    for index, source_item in enumerate(common["sources"]):
        if isinstance(source_item, dict):
            for ref in source_item.get("fact_ids", []):
                if ref not in fact_ids:
                    errors.append(f"sources[{index}] references unknown fact id: {ref}")
            if input_root and source_item.get("path"):
                source_path = resolve_path(source_item["path"], input_root)
                if not source_path.is_file():
                    errors.append(f"sources[{index}] file not found: {source_item['path']}")
    for index, change in enumerate(common["changes"]):
        if isinstance(change, dict):
            for ref in change.get("evidence_ids", []):
                if ref not in fact_ids:
                    errors.append(f"changes[{index}] references unknown fact id: {ref}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--result", required=True)
    parser.add_argument("--evidence")
    parser.add_argument("--input-root")
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--contract-field", action="append", default=[])
    parser.add_argument("--field-map", action="append", default=[])
    args = parser.parse_args()
    errors = []
    try:
        case = load_json(args.case, "case")
        result = load_json(args.result, "result")
        evidence = load_json(args.evidence, "evidence") if args.evidence else None
    except ValueError as exc:
        print(f"AUDIT ERROR: {exc}", file=sys.stderr)
        return 2

    scope = audit_contract(case, result, args.contract_field, errors)
    field_map = parse_field_map(args.field_map, errors)
    common = audit_common_result(result, args.output_root, field_map, errors)
    status = result.get(field_map["status"])
    if evidence is not None and common is not None:
        audit_evidence(evidence, common, case.get("case_id"), args.input_root, args.output_root, errors)
    elif status == "success" and evidence is None:
        errors.append("success requires --evidence with a complete evidence ledger")

    if errors:
        print("AUDIT FAILED")
        for error in errors:
            print(f"- {error}")
        return 1
    checked = len(args.contract_field) if args.contract_field else len(parse_contract(case["output_contract"])[0])
    print(
        f"AUDIT PASSED: case_id={case.get('case_id')}; "
        f"fields_checked={checked}; contract_scope={scope}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

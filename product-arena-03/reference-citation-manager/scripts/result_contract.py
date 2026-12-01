#!/usr/bin/env python3
"""Validate the case-specific result envelope and delivered artifact paths."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any


METADATA_KEYS = {"$schema", "$id", "title", "description", "type", "required", "additionalProperties"}
TYPE_MAP = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "number": (int, float),
    "integer": int,
    "null": type(None),
}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                         prefix=f".{path.name}.", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def contract_fields(contract: Any) -> dict[str, Any]:
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            return dict(contract["properties"])
        if "fields" in contract and len(contract) <= 3:
            return contract_fields(contract["fields"])
        return {key: value for key, value in contract.items() if key not in METADATA_KEYS}
    if isinstance(contract, list):
        fields = {}
        for item in contract:
            if isinstance(item, str):
                fields[item] = {}
            elif isinstance(item, dict):
                name = item.get("name") or item.get("field") or item.get("key")
                if isinstance(name, str):
                    fields[name] = item
        return fields
    return {}


def json_type_matches(value: Any, expected: str) -> bool:
    python_type = TYPE_MAP.get(expected)
    if python_type is None:
        return True
    if expected in {"number", "integer"} and isinstance(value, bool):
        return False
    return isinstance(value, python_type)


def type_errors(value: Any, specification: Any, path: str) -> list[str]:
    if isinstance(specification, str) and specification in TYPE_MAP:
        specification = {"type": specification}
    if not isinstance(specification, dict):
        return []
    expected = specification.get("type")
    expected_types = expected if isinstance(expected, list) else [expected]
    if expected is not None:
        valid_types = [item for item in expected_types if isinstance(item, str) and item in TYPE_MAP]
        if valid_types and not any(json_type_matches(value, item) for item in valid_types):
            return [f"{path}: expected {expected}, got {type(value).__name__}"]
    if value is None:
        return []
    errors = []
    if isinstance(value, dict):
        properties = specification.get("properties", {})
        if isinstance(properties, dict):
            for required in specification.get("required", []):
                if required not in value:
                    errors.append(f"{path}: missing required nested field {required}")
            for key, nested in properties.items():
                if key in value:
                    errors.extend(type_errors(value[key], nested, f"{path}.{key}"))
    if isinstance(value, list) and "items" in specification:
        for index, item in enumerate(value):
            errors.extend(type_errors(item, specification["items"], f"{path}[{index}]"))
    return errors


def artifact_paths(value: Any) -> list[str]:
    paths = []
    if isinstance(value, str):
        paths.append(value)
    elif isinstance(value, list):
        for item in value:
            paths.extend(artifact_paths(item))
    elif isinstance(value, dict):
        direct = value.get("path") or value.get("file_path")
        if isinstance(direct, str):
            paths.append(direct)
        else:
            for item in value.values():
                paths.extend(artifact_paths(item))
    return paths


def validate(case_path: Path, result_path: Path, output_root: Path, citation_audit: Path | None) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    case = load_json(case_path)
    result = load_json(result_path)
    if not isinstance(case, dict) or not isinstance(result, dict):
        raise ValueError("case.json and result.json must be JSON objects")
    fields = contract_fields(case.get("output_contract", {}))
    if not fields:
        errors.append("No output_contract fields could be determined; inspect the actual case schema")
    if result.get("case_id") != case.get("case_id"):
        errors.append("case_id does not exactly match case.json")
    status = result.get("status")
    if status not in {"success", "partial", "failed"}:
        errors.append("status must be success, partial, or failed")

    for field, specification in fields.items():
        if field not in result:
            errors.append(f"Missing original output_contract field: {field}")
            continue
        value = result[field]
        if value is None or (isinstance(value, str) and not value.strip()):
            if status == "success":
                errors.append(f"Unpopulated output_contract field: {field}")
            else:
                warnings.append(f"Incomplete field retained without fabrication: {field}")
        errors.extend(type_errors(value, specification, f"output_contract field {field}"))

    if "sources" not in result:
        errors.append("Missing sources")
    if "uncertainty" not in result:
        errors.append("Missing uncertainty")
    changes = result.get("change_records", result.get("changes"))
    if not isinstance(changes, list):
        errors.append("change_records (or changes) must be an array")
    if status == "success" and not result.get("sources"):
        errors.append("success requires at least one source")
    if status in {"partial", "failed"} and not result.get("uncertainty"):
        errors.append(f"{status} requires specific uncertainty or failure records")

    paths = artifact_paths(result.get("artifacts"))
    if not paths:
        errors.append("artifacts must locate at least one delivered file")
    root = output_root.resolve()
    delivered = set()
    for raw_path in paths:
        path = Path(raw_path)
        resolved = (root / path).resolve() if not path.is_absolute() else path.resolve()
        if not resolved.is_relative_to(root):
            errors.append(f"Artifact is outside output root: {raw_path}")
        elif not resolved.is_file():
            errors.append(f"Artifact does not exist: {raw_path}")
        else:
            delivered.add(resolved)

    if citation_audit is not None:
        audit = load_json(citation_audit)
        audit_status = audit.get("status") if isinstance(audit, dict) else None
        if not isinstance(audit, dict) or audit.get("schema_version") != "citation-audit/v1":
            errors.append("Citation audit has the wrong schema")
        elif audit.get("case_id") != case.get("case_id"):
            errors.append("Citation audit case_id differs from result case_id")
        if audit_status not in {"pass", "pass_with_warnings", "fail"}:
            errors.append("Citation audit has no recognized status")
        elif audit_status == "fail":
            errors.append("Citation audit reports unresolved errors")
        elif status == "success" and audit_status != "pass":
            errors.append("success requires a citation audit with status=pass")
        if isinstance(audit, dict) and audit_status in {"pass", "pass_with_warnings"}:
            source = audit.get("source_artifact")
            if not isinstance(source, dict) or source.get("checked_against_file") is not True:
                errors.append("Citation audit has not checked the final artifact file hash")
            else:
                binding = source.get("binding")
                raw_binding = binding.get("path") if isinstance(binding, dict) else None
                if not isinstance(raw_binding, str) or not raw_binding.strip():
                    errors.append("Citation audit lacks a final artifact path binding")
                else:
                    binding_path = Path(raw_binding)
                    resolved_binding = (root / binding_path).resolve() if not binding_path.is_absolute() else binding_path.resolve()
                    if resolved_binding not in delivered:
                        errors.append("Citation audit artifact is not one of the existing delivered artifacts")

    return {
        "schema_version": "result-contract-audit/v1",
        "status": "valid" if not errors else "invalid",
        "case_id": case.get("case_id"),
        "expected_contract_fields": list(fields),
        "errors": errors,
        "warnings": warnings,
        "scope": "Contract, status and artifact checks only; scientific correctness requires source and citation audits.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, type=Path)
    parser.add_argument("--result", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--citation-audit", type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        report = validate(args.case, args.result, args.output_root, args.citation_audit)
        write_json_atomic(args.report, report)
        print(json.dumps({"status": report["status"], "report": str(args.report)}, ensure_ascii=False))
        return 0 if report["status"] == "valid" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

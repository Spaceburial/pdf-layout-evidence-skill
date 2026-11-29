#!/usr/bin/env python3
"""Initialize and validate case-specific result.json without inventing content."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ALLOWED_STATUS = {"success", "partial", "undetermined", "refused", "failed"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def write_json(path: Path, value: Any) -> None:
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def contract_fields(contract: Any) -> list[str]:
    """Support the challenge's field map plus common list/JSON-Schema variants."""
    if isinstance(contract, dict):
        if isinstance(contract.get("properties"), dict):
            return list(contract["properties"])
        if "fields" in contract and len(contract) <= 3:
            return contract_fields(contract["fields"])
        metadata = {"$schema", "$id", "title", "description", "type", "required", "additionalProperties"}
        return [key for key in contract if key not in metadata]
    if isinstance(contract, list):
        fields = []
        for item in contract:
            if isinstance(item, str):
                fields.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("field") or item.get("key")
                if isinstance(name, str):
                    fields.append(name)
        return fields
    return []


def initialize(case_path: Path, document_path: Path, result_path: Path, force: bool) -> int:
    if result_path.exists() and not force:
        raise ValueError(f"Refusing to overwrite existing result without --force: {result_path}")
    case = load_json(case_path)
    document = load_json(document_path)
    if not isinstance(case, dict) or "case_id" not in case:
        raise ValueError("case.json must be an object containing case_id")
    fields = contract_fields(case.get("output_contract", {}))
    if not fields:
        raise ValueError("No output_contract fields could be determined; inspect case.json manually")
    status = "failed" if document.get("status") == "failed" else "partial"
    result: dict[str, Any] = {field: None for field in fields}
    result["case_id"] = case["case_id"]
    result["status"] = status
    result["sources"] = [{
        "file_name": document.get("source", {}).get("file_name"),
        "sha256": document.get("source", {}).get("sha256"),
        "role": "primary_input",
    }]
    result["uncertainty"] = [{
        "type": "unfinished_case",
        "message": "Contract fields are initialized to null and must be populated from actual case materials.",
    }] + list(document.get("uncertainty", []))
    result["changes"] = [{"at": utc_now(), "action": "initialized_result",
                          "details": "Preserved every output_contract field; no field content has been inferred."}]
    write_json(result_path, result)
    print(json.dumps({"status": status, "result": str(result_path), "contract_fields": fields}, ensure_ascii=False))
    return 0


def is_missing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def validate(case_path: Path, result_path: Path, report_path: Path) -> int:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        case = load_json(case_path)
        result = load_json(result_path)
    except (OSError, json.JSONDecodeError) as error:
        report = {"status": "invalid", "errors": [f"JSON read failed: {error}"], "warnings": []}
        write_json(report_path, report)
        print(json.dumps(report, ensure_ascii=False), file=sys.stderr)
        return 2
    if not isinstance(case, dict) or not isinstance(result, dict):
        errors.append("case.json and result.json must both be JSON objects")
        fields: list[str] = []
    else:
        fields = contract_fields(case.get("output_contract", {}))
        if not fields:
            errors.append("No output_contract fields could be determined")
        if result.get("case_id") != case.get("case_id"):
            errors.append("case_id does not exactly match case.json")
        for field in fields:
            if field not in result:
                errors.append(f"Missing original output_contract field: {field}")
            elif is_missing(result[field]):
                if result.get("status") == "success":
                    errors.append(f"Unpopulated output_contract field: {field}")
                else:
                    warnings.append(f"Unpopulated field retained as incomplete rather than fabricated: {field}")
        status = result.get("status")
        if status not in ALLOWED_STATUS:
            errors.append(f"status must be one of {sorted(ALLOWED_STATUS)}")
        for required in ("sources", "uncertainty", "changes"):
            if required not in result:
                errors.append(f"Missing runtime field: {required}")
        if "sources" in result and not isinstance(result["sources"], (list, dict)):
            errors.append("sources must be a list or object")
        if "uncertainty" in result and not isinstance(result["uncertainty"], (list, dict, str)):
            errors.append("uncertainty must be a list, object or string")
        if "changes" in result and not isinstance(result["changes"], list):
            errors.append("changes must be a list")
        if status == "success":
            if not result.get("sources"):
                errors.append("success requires at least one source")
            final_uncertainty = result.get("uncertainty")
            unfinished = (
                (isinstance(final_uncertainty, dict) and final_uncertainty.get("type") == "unfinished_case")
                or (isinstance(final_uncertainty, list) and any(isinstance(item, dict) and item.get("type") == "unfinished_case" for item in final_uncertainty))
                or (isinstance(final_uncertainty, str) and "unfinished_case" in final_uncertainty)
            )
            if unfinished:
                errors.append("success cannot retain the unfinished_case initialization placeholder")
            if final_uncertainty:
                warnings.append("Review nonempty uncertainty records before claiming success")
        if status in {"partial", "undetermined", "refused", "failed"} and not result.get("uncertainty"):
            errors.append(f"{status} result must explain its limits in uncertainty")
    report = {
        "status": "valid" if not errors else "invalid",
        "case_id": case.get("case_id") if isinstance(case, dict) else None,
        "expected_contract_fields": fields,
        "errors": errors,
        "warnings": warnings,
        "checked_at": utc_now(),
        "scope": "Structural and honesty checks only; scientific correctness and visual transcription still require evidence review.",
    }
    write_json(report_path, report)
    print(json.dumps({"status": report["status"], "errors": errors, "warnings": warnings,
                      "report": str(report_path)}, ensure_ascii=False))
    return 0 if not errors else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    init_parser = subparsers.add_parser("init", help="Create an honest partial result containing all contract fields")
    init_parser.add_argument("--case", type=Path, required=True)
    init_parser.add_argument("--document", type=Path, required=True)
    init_parser.add_argument("--result", type=Path, required=True)
    init_parser.add_argument("--force", action="store_true")
    check_parser = subparsers.add_parser("check", help="Validate final result structure and status")
    check_parser.add_argument("--case", type=Path, required=True)
    check_parser.add_argument("--result", type=Path, required=True)
    check_parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            return initialize(args.case, args.document, args.result, args.force)
        return validate(args.case, args.result, args.report)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

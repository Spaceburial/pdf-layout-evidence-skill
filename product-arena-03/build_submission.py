#!/usr/bin/env python3
"""Build and validate this challenge's formal Skill resources from an allowlist."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import zipfile


ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "reference-citation-manager"
ALLOWLIST = (
    "SKILL.md",
    "scripts/citation_audit.py",
    "scripts/citation_io.py",
    "scripts/result_contract.py",
    "references/audit-format.md",
    "references/io-format.md",
    "references/methods.md",
    "references/minimal-example.md",
)
ALLOWED_SUFFIXES = {".md", ".py", ".txt"}
SECRET_PATTERNS = (
    re.compile(r"asp_[A-Za-z0-9_-]{12,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{20,}"),
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_sources(github_url: str) -> tuple[list[dict], list[str]]:
    errors = []
    if not re.fullmatch(r"https://github\.com/[^/\s]+/[^/\s]+(?:/[^\s]*)?", github_url):
        errors.append("GitHub URL must be a public HTTPS repository, directory, or file URL")
    records = []
    for relative in (*ALLOWLIST, "GITHUB_URL.txt"):
        source = SKILL / relative if relative != "GITHUB_URL.txt" else None
        data = (github_url + "\n").encode("utf-8") if source is None else source.read_bytes() if source.is_file() else b""
        if source is not None and (source.is_symlink() or not source.is_file()):
            errors.append(f"Missing or symbolic-link source: {relative}")
            continue
        if PurePosixPath(relative).suffix not in ALLOWED_SUFFIXES:
            errors.append(f"Disallowed suffix: {relative}")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"Not UTF-8: {relative}: {exc}")
            continue
        if data.startswith(b"\xef\xbb\xbf") or b"\r" in data:
            errors.append(f"BOM or non-LF line ending: {relative}")
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(f"Potential credential: {relative}")
        if relative.endswith(".py"):
            compile(text, relative, "exec")
        records.append({"path": relative, "bytes": len(data), "sha256": digest(data), "data": data})

    if len(records) > 50 or any(item["bytes"] > 500 * 1024 for item in records) or sum(item["bytes"] for item in records) > 2 * 1024 * 1024:
        errors.append("Resource count or size exceeds official limits")
    skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    frontmatter = skill_text.split("---", 2)[1] if skill_text.startswith("---\n") else ""
    keys = [line.split(":", 1)[0].strip() for line in frontmatter.splitlines() if line and not line.startswith(" ")]
    if keys != ["name", "description"] or "name: reference-citation-manager" not in frontmatter:
        errors.append("Invalid constrained frontmatter or skill name")
    for target in re.findall(r"\]\(([^)]+)\)", skill_text):
        if "://" not in target and not target.startswith("#") and not (SKILL / target).is_file():
            errors.append(f"Unresolved resource link: {target}")
    return records, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--github-url", required=True)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"v[0-9]+\.[0-9]+(?:-[a-z0-9-]+)?", args.version):
        raise SystemExit("Invalid version label")

    records, errors = validate_sources(args.github_url)
    submission = ROOT / f"submission-{args.version}"
    archive_path = ROOT / "dist" / f"reference-citation-manager-{args.version}.zip"
    report_path = ROOT / "build" / f"resource-manifest-{args.version}.json"
    for path in (archive_path, report_path):
        if path.exists():
            errors.append(f"Refusing to overwrite build artifact: {path}")
    expected = {item["path"] for item in records}
    if submission.exists():
        existing = [path for path in submission.rglob("*") if path.is_file()]
        unexpected = [path.relative_to(submission).as_posix() for path in existing if path.relative_to(submission).as_posix() not in expected]
        if unexpected:
            errors.append(f"Unexpected files in formal directory: {unexpected}")
        for relative in expected:
            if (submission / relative).exists():
                errors.append(f"Refusing to overwrite formal file: {relative}")
        if any(path.is_symlink() for path in submission.rglob("*")):
            errors.append("Symbolic link in formal directory")
    if errors:
        print(json.dumps({"status": "invalid", "errors": errors}, ensure_ascii=False, indent=2))
        return 1

    for record in records:
        target = submission / PurePosixPath(record["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(record["data"])
        if target.read_bytes() != record["data"]:
            raise RuntimeError(f"Copied content mismatch: {target}")

    with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for record in records:
            info = zipfile.ZipInfo(record["path"], date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            archive.writestr(info, record["data"])
    with zipfile.ZipFile(archive_path) as archive:
        if archive.testzip() is not None or set(archive.namelist()) != expected:
            raise RuntimeError("ZIP CRC or allowlist validation failed")
        for record in records:
            if digest(archive.read(record["path"])) != record["sha256"]:
                raise RuntimeError(f"ZIP content mismatch: {record['path']}")

    report = {
        "schema_version": "reference-citation-build/v1",
        "challenge_id": "product-arena-03-429cc14d",
        "version": args.version,
        "status": "valid",
        "file_count": len(records),
        "total_bytes": sum(item["bytes"] for item in records),
        "files": [{key: value for key, value in item.items() if key != "data"} for item in records],
        "submission_dir": str(submission.resolve()),
        "zip": str(archive_path.resolve()),
        "zip_sha256": digest(archive_path.read_bytes()),
        "permissions": "all ZIP members regular 0644; no symlinks",
        "scope": "Local structural and package validation only; not a platform score.",
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

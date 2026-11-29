#!/usr/bin/env python3
"""Build and validate the official Skill package from an explicit allowlist."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "pdf-layout-evidence"
ALLOWLIST = [
    "SKILL.md",
    "scripts/parse_pdf.py",
    "scripts/result_contract.py",
    "scripts/render_regions.py",
    "references/method.md",
    "references/minimal-example.md",
]
ALLOWED_SUFFIXES = {".md", ".py", ".txt"}
SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{20,}"),
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_sources(github_url: str) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    if not re.fullmatch(r"https://github\.com/[^/\s]+/[^/\s]+(?:/[^\s]*)?", github_url):
        errors.append("GITHUB_URL.txt requires a public HTTPS GitHub repository, directory or file URL")
    records = []
    for relative in ALLOWLIST + ["GITHUB_URL.txt"]:
        path = SKILL / relative if relative != "GITHUB_URL.txt" else None
        data = (github_url + "\n").encode("utf-8") if path is None else path.read_bytes()
        if path is not None and (path.is_symlink() or not path.is_file()):
            errors.append(f"Missing or symbolic-link resource: {relative}")
            continue
        if PurePosixPath(relative).suffix not in ALLOWED_SUFFIXES:
            errors.append(f"Disallowed resource suffix: {relative}")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as error:
            errors.append(f"Not UTF-8: {relative}: {error}")
            continue
        if b"\r\n" in data or b"\r" in data:
            errors.append(f"Non-LF line ending: {relative}")
        if data.startswith(b"\xef\xbb\xbf"):
            errors.append(f"UTF-8 BOM is not allowed: {relative}")
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                errors.append(f"Potential credential in {relative}")
        if relative.endswith(".py"):
            compile(text, relative, "exec")
        records.append({"path": relative, "bytes": len(data), "sha256": sha256(data), "data": data})
    if len(records) > 50:
        errors.append("More than 50 resource files")
    if any(record["bytes"] > 500 * 1024 for record in records):
        errors.append("A resource exceeds 500 KB")
    if sum(record["bytes"] for record in records) > 2 * 1024 * 1024:
        errors.append("Resources exceed 2 MB")
    skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    frontmatter = skill_text.split("---", 2)[1] if skill_text.startswith("---\n") else ""
    keys = [line.split(":", 1)[0].strip() for line in frontmatter.splitlines() if line and not line.startswith(" ")]
    if keys != ["name", "description"]:
        errors.append(f"SKILL.md frontmatter keys must be name, description; got {keys}")
    if "name: pdf-layout-evidence" not in frontmatter:
        errors.append("Frontmatter name does not match working directory")
    for target in re.findall(r"\]\(([^)]+)\)", skill_text):
        if "://" not in target and not target.startswith("#") and not (SKILL / target).is_file():
            errors.append(f"Unresolved SKILL.md resource link: {target}")
    return records, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--github-url", required=True)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "submission")
    parser.add_argument("--zip", type=Path, default=ROOT / "build" / "pdf-layout-evidence-submission.zip")
    parser.add_argument("--report", type=Path, default=ROOT / "build" / "build-report.json")
    args = parser.parse_args()
    records, errors = validate_sources(args.github_url)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    existing = [path for path in args.output_dir.rglob("*") if path.is_file()]
    expected = {PurePosixPath(record["path"]) for record in records}
    unexpected = [str(path.relative_to(args.output_dir)) for path in existing
                  if PurePosixPath(path.relative_to(args.output_dir).as_posix()) not in expected]
    if unexpected:
        errors.append(f"Unexpected files in formal output directory; move them out before building: {unexpected}")
    if any(path.is_symlink() for path in args.output_dir.rglob("*")):
        errors.append("Symbolic link found in formal output directory")
    if errors:
        print(json.dumps({"status": "failed", "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    for record in records:
        target = args.output_dir / PurePosixPath(record["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(record["data"])
        if target.read_bytes() != record["data"]:
            raise RuntimeError(f"Copied resource mismatch: {target}")
    args.zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for record in records:
            info = zipfile.ZipInfo(record["path"], date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100644 << 16)
            info.create_system = 3
            archive.writestr(info, record["data"])
    with zipfile.ZipFile(args.zip) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP CRC validation failed")
        zipped = set(archive.namelist())
        if zipped != {record["path"] for record in records}:
            raise RuntimeError("ZIP allowlist mismatch")
        for record in records:
            if sha256(archive.read(record["path"])) != record["sha256"]:
                raise RuntimeError(f"ZIP content mismatch: {record['path']}")
    report = {
        "status": "valid", "file_count": len(records),
        "total_bytes": sum(record["bytes"] for record in records),
        "files": [{key: value for key, value in record.items() if key != "data"} for record in records],
        "output_dir": str(args.output_dir.resolve()), "zip": str(args.zip.resolve()),
        "zip_sha256": sha256(args.zip.read_bytes()), "zip_bytes": args.zip.stat().st_size,
        "permissions": "all regular files archived as 0644; no shell entry point or symlinks",
        "scope": "Local structural/package validation only; not a platform result.",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Build a reproducible Skill resource ZIP from an explicit allowlist."""

import argparse
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "grounded-introduction-writing"
ALLOWLIST = [
    "SKILL.md",
    "GITHUB_URL.txt",
    "LICENSE.md",
    "scripts/audit.py",
    "references/evidence-and-review.md",
    "examples/synthetic.md",
]
ALLOWED_SUFFIXES = {".md", ".py", ".txt"}
SECRET_PATTERNS = [
    re.compile(r"asp_[A-Za-z0-9]+"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{20,}"),
    re.compile(r"C:\\Users\\"),
]


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def validate_candidate(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", value):
        raise ValueError("Candidate must contain only letters, digits, dot, and hyphen")


def validate_sources():
    if not SKILL.is_dir() or SKILL.is_symlink():
        raise ValueError("Skill source directory is missing or is a symlink")
    for path in SKILL.rglob("*"):
        if path.is_symlink():
            raise ValueError("Symlink is not allowed: {}".format(path))
    if len(ALLOWLIST) > 50:
        raise ValueError("Too many Skill files")
    hashes = {}
    total = 0
    for relative in ALLOWLIST:
        path = SKILL / relative
        if not path.is_file():
            raise ValueError("Missing allowlisted file: {}".format(relative))
        if path.suffix.lower() not in ALLOWED_SUFFIXES:
            raise ValueError("Disallowed file suffix: {}".format(relative))
        data = path.read_bytes()
        if len(data) > 500 * 1024:
            raise ValueError("File exceeds 500KB: {}".format(relative))
        total += len(data)
        if b"\r" in data:
            raise ValueError("CR/CRLF line endings are not allowed: {}".format(relative))
        text = data.decode("utf-8")
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                raise ValueError("Sensitive/private pattern in {}".format(relative))
        hashes[relative] = sha256_bytes(data)
    if total > 2 * 1024 * 1024:
        raise ValueError("Skill resources exceed 2MB")

    skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    parts = skill_text.split("---", 2)
    if len(parts) < 3 or parts[0]:
        raise ValueError("Invalid YAML frontmatter delimiters")
    keys = [line.split(":", 1)[0] for line in parts[1].splitlines() if line and not line.startswith(" ")]
    if keys != ["name", "description"]:
        raise ValueError("Frontmatter must contain only name and description")
    name = parts[1].split("name:", 1)[1].splitlines()[0].strip()
    if name != "grounded-introduction-writing" or len(name) >= 64:
        raise ValueError("Unexpected Skill name")
    github_lines = (SKILL / "GITHUB_URL.txt").read_text(encoding="utf-8").splitlines()
    expected = "https://github.com/Spaceburial/pdf-layout-evidence-skill/tree/main/product-arena-04/grounded-introduction-writing"
    if github_lines != [expected]:
        raise ValueError("GITHUB_URL.txt must contain only the current public task-directory URL")
    return hashes, total


def build(candidate):
    validate_candidate(candidate)
    hashes, total = validate_sources()
    output = ROOT / "submissions" / candidate
    dist = ROOT / "dist"
    archive = dist / "grounded-introduction-writing-{}.zip".format(candidate)
    if output.exists() or archive.exists():
        raise ValueError("Candidate output already exists; choose a new candidate name")
    output.mkdir(parents=True)
    dist.mkdir(parents=True, exist_ok=True)
    for relative in ALLOWLIST:
        source = SKILL / relative
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if source.read_bytes() != target.read_bytes():
            raise ValueError("Copy hash mismatch: {}".format(relative))

    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for relative in ALLOWLIST:
            data = (output / relative).read_bytes()
            info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, data)
    with zipfile.ZipFile(archive, "r") as bundle:
        if bundle.testzip() is not None:
            raise ValueError("ZIP CRC validation failed")
        if bundle.namelist() != ALLOWLIST:
            raise ValueError("ZIP members differ from allowlist")
        for relative in ALLOWLIST:
            if sha256_bytes(bundle.read(relative)) != hashes[relative]:
                raise ValueError("ZIP content mismatch: {}".format(relative))

    summary = {
        "candidate": candidate,
        "file_count": len(ALLOWLIST),
        "total_bytes": total,
        "files_sha256": hashes,
        "submission_dir": str(output),
        "resource_zip": str(archive),
        "resource_zip_sha256": sha256_bytes(archive.read_bytes()),
    }
    summary_path = dist / "grounded-introduction-writing-{}.build.json".format(candidate)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", required=True)
    arguments = parser.parse_args()
    build(arguments.candidate)

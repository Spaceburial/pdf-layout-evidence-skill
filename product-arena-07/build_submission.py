#!/usr/bin/env python3
"""Build an allowlisted Skill resource ZIP and validate official resource limits."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "latex-build-evidence"
ALLOWLIST = [
    "SKILL.md",
    "scripts/latex_audit.py",
    "references/method.md",
    "references/minimal-example.md",
]
ALLOWED_SUFFIXES = {".md", ".py", ".txt"}
SECRET_PATTERNS = [
    re.compile(r"asp_[A-Za-z0-9]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{20,}"),
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_sources(require_github: bool) -> tuple[list[str], dict[str, str]]:
    names = list(ALLOWLIST)
    github = SKILL / "GITHUB_URL.txt"
    if github.exists():
        names.append("GITHUB_URL.txt")
    elif require_github:
        raise ValueError("GITHUB_URL.txt is required for the final package")
    hashes: dict[str, str] = {}
    total = 0
    for relative in names:
        path = SKILL / PurePosixPath(relative)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing regular file: {relative}")
        raw = path.read_bytes()
        if len(raw) > 500 * 1024:
            raise ValueError(f"File exceeds 500 KB: {relative}")
        total += len(raw)
        if len(names) > 50 or total > 2 * 1024 * 1024:
            raise ValueError("Skill resource count or total-size limit exceeded")
        if path.suffix not in ALLOWED_SUFFIXES:
            raise ValueError(f"Unapproved suffix: {relative}")
        if b"\x00" in raw or b"\r\n" in raw:
            raise ValueError(f"NUL or CRLF found: {relative}")
        text = raw.decode("utf-8")
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                raise ValueError(f"Potential credential found: {relative}")
        if path.suffix == ".py":
            compile(text, str(path), "exec")
        hashes[relative] = sha256(raw)
    skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    if not skill_text.startswith("---\n"):
        raise ValueError("Missing YAML frontmatter")
    frontmatter = skill_text.split("---", 2)[1]
    keys = [line.split(":", 1)[0] for line in frontmatter.splitlines()
            if line and not line.startswith((" ", "\t"))]
    if keys != ["name", "description"] or "name: latex-build-evidence" not in frontmatter:
        raise ValueError("Frontmatter must contain only the correct name and description")
    for reference in ("scripts/latex_audit.py", "references/method.md", "references/minimal-example.md"):
        if reference not in skill_text:
            raise ValueError(f"SKILL.md does not reference required resource: {reference}")
    forbidden = ("result.json\"", "output_contract\":", "hidden test", "whiteboard answer")
    for name in names:
        text = (SKILL / name).read_text(encoding="utf-8")
        if name != "SKILL.md" and any(marker in text.lower() for marker in forbidden):
            raise ValueError(f"Potential prepared-answer or hidden-test marker: {name}")
    if "GITHUB_URL.txt" in names:
        lines = (SKILL / "GITHUB_URL.txt").read_text(encoding="utf-8").splitlines()
        if not lines or not re.fullmatch(r"https://github\.com/[^\s]+", lines[0]):
            raise ValueError("GITHUB_URL.txt first line must be a public GitHub HTTPS path")
        if len(lines) > 2 or (len(lines) == 2 and lines[1] not in names):
            raise ValueError("GITHUB_URL.txt second line must name a bundled relative file")
    return names, hashes


def build(version: str, require_github: bool) -> dict:
    if not re.fullmatch(r"v[0-9]+\.[0-9]+[a-z0-9.-]*", version):
        raise ValueError("Invalid version label")
    names, hashes = validate_sources(require_github)
    destination = ROOT / "dist" / version
    if destination.exists():
        raise ValueError(f"Refusing to overwrite existing frozen build: {destination}")
    submission = destination / "submission"
    submission.mkdir(parents=True)
    for relative in names:
        target = submission / PurePosixPath(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SKILL / PurePosixPath(relative), target)
    archive = destination / "latex-build-evidence-resources.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for relative in names:
            info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, (SKILL / PurePosixPath(relative)).read_bytes())
    with zipfile.ZipFile(archive) as bundle:
        if bundle.testzip() is not None:
            raise ValueError("ZIP CRC validation failed")
        if bundle.namelist() != names:
            raise ValueError("ZIP file list differs from allowlist")
        for relative in names:
            if sha256(bundle.read(relative)) != hashes[relative]:
                raise ValueError(f"ZIP hash mismatch: {relative}")
    report = {
        "version": version,
        "files": names,
        "file_count": len(names),
        "total_source_bytes": sum((SKILL / PurePosixPath(name)).stat().st_size for name in names),
        "file_sha256": hashes,
        "resource_zip_sha256": sha256(archive.read_bytes()),
        "github_required": require_github,
        "validation": "local_allowlist_and_crc_passed",
    }
    (destination / "build-manifest.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="v1.0")
    parser.add_argument("--require-github", action="store_true")
    args = parser.parse_args()
    try:
        report = build(args.version, args.require_github)
    except (OSError, ValueError, UnicodeError, SyntaxError, zipfile.BadZipFile) as exc:
        print(f"build_submission: {exc}")
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

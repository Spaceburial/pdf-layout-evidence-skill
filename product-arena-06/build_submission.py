#!/usr/bin/env python3
"""Build the formal Skill ZIP from an explicit, reviewed allowlist."""

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "work" / "literature-evidence-notes"
if not SKILL.is_dir():
    SKILL = ROOT / "literature-evidence-notes"
VERSION = "v3.0-contract-fidelity"
SHORT_VERSION = "v3.0"
OUTPUT = ROOT / "dist" / f"literature-evidence-notes-{SHORT_VERSION}.zip"
ALLOWLIST = (
    "SKILL.md",
    "GITHUB_URL.txt",
    "references/NOTE_CONTRACT.md",
    "scripts/paper_notes.py",
)
ALLOWED_SUFFIXES = {".md", ".txt", ".py"}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if SKILL.name != "literature-evidence-notes":
        raise RuntimeError("unexpected Skill directory name")
    records = []
    total = 0
    for relative in ALLOWLIST:
        path = SKILL / relative
        if not path.is_file() or path.is_symlink():
            raise RuntimeError(f"missing or linked resource: {relative}")
        data = path.read_bytes()
        if path.suffix not in ALLOWED_SUFFIXES:
            raise RuntimeError(f"disallowed suffix: {relative}")
        if len(data) > 500 * 1024:
            raise RuntimeError(f"resource exceeds 500KB: {relative}")
        text = data.decode("utf-8")
        if "\r" in text:
            raise RuntimeError(f"non-LF line ending: {relative}")
        total += len(data)
        records.append({"path": relative, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    if total > 2 * 1024 * 1024:
        raise RuntimeError("resources exceed 2MB")
    skill_text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    frontmatter = skill_text.split("---", 2)[1]
    keys = [line.split(":", 1)[0].strip() for line in frontmatter.splitlines() if line.strip()]
    if keys != ["name", "description"]:
        raise RuntimeError(f"frontmatter must contain only name/description: {keys}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for relative in ALLOWLIST:
            path = SKILL / relative
            info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes())
    with zipfile.ZipFile(OUTPUT) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP CRC validation failed")
        if tuple(archive.namelist()) != ALLOWLIST:
            raise RuntimeError("ZIP members differ from allowlist")
    manifest = {
        "version": VERSION,
        "zip": str(OUTPUT),
        "zip_sha256": sha256(OUTPUT),
        "files": records,
        "file_count": len(records),
        "total_bytes": total,
    }
    manifest_path = ROOT / "dist" / f"resource-manifest-{SHORT_VERSION}.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

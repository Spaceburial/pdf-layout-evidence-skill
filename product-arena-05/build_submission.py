#!/usr/bin/env python3
"""Build the formal Skill resource ZIP from an explicit allowlist."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

ALLOWLIST = ("SKILL.md", "scripts/audit.py", "references/guide.md")
ALLOWED_SUFFIXES = {".md", ".py", ".txt"}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--github-url", required=True)
    parser.add_argument("--version", default="v1.0")
    parser.add_argument("--submission-dir", default="submission")
    parser.add_argument("--profile", choices=("full", "compact"), default="full")
    args = parser.parse_args()
    if not re.fullmatch(r"v[0-9]+\.[0-9]+(?:[.-][A-Za-z0-9-]+)?", args.version):
        raise SystemExit("invalid version label")
    if Path(args.submission_dir).name != args.submission_dir:
        raise SystemExit("submission-dir must be a single directory name")
    if not re.fullmatch(r"https://github\.com/[^\s]+", args.github_url):
        raise SystemExit("GITHUB_URL must be a public HTTPS GitHub URL")

    root = Path(__file__).resolve().parent
    allowlist = ("SKILL.md",) if args.profile == "compact" else ALLOWLIST
    source = root / "methods-evidence-writing"
    submission = root / args.submission_dir
    dist = root / "dist"
    build = root / "build"
    directories = [submission, dist, build]
    if args.profile == "full":
        directories.extend([submission / "scripts", submission / "references"])
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)

    records = []
    for relative in allowlist:
        src = source / relative
        dst = submission / relative
        if not src.is_file() or src.is_symlink():
            raise SystemExit(f"missing or invalid source: {relative}")
        data = src.read_bytes()
        if b"\r\n" in data:
            raise SystemExit(f"CRLF is not allowed: {relative}")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SystemExit(f"non-UTF-8 source: {relative}: {exc}")
        if len(data) > 500 * 1024:
            raise SystemExit(f"file exceeds 500KB: {relative}")
        if re.search(rb"asp_[A-Za-z0-9]+|Authorization:\s*Bearer", data, re.I):
            raise SystemExit(f"credential-like content: {relative}")
        if dst.exists():
            raise SystemExit(f"refusing to overwrite existing submission file: {dst}")
        shutil.copyfile(src, dst)
        records.append({"path": relative, "bytes": len(data), "sha256": sha256(dst)})

    github_path = submission / "GITHUB_URL.txt"
    if github_path.exists():
        raise SystemExit("refusing to overwrite existing GITHUB_URL.txt")
    github_path.write_text(args.github_url + "\n", encoding="utf-8", newline="\n")
    records.append({
        "path": "GITHUB_URL.txt",
        "bytes": github_path.stat().st_size,
        "sha256": sha256(github_path),
    })

    files = [path for path in submission.rglob("*") if path.is_file()]
    if len(files) != len(allowlist) + 1 or len(files) > 50:
        raise SystemExit(f"unexpected formal file count: {len(files)}")
    if sum(path.stat().st_size for path in files) > 2 * 1024 * 1024:
        raise SystemExit("formal resources exceed 2MB")
    for path in files:
        if path.suffix not in ALLOWED_SUFFIXES or path.is_symlink():
            raise SystemExit(f"disallowed formal member: {path}")

    zip_path = dist / f"methods-evidence-writing-{args.version}.zip"
    if zip_path.exists():
        raise SystemExit(f"refusing to overwrite existing ZIP: {zip_path}")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for relative in (*allowlist, "GITHUB_URL.txt"):
            info = zipfile.ZipInfo(relative, date_time=(2026, 11, 30, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (submission / relative).read_bytes())
    with zipfile.ZipFile(zip_path) as archive:
        if archive.testzip() is not None:
            raise SystemExit("ZIP CRC validation failed")
        expected = set(allowlist) | {"GITHUB_URL.txt"}
        if set(archive.namelist()) != expected:
            raise SystemExit("ZIP member set mismatch")

    manifest = {
        "schema_version": "methods-skill-build/v1",
        "version": args.version,
        "profile": args.profile,
        "challenge_id": "product-arena-05-64faa4a2",
        "files": records,
        "file_count": len(records),
        "total_bytes": sum(item["bytes"] for item in records),
        "zip": str(zip_path),
        "zip_sha256": sha256(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "github_url": args.github_url,
    }
    manifest_path = build / f"resource-manifest-{args.version}.json"
    if manifest_path.exists():
        raise SystemExit(f"refusing to overwrite existing manifest: {manifest_path}")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8", newline="\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

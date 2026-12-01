import hashlib
import json
import re
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
SOURCE = BASE / "nanopublication-evidence"
SUBMISSION = BASE / "submission"
DIST = BASE / "dist"
ALLOWLIST = [
    "SKILL.md",
    "GITHUB_URL.txt",
    "scripts/nanopub_audit.py",
    "scripts/nanopub_prepare.py",
    "references/field-dictionary.md",
    "references/extraction-rules.md",
    "references/relation-vocabulary.json",
    "examples/synthetic_source.txt",
    "examples/synthetic_case.json",
    "examples/synthetic_result.json",
    "examples/minimal-call.md",
    "examples/benchmark_questions.json",
]
ALLOWED_SUFFIXES = {".md", ".json", ".txt", ".py"}
SECRET_PATTERNS = [
    re.compile(r"asp_[A-Za-z0-9_-]{8,}"),
    re.compile(r"Authorization\s*:\s*Bearer\s+\S+", re.IGNORECASE),
    re.compile(r"PLAYGROUND_TOKEN\s*=\s*\S+"),
    re.compile(r"C:\\Users\\"),
]


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def main():
    if len(ALLOWLIST) > 50:
        raise RuntimeError("Too many files")
    SUBMISSION.mkdir(parents=True, exist_ok=True)
    allowed_set = set(ALLOWLIST)
    unexpected = [
        str(path.relative_to(SUBMISSION)).replace("\\", "/")
        for path in SUBMISSION.rglob("*")
        if path.is_file() and str(path.relative_to(SUBMISSION)).replace("\\", "/") not in allowed_set
    ]
    if unexpected:
        raise RuntimeError("Unexpected files in dedicated submission directory: " + repr(unexpected))
    records = []
    total = 0
    for relative in ALLOWLIST:
        source = SOURCE / relative
        if source.is_symlink() or not source.is_file():
            raise RuntimeError("Missing or symbolic-link source: " + relative)
        data = source.read_bytes()
        if len(data) > 500_000:
            raise RuntimeError("File exceeds 500KB: " + relative)
        if source.suffix not in ALLOWED_SUFFIXES:
            raise RuntimeError("Disallowed suffix: " + relative)
        text = data.decode("utf-8")
        if "\r" in text:
            raise RuntimeError("CR/CRLF is not allowed; use LF: " + relative)
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                raise RuntimeError("Sensitive or private pattern in " + relative)
        if source.suffix == ".json":
            json.loads(text)
        if source.suffix == ".py":
            compile(text, str(source), "exec")
        total += len(data)
        write_atomic(SUBMISSION / relative, data)
        records.append({
            "path": relative,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        })
    if total > 2_000_000:
        raise RuntimeError("Submission exceeds 2MB")
    skill_text = (SUBMISSION / "SKILL.md").read_text(encoding="utf-8")
    frontmatter = skill_text.split("---", 2)[1]
    keys = [line.split(":", 1)[0] for line in frontmatter.splitlines() if line.strip()]
    if keys != ["name", "description"]:
        raise RuntimeError("Frontmatter must contain only name and description")
    github = (SUBMISSION / "GITHUB_URL.txt").read_text(encoding="utf-8").splitlines()
    if not github or not github[0].startswith("https://github.com/"):
        raise RuntimeError("Invalid GitHub URL")
    DIST.mkdir(parents=True, exist_ok=True)
    archive = DIST / "nanopublication-evidence-v1.zip"
    temporary = archive.with_name(archive.name + ".tmp")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for relative in ALLOWLIST:
            info = zipfile.ZipInfo(relative, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            bundle.writestr(info, (SUBMISSION / relative).read_bytes())
    with zipfile.ZipFile(temporary, "r") as bundle:
        if bundle.testzip() is not None:
            raise RuntimeError("ZIP CRC failure")
        if bundle.namelist() != ALLOWLIST:
            raise RuntimeError("ZIP allowlist mismatch")
    temporary.replace(archive)
    manifest = {
        "schema_version": "skill-build/v1",
        "file_count": len(records),
        "total_bytes": total,
        "files": records,
        "resource_zip": str(archive),
        "resource_zip_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "utf8_lf_only": True,
        "symlinks": False,
        "secret_scan_passed": True,
    }
    write_atomic(DIST / "build-manifest.json", (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({
        "submission": str(SUBMISSION),
        "resource_zip": str(archive),
        "resource_zip_sha256": manifest["resource_zip_sha256"],
        "files": len(records),
        "bytes": total,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

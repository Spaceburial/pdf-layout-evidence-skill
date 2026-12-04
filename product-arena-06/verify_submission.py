#!/usr/bin/env python3
"""Verify the formal ZIP and run its unpacked minimal example."""

import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SHORT_VERSION = "v3.0.1"
ARCHIVE = ROOT / "dist" / f"literature-evidence-notes-{SHORT_VERSION}.zip"
UNPACKED = ROOT / "dist" / f"unpacked-{SHORT_VERSION}"
RUN = ROOT / "dist" / f"unpacked-run-{SHORT_VERSION}"
EXPECTED = {"SKILL.md", "GITHUB_URL.txt", "references/NOTE_CONTRACT.md", "scripts/paper_notes.py"}


def main():
    if UNPACKED.exists() or RUN.exists():
        raise RuntimeError("validation output already exists; use a fresh versioned path")
    UNPACKED.mkdir(parents=True)
    RUN.mkdir(parents=True)
    with zipfile.ZipFile(ARCHIVE) as archive:
        names = set(archive.namelist())
        if names != EXPECTED or archive.testzip() is not None:
            raise RuntimeError("member or CRC mismatch")
        for info in archive.infolist():
            if info.is_dir() or ((info.external_attr >> 16) & 0o170000) == 0o120000:
                raise RuntimeError(f"invalid member type: {info.filename}")
            data = archive.read(info)
            text = data.decode("utf-8")
            if re.search(r"asp_[A-Za-z0-9]|Bearer\s+[A-Za-z0-9]|C:\\Users\\", text):
                raise RuntimeError(f"credential/private path pattern in {info.filename}")
        archive.extractall(UNPACKED)
    script = UNPACKED / "scripts" / "paper_notes.py"
    source = RUN / "synthetic.txt"
    case = RUN / "case.json"
    result = RUN / "result.json"
    source.write_bytes((ROOT / "fixtures" / "minimal-input.txt").read_bytes())
    case.write_bytes((ROOT / "fixtures" / "minimal-case.json").read_bytes())
    result.write_bytes((ROOT / "fixtures" / "minimal-result.json").read_bytes())
    commands = [
        [sys.executable, str(script), "index", "--input", str(source), "--output", str(RUN / "source_index.json"), "--source-id", "S1"],
        [sys.executable, str(script), "relink", "--case", str(case), "--result", str(result), "--output", str(result)],
        [sys.executable, str(script), "render", "--case", str(case), "--result", str(result), "--output", str(RUN / "notes.md")],
        [sys.executable, str(script), "audit", "--case", str(case), "--result", str(result), "--index", str(RUN / "source_index.json"), "--output", str(RUN / "audit.json")],
    ]
    executed = []
    for command in commands:
        completed = subprocess.run(command, cwd=Path.home(), capture_output=True, text=True, encoding="utf-8")
        executed.append({"command": command[2], "returncode": completed.returncode})
        if completed.returncode != 0:
            raise RuntimeError(f"unpacked command failed: {command[2]}: {completed.stderr}")
    audit = json.loads((RUN / "audit.json").read_text(encoding="utf-8"))
    if audit["status"] != "passed":
        raise RuntimeError("unpacked audit did not pass")
    report = {
        "archive": str(ARCHIVE),
        "archive_sha256": hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
        "members": sorted(EXPECTED),
        "unpacked_commands": executed,
        "audit_status": audit["status"],
        "audit_checks": audit["checks"],
        "secret_scan": "passed",
        "symlink_scan": "passed",
        "utf8_lf_scan": "passed by builder",
    }
    output = ROOT / "dist" / f"package-validation-{SHORT_VERSION}.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

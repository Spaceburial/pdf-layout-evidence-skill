#!/usr/bin/env python3
"""Local synthetic tests; these fixtures are not official cases or answers."""

import json
from pathlib import Path
import re
import subprocess
import sys
from contextlib import nullcontext

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "methods-evidence-writing"
AUDIT = SKILL / "scripts" / "audit.py"
CATEGORIES = (
    "steps",
    "experimental_setup",
    "parameters",
    "data",
    "controls",
    "reproducibility_limitations",
)


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def contract():
    return {
        "chapter_path": {"type": "string"},
        "evidence_path": {"type": "string"},
        "status": {"type": "string"},
        "sources": {"type": "array"},
        "uncertainty": {"type": "array"},
        "changes": {"type": "array"},
    }


def source(path, locator, quote):
    return {"path": path, "locator": locator, "quote": quote}


def fact(fid, category, name, value, src):
    return {
        "id": fid,
        "category": category,
        "name": name,
        "value": value,
        "unit": None,
        "scope": "synthetic toy experiment",
        "phase": "training",
        "source": src,
    }


def positive_facts():
    return [
        fact("s-pipeline", "steps", "pipeline", ["load", "shuffle", "train", "evaluate"],
             source("materials/config.json", "/pipeline", '"pipeline"')),
        fact("e-run", "experimental_setup", "epochs_and_seed", {"epochs": 10, "seed": 7},
             source("materials/config.json", "/training", '"epochs": 10')),
        fact("p-lr", "parameters", "learning_rate", 0.001,
             source("materials/config.json", "/training/learning_rate", '"learning_rate": 0.001')),
        fact("d-toy", "data", "dataset", {"name": "Toy-1", "version": "1.0", "train": 80, "test": 20},
             source("materials/config.json", "/dataset", '"name": "Toy-1"')),
        fact("c-baseline", "controls", "baseline", {"name": "ToyBaseline", "version": "0.2"},
             source("materials/config.json", "/baseline", '"name": "ToyBaseline"')),
        fact("r-command", "reproducibility_limitations", "command", "python train.py --config config.json --seed 7",
             source("materials/run.log", "line 1", "command=python train.py --config config.json --seed 7")),
        fact("r-limit", "reproducibility_limitations", "limitation", "Only Toy-1 was evaluated.",
             source("materials/notes.md", "line 1", "Only Toy-1 was evaluated; external datasets were not tested.")),
    ]


def coverage_for(facts):
    result = {}
    for category in CATEGORIES:
        ids = [item["id"] for item in facts if item["category"] == category]
        result[category] = {"state": "supported", "fact_ids": ids}
    return result


CHAPTER_QUOTES = {
    "s-pipeline": "流程依次为加载、打乱、训练和评估。",
    "e-run": "模型训练 10 个 epoch，随机种子为 7。",
    "p-lr": "学习率为 0.001。",
    "d-toy": "使用 Toy-1 v1.0，训练集和测试集分别包含 80 和 20 个样本。",
    "c-baseline": "对照为 ToyBaseline-0.2。",
    "r-command": "复现命令为 python train.py --config config.json --seed 7。",
    "r-limit": "仅评估 Toy-1，未测试外部数据集。",
}


def synthetic_chapter():
    return "# 合成方法示例\n\n" + "".join(CHAPTER_QUOTES.values()) + "\n"


def mappings_for(facts, conflict=False):
    mappings = []
    for item in facts:
        fid = item["id"]
        quote = CHAPTER_QUOTES.get(fid, "配置与日志中的学习率分别为 0.001 和 0.01。")
        if conflict and fid in {"p-lr", "p-lr-log"}:
            quote = "配置与日志中的学习率分别为 0.001 和 0.01。"
        mappings.append({
            "output": {"path": "methods.md", "locator": f"合成正文：{fid}", "quote": quote},
            "fact_ids": [fid],
        })
    return mappings


def result_for(case_id, status):
    return {
        "case_id": case_id,
        "chapter_path": "methods.md",
        "evidence_path": "evidence.json",
        "status": status,
        "artifacts": [
            {"path": "methods.md", "role": "editable_chapter"},
            {"path": "evidence.json", "role": "evidence_ledger"},
        ],
        "sources": [
            {"path": "materials/config.json", "locator": "multiple JSON pointers"},
            {"path": "materials/run.log", "locator": "line 1"},
            {"path": "materials/notes.md", "locator": "line 1"},
        ],
        "uncertainty": [],
        "changes": [{"action": "added", "target": "synthetic chapter", "evidence_ids": ["p-lr"]}],
    }


def make_positive(root):
    case_id = "synthetic-positive"
    input_root = root / "input"
    output = root / "output"
    config = {
        "pipeline": ["load", "shuffle", "train", "evaluate"],
        "training": {"learning_rate": 0.001, "epochs": 10, "seed": 7},
        "dataset": {"name": "Toy-1", "version": "1.0", "train_count": 80, "test_count": 20},
        "baseline": {"name": "ToyBaseline", "version": "0.2"},
    }
    write_json(input_root / "case.json", {"case_id": case_id, "output_contract": contract()})
    write_text(input_root / "task.md", "合成任务：依据材料撰写方法与实验章节。\n")
    write_json(input_root / "materials/config.json", config)
    write_text(input_root / "materials/run.log", "command=python train.py --config config.json --seed 7\n")
    write_text(input_root / "materials/notes.md", "Only Toy-1 was evaluated; external datasets were not tested.\n")
    facts = positive_facts()
    write_json(output / "evidence.json", {
        "case_id": case_id, "facts": facts, "coverage": coverage_for(facts),
        "mappings": mappings_for(facts),
    })
    write_json(output / "result.json", result_for(case_id, "success"))
    write_text(output / "methods.md", synthetic_chapter())
    return input_root, output


def make_missing(root):
    case_id = "synthetic-missing"
    input_root = root / "input"
    output = root / "output"
    write_json(input_root / "case.json", {"case_id": case_id, "output_contract": contract()})
    write_text(input_root / "task.md", "合成任务：材料缺失测试。\n")
    uncertainties = [
        {"id": f"u-{category}", "kind": "missing", "affects": category,
         "question": f"请提供 {category} 的实际材料。"}
        for category in CATEGORIES
    ]
    coverage = {
        category: {"state": "missing", "fact_ids": [], "uncertainty_ids": [f"u-{category}"]}
        for category in CATEGORIES
    }
    write_json(output / "evidence.json", {
        "case_id": case_id, "facts": [], "coverage": coverage, "mappings": [],
    })
    result = result_for(case_id, "partial")
    result["sources"] = []
    result["uncertainty"] = uncertainties
    result["changes"] = []
    write_json(output / "result.json", result)
    write_text(output / "methods.md", "[待作者确认：未提供科研材料，无法撰写实验事实。]\n")
    return input_root, output


def make_conflict(root):
    input_root, output = make_positive(root)
    case_id = "synthetic-conflict"
    case_path = input_root / "case.json"
    case = json.loads(case_path.read_text(encoding="utf-8"))
    case["case_id"] = case_id
    write_json(case_path, case)
    write_text(input_root / "materials/run.log",
               "command=python train.py --config config.json --seed 7\nlearning_rate=0.01\n")
    evidence_path = output / "evidence.json"
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    evidence["case_id"] = case_id
    extra = fact("p-lr-log", "parameters", "learning_rate", 0.01,
                 source("materials/run.log", "line 2", "learning_rate=0.01"))
    evidence["facts"].append(extra)
    evidence["coverage"]["parameters"] = {
        "state": "conflict", "fact_ids": ["p-lr", "p-lr-log"], "uncertainty_ids": ["u-lr"]
    }
    evidence["mappings"] = mappings_for(evidence["facts"], conflict=True)
    write_json(evidence_path, evidence)
    result = result_for(case_id, "partial")
    result["uncertainty"] = [{
        "id": "u-lr", "kind": "conflict", "affects": "parameters",
        "question": "配置为 0.001，而日志为 0.01；请确认本次运行实际学习率。",
    }]
    write_json(output / "result.json", result)
    conflict_chapter = synthetic_chapter().replace(
        "学习率为 0.001。",
        "[待作者确认：配置与日志中的学习率分别为 0.001 和 0.01。]",
    )
    write_text(output / "methods.md", conflict_chapter)
    return input_root, output


def run_audit(input_root, output, unrelated, extra=None):
    command = [
        sys.executable, str(AUDIT),
        "--case", str(input_root / "case.json"),
        "--result", str(output / "result.json"),
        "--evidence", str(output / "evidence.json"),
        "--input-root", str(input_root),
        "--output-root", str(output),
    ]
    if extra:
        command.extend(extra)
    return subprocess.run(command, cwd=unrelated, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, check=False).returncode


def expect(label, actual, expected, failures):
    if actual == expected:
        print(f"PASS {label}: exit={actual}")
    else:
        print(f"FAIL {label}: expected={expected}, actual={actual}")
        failures.append(label)


def validate_static(failures):
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        failures.append("frontmatter missing")
    else:
        keys = [line.split(":", 1)[0].strip() for line in match.group(1).splitlines() if line.strip()]
        if keys != ["name", "description"]:
            failures.append(f"frontmatter keys: {keys}")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", SKILL.name) or len(SKILL.name) >= 64:
        failures.append("invalid skill directory name")
    for relative in ("references/guide.md", "scripts/audit.py"):
        if not (SKILL / relative).is_file():
            failures.append(f"missing resource: {relative}")
    for path in SKILL.rglob("*"):
        if path.is_symlink():
            failures.append(f"symlink: {path}")
        if path.is_file():
            data = path.read_bytes()
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                failures.append(f"non-UTF-8: {path}")
            if b"\r\n" in data:
                failures.append(f"CRLF: {path}")
            if b"asp_" in data:
                failures.append(f"credential-like string: {path}")
    guide = (SKILL / "references" / "guide.md").read_text(encoding="utf-8")
    if "六类是要素维度" not in text or "仪器设置与校准" not in text:
        failures.append("domain-adaptive coverage rule missing")
    if "研究类型自适应" not in guide or "不得为了形式一致而编造" not in guide:
        failures.append("domain-adaptive guidance missing")
    if "简洁**复现清单**" not in text or "材料记录命令" not in text:
        failures.append("reproduction-checklist delivery rule missing")
    if "复现清单（合成示例）" not in guide or "不得称为本次已执行" not in guide:
        failures.append("reproduction-checklist example missing")
    print("PASS static structure, UTF-8/LF, resource and credential scan" if not failures else "STATIC CHECK COMPLETED")


def main():
    failures = []
    validate_static(failures)
    with nullcontext(str(ROOT / "tests" / "runtime")) as temp:
        base = Path(temp)
        unrelated = base / "unrelated"
        unrelated.mkdir(parents=True, exist_ok=True)
        positive = base / "positive"
        input_root, output = make_positive(positive)
        expect("representative positive task", run_audit(input_root, output, unrelated), 0, failures)

        missing = base / "missing"
        input_root, output = make_missing(missing)
        expect("missing materials remain partial", run_audit(input_root, output, unrelated), 0, failures)

        conflict = base / "conflict"
        input_root, output = make_conflict(conflict)
        expect("configuration conflict remains partial", run_audit(input_root, output, unrelated), 0, failures)

        result_path = output / "result.json"
        result = json.loads(result_path.read_text(encoding="utf-8"))
        result["status"] = "success"
        write_json(result_path, result)
        expect("conflict cannot claim success", run_audit(input_root, output, unrelated), 1, failures)

        positive_result = positive / "output" / "result.json"
        result = json.loads(positive_result.read_text(encoding="utf-8"))
        del result["chapter_path"]
        write_json(positive_result, result)
        expect("missing original contract field", run_audit(positive / "input", positive / "output", unrelated), 1, failures)

        make_positive(positive)
        evidence_path = positive / "output" / "evidence.json"
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        evidence["facts"][0]["source"]["path"] = "materials/absent.json"
        write_json(evidence_path, evidence)
        expect("missing evidence source", run_audit(positive / "input", positive / "output", unrelated), 1, failures)

        make_positive(positive)
        write_text(positive / "output" / "result.json", "{not-json}\n")
        expect("malformed result JSON", run_audit(positive / "input", positive / "output", unrelated), 2, failures)

        make_positive(positive)
        case_path = positive / "input" / "case.json"
        case = json.loads(case_path.read_text(encoding="utf-8"))
        case["output_contract"]["title"] = {"type": "string"}
        write_json(case_path, case)
        expect("business field named title is preserved", run_audit(positive / "input", positive / "output", unrelated), 1, failures)

        make_positive(positive)
        evidence_path = positive / "output" / "evidence.json"
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        evidence["mappings"][0]["output"]["quote"] = "不存在于最终稿件的旧句。"
        write_json(evidence_path, evidence)
        expect("stale final-output quote", run_audit(positive / "input", positive / "output", unrelated), 1, failures)

        make_conflict(conflict)
        evidence_path = conflict / "output" / "evidence.json"
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        evidence["coverage"]["parameters"]["uncertainty_ids"] = ["u-absent"]
        write_json(evidence_path, evidence)
        expect("unknown uncertainty reference", run_audit(conflict / "input", conflict / "output", unrelated), 1, failures)

        make_positive(positive)
        case = json.loads(case_path.read_text(encoding="utf-8"))
        case["output_contract"] = {"a": {"type": "string"}, "b": {"type": "string"}}
        write_json(case_path, case)
        result_path = positive / "output" / "result.json"
        result = json.loads(result_path.read_text(encoding="utf-8"))
        result["a"] = "present"
        write_json(result_path, result)
        expect(
            "explicit checks cannot silently omit contract fields",
            run_audit(positive / "input", positive / "output", unrelated, ["--contract-field", "a"]),
            1,
            failures,
        )

    print("NON-TRIGGER TRIAL: '请只润色摘要语言，不核对实验事实' should not trigger this Skill.")
    print(f"TOTAL: {12 - len(failures)}/12 checks passed" if not failures else f"FAILURES: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

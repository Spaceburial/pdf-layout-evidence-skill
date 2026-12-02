# 最小合成调用示例

以下数据完全为演示而构造，不对应正式案例、真实论文或平台答案。示例目标是把首次出现的旧编号 `[2,1]` 原子更新为 `[1, 2]`，同时保持文献身份不变。

## 输入 `/app/work/citation_workspace.json`

```json
{
  "schema_version": "citation-workspace/v1",
  "case_id": "synthetic-demo",
  "citation_mode": "numeric",
  "source_artifact": null,
  "numeric_style": {"sort": true, "collapse_ranges": false, "delimiter": ", "},
  "blocks": [
    {"block_id": "p1", "section": "1", "kind": "paragraph", "text": "合成论断甲[2,1]，合成论断乙[1]。", "parse_numeric_citations": true}
  ],
  "references": [
    {
      "reference_id": "demo-a", "canonical_id": "demo-a", "number": 1,
      "in_bibliography": true, "title": "Synthetic A", "authors": ["Example, A"],
      "year": "2024", "doi": "10.0000/synthetic-a",
      "origin": {"path": "synthetic-library.json", "locator": "record 1"},
      "verification": {"status": "unverified", "source": null, "checked_at": null, "record_locator": null, "field_comparisons": {}}
    },
    {
      "reference_id": "demo-b", "canonical_id": "demo-b", "number": 2,
      "in_bibliography": true, "title": "Synthetic B", "authors": ["Example, B"],
      "year": "2024", "doi": "10.0000/synthetic-b",
      "origin": {"path": "synthetic-library.json", "locator": "record 2"},
      "verification": {"status": "unverified", "source": null, "checked_at": null, "record_locator": null, "field_comparisons": {}}
    }
  ],
  "bibliography_entries": [
    {"reference_id": "demo-a", "number": 1, "formatted_text": "Example, A. Synthetic A. 2024."},
    {"reference_id": "demo-b", "number": 2, "formatted_text": "Example, B. Synthetic B. 2024."}
  ],
  "citation_links": []
}
```

## 调用与人工分类

```bash
python3 /skills/weekly-skill/scripts/citation_audit.py prepare \
  --input /app/work/citation_workspace.json \
  --output /app/work/prepared.json
```

`prepare` 生成的两个候选均为 `is_citation: null`。本示例中它们都被明确指定为真实引文，因此在 `prepared.json` 中逐一改为 `true`；若其中一个是数组或公式，应改为 `false`，不能用缺省值跳过。

```bash
python3 /skills/weekly-skill/scripts/citation_audit.py renumber \
  --input /app/work/prepared.json \
  --output /app/work/renumbered.json
```

## 示意输出

`renumbered.json` 中第一块文本应为：

```text
合成论断甲[1, 2]，合成论断乙[2]。
```

编号映射为 `demo-b: 2→1`、`demo-a: 1→2`，两个可见文献条目的编号也同步更新，可见顺序变为 `demo-b [1]`、`demo-a [2]`。`renumber` 会把 `source_artifact` 清空，防止后续误审计旧成品。

## 终稿闭环

实际任务还须把变更写回可编辑稿，重新提取文本和可见文献表，绑定新成品的真实 SHA-256，再次执行 `prepare`、候选分类并填写每个引用点的 `citation_links`。最后运行：

```bash
python3 /skills/weekly-skill/scripts/citation_audit.py audit \
  --input /app/work/final_workspace.json \
  --output /app/output/citation_audit.json --require-pass
python3 /skills/weekly-skill/scripts/result_contract.py \
  --case /input/case.json --result /app/output/result.json \
  --output-root /app/output --citation-audit /app/output/citation_audit.json \
  --report /app/work/result-check.json
```

由于本示例没有真实原文且题录标为 `unverified`，若不补充真实材料，审计不能合法达到 `pass`。这正是预期行为，而不是需要绕过的失败。

## 从实际文本文件开始的合成闭环

以下仍使用合成材料。设 `/app/work/source.md` 为：

```markdown
# 示例

合成论断甲[2,1]，合成论断乙[1]。

## 参考文献
[1] Example A. Synthetic A. 2024.
[2] Example B. Synthetic B. 2024.
```

设 `/app/work/library.ris` 含两条明确标注为合成的 RIS 记录。运行：

```bash
python3 /skills/weekly-skill/scripts/citation_io.py import \
  --case /input/case.json --manuscript /app/work/source.md \
  --library /app/work/library.ris \
  --output /app/work/citation_workspace.json --report /app/work/import-report.json
python3 /skills/weekly-skill/scripts/citation_audit.py prepare \
  --input /app/work/citation_workspace.json --output /app/work/prepared.json
```

分类两个真实引文候选后执行 `renumber`，再运行：

```bash
python3 /skills/weekly-skill/scripts/citation_io.py apply \
  --workspace /app/work/renumbered.json --output /app/output/revised.md \
  --report /app/work/apply-report.json --final-workspace /app/work/final_workspace.json
```

预期 `/app/output/revised.md` 正文为“合成论断甲[1, 2]，合成论断乙[2]”，可见文献表先列 Synthetic B `[1]`，再列 Synthetic A `[2]`。`apply-report.json` 应显示源哈希、源跨度、重新读取、正文和文献表匹配均为真；最终候选仍须重新分类，论断证据仍须来自实际提供的原文。

独立转换的最小合成调用为：

```bash
python3 /skills/weekly-skill/scripts/citation_io.py convert \
  --input /app/work/library.ris --from ris \
  --output /app/output/library.bib --to bibtex \
  --report /app/output/conversion_report.json --require-lossless
```

如果 RIS 含目标 BibTeX 未表示的字段，命令保留目标文件和报告并返回 2；不得把报告中的警告删除后声称无损。

# 数据格式、调用与维护说明

本文件定义 `literature-translation` 的可复用输入中间格式、输出约定和最小合成示例。所有示例均为合成内容，不是平台正式案例、白皮书或预生成答案。

## 依赖与路径

脚本仅使用 Python 3.9 或更高版本的标准库，无需安装第三方包。PDF 提取、渲染和 OCR 使用案例 `resources.yaml` 声明的工具；这些工具不是 Python 脚本的依赖。脚本路径相对于本 Skill 安装目录解析，输入和输出路径必须显式给出，因此可从任意工作目录调用。

## `segments.jsonl`

每行一个 JSON 对象，每行对应一个源文块，顺序与原文阅读顺序一致。字段如下：

| 字段 | 类型 | 约定 |
|---|---|---|
| `id` | string | 唯一、稳定的源段号，推荐 `P0001` 递增 |
| `kind` | string | `title`、`heading`、`paragraph`、`caption`、`table`、`equation`、`reference` 或 `other` |
| `locator` | object | 至少含 `pages`、`section`、`paragraph` 之一；`pages` 为整数数组，可表示跨页 |
| `source` | string | 完整原文，句边界标为 `[S1]`、`[S2]` |
| `translation` | string | 完整译文，句边界标为 `[T1]`、`[T2]`；未译时为空字符串 |
| `alignment` | object | 键为源句号，值为目标句号数组，如 `{"S1":["T1","T2"]}` |
| `status` | string | `translated`、`pending` 或 `untranslated` |
| `rationale` | string | 本段译法依据；已译段必填，简洁说明术语或关系处理 |
| `uncertainty` | string[] | 未解决的具体问题；无则为空数组 |
| `protected` | string[] | 可选，必须在原文和译文中逐字出现的公式、引用或复杂单位 token |
| `term_exceptions` | object[] | 可选，每项含 `source_term`、`reason` 和复核后的 `reviewed: true`，用于有依据的术语省略或缩写保留 |

`pending` 表示尚未处理，`untranslated` 表示已尝试但因原文残缺、图像模糊或语义无法确定而未译。两者都不能算作完成。跨页段只在清单出现一次，`locator.pages` 例如 `[2,3]`。

## `glossary.json`

```json
{
  "entries": [
    {
      "source_term": "phase separation",
      "target_term": "相分离",
      "aliases": [],
      "sense": "物理化学过程",
      "status": "locked",
      "source_ids": ["P0001"],
      "rationale": "依据标题语境确定，不用“相位分离”。"
    }
  ],
  "changes": [
    {
      "source_term": "condensate",
      "old_target": "冷凝物",
      "new_target": "凝聚体",
      "reason": "细胞生物学语境指生物分子凝聚体。",
      "updated_segment_ids": ["P0002"]
    }
  ]
}
```

`status` 可为 `locked` 或 `provisional`。后者表示仍需人工确认，因此最终结果不得标为完全成功。`aliases` 用于单复数、连字符变体或缩写。术语检查先识别源术语或任一名义上的 alias，再检查对应目标译名；确有语法省略、后文仅保留缩写等情形时，必须在该源段的 `term_exceptions` 中写明理由，并在语义复核后设置 `reviewed: true`。未复核例外会阻止 `success`。

## `result-base.json`

该文件保存案例特有结果及原始 `output_contract` 字段，并维护下述 `coverage` 与 `semantic_review`。`translation`、`glossary`、`sources` 是由实际输入派生的保留字段，脚本始终以段清单、术语表和 `--source` 重新生成，防止旧 base 与主稿不一致。缺少合同字段或字段类型不符会报错。

```json
{
  "case_id": "SYNTH-001",
  "coverage": {
    "scope": "合成示例的全部两段",
    "expected_segments": 2,
    "pages_in_scope": [1, 2],
    "excluded_blocks": [
      {"pages": [2], "text": "Repeated running header", "reason": "核实为重复页眉"}
    ],
    "reading_order_checked": true
  },
  "semantic_review": {
    "completed": true,
    "reviewed_segment_ids": ["P0001", "P0002"],
    "checks": ["terminology", "anaphora", "negation", "qualification", "causality", "cross_references"],
    "not_applicable": []
  }
}
```

`expected_segments` 等于源段清单行数。`pages_in_scope` 列出任务要求的页码；源段定位与 `excluded_blocks.pages` 的并集必须恰好覆盖这些页。空白页、重复页眉等排除项需给出真实理由，不能用排除块跳过难译正文。`reading_order_checked` 只有实际检查跨页、跨栏顺序后才设为 `true`。

`semantic_review.checks` 的固定覆盖键为 `terminology`、`anaphora`、`negation`、`qualification`、`causality`、`cross_references`；确实不存在的项目列入 `not_applicable`。`reviewed_segment_ids` 必须覆盖全部已译段。脚本检查这些记录的一致性，但不能替代实际阅读，也不能独立证明 Agent 未遗漏源文。

合同检查支持常见字段列表/字段映射和 JSON Schema 风格的 `type`、`properties`、`required`、`items`、`enum`、`const`；其他约束不视为已验证。遇到不兼容的合同结构应保留部分结果并按原合同手工生成最终文件，而不是静默忽略。

`--source` 必须指向真实存在且实际阅读的材料，可重复传入。脚本为其计算 SHA-256；页码、章节、段落和句级证据保留在各 `translation` 项中。

## 输出文件

- `bilingual.md`：可读主稿，依次列出术语表和每段原文、译文、定位、句级对应、译法依据及不确定性。
- `translation.json`：完整结构化译文、术语表、覆盖与语义复核记录、源文件摘要和变更记录。
- `audit.json`：逐条错误、警告和计数摘要，不包含虚构的基线提升值。
- `result.json`：原始合同字段、完整主结果、来源、状态、不确定性、变更记录及上述产物的相对路径。

脚本发现内容或合同错误时仍保存可供人工接管的结果，但以退出码 `2` 表示需要修正；输入缺失、JSON 无法解析或源文件不存在时以退出码 `1` 失败并输出可读错误。合法的部分翻译可正常生成，`status` 不会自动提升为 `success`。

## 最小合成调用示例

### 输入

`/input/case.json` 的合成片段：

```json
{
  "case_id": "SYNTH-001",
  "output_contract": {
    "type": "object",
    "properties": {
      "case_id": {"type": "string"},
      "translation": {"type": "array"},
      "glossary": {"type": "array"},
      "status": {"type": "string"},
      "sources": {"type": "array"},
      "uncertainty": {"type": "array"},
      "change_records": {"type": "array"}
    }
  }
}
```

`segments.jsonl` 的一行合成记录：

```json
{"id":"P0001","kind":"paragraph","locator":{"pages":[1],"section":"Results","paragraph":1},"source":"[S1] Phase separation occurs at 37 °C, but only when ATP is present [1].","translation":"[T1] 相分离在 37 °C 下发生，但仅在存在 ATP 时发生 [1]。","alignment":{"S1":["T1"]},"status":"translated","rationale":"相分离采用锁定译名；only 的限定作用域完整保留。","uncertainty":[],"protected":["[1]"]}
```

### 调用

将本 Skill 所在目录记为 `SKILL_DIR`，然后调用：

```bash
python3 "$SKILL_DIR/scripts/translation_audit.py" \
  --case /input/case.json \
  --segments /app/work/segments.jsonl \
  --glossary /app/work/glossary.json \
  --result-base /app/work/result-base.json \
  --source /input/environment/materials/example.pdf \
  --output-dir /app/output
```

### 示意输出

以下是格式示意，不是正式案例结果：`result.json` 的 `case_id` 为 `SYNTH-001`，`translation[0].id` 为 `P0001`，`translation[0].locator.pages` 为 `[1]`，`status` 只有在所有合同与质量检查通过时才为 `success`。`bilingual.md` 同时显示上述源句、译句及 `S1 → T1`，因此可从译文回到具体源段和源句。

## 限制与维护

文字层缺失、复杂多栏、图片公式和表格仍需渲染或 OCR 辅助；数字与 token 一致不代表语义必然正确。术语检查不能替代领域专家判断，多义词必须依靠语境分条。新增术语只修改实际案例的 `glossary.json`；改译时追加 `changes` 并回填所有受影响段。若修改字段结构，应同步更新本说明、脚本与测试，不得留下不同版本混用的格式。

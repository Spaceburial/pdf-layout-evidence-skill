# 数据格式、调用与维护说明（v2）

本文件定义 `literature-translation` 的可复用源块、增量翻译、复核与输出格式。所有示例均为合成内容，不是平台固定案例、白板或预生成答案。

## 依赖、路径与可靠性

两个脚本均只使用 Python 3.9 或更高版本的标准库。PDF 提取另需任务环境声明的 `pdftotext`；扫描件使用环境声明的 OCR。脚本使用显式绝对路径，可从任意工作目录调用。准备、合并、排除、应用和最终写出均使用同目录临时文件及 `os.replace`；`result.json` 最后写出。准备命令拒绝覆盖既有 `source-map.json` 或 `segments.jsonl`，续跑时必须复用已有工作目录。

## 1. 准备：`source-map.json` 与 `segments.jsonl`

```bash
python3 "$SKILL_DIR/scripts/translation_io.py" prepare \
  --case /input/case.json \
  --source /input/environment/materials/example.pdf \
  --pages 1-3 \
  --output-dir /app/work
```

`--pages` 仅在任务实际限定页码时使用，可省略；`--source` 可重复。每个文档分配 `document_id=D001…`，每个不可变提取块分配 `source_block_id=D001-B0001…`。源块包含：

| 字段 | 含义 |
|---|---|
| `id`、`document_id`、`order_index` | 稳定源块标识、文档和提取顺序 |
| `pages`、`in_scope` | 来源页码与是否在任务范围 |
| `raw_text`、`text` | 原始提取块与清洗文本 |
| `text_sha256` | 规范化清洗文本的 SHA-256 |
| `clean_operations` | 换行、ligature、行尾词内连字符等实际清洗记录 |

`documents` 保存实际来源路径、来源 SHA-256、原始提取文本路径及其哈希。默认 `pdftotext` 的阅读顺序仍需版面核对；源块闭环只证明提取文本均被分配，不证明视觉提取无遗漏。

每个初始段包含：

| 字段 | 约定 |
|---|---|
| `id` | 稳定段号 `P0001…`；合并或排除后允许编号有空缺 |
| `kind` | `title`、`heading`、`paragraph`、`caption`、`table`、`equation`、`reference`、`other` |
| `document_id`、`source_block_ids` | 段所对应的文档和全部源块；跨页段按阅读顺序列多个块 |
| `locator` | 非空定位；`pages` 必须等于源块页码并集 |
| `source` | 完整清洗源文，句边界为连续 `[S1]`、`[S2]`，每句非空 |
| `translation` | 完整译文，连续 `[T1]`、`[T2]`；未译时为空 |
| `alignment` | `{"S1":["T1","T2"]}`；允许一对多、多对一和重排 |
| `status` | `translated`、`draft`、`pending`、`untranslated` |
| `rationale` | 正式译文必填的一句实际译法依据 |
| `uncertainty` | 非空字符串数组；无未解决项时为 `[]` |
| `protected` | 可选特殊 token；源文与译文出现次数必须一致 |
| `term_senses` | 可选多义词消歧，如 `{"bank":"river"}` |
| `term_exceptions` | 可选术语例外，含 `source_term`、`reason`、`occurrences`、`reviewed` |
| `order_exceptions` | 可选数字或单位重排例外，按 `numbers`、`units` 分键，各含 `reason`、`reviewed:true` |

`draft` 表示可编辑但尚未核验的译文；不会作为正式译文展示或计入完成数。`pending` 是尚未处理，`untranslated` 是实际尝试后仍无法可靠翻译；二者均需具体原因。

### 版面修正

```bash
python3 "$SKILL_DIR/scripts/translation_io.py" merge \
  --segments /app/work/segments.jsonl --result-base /app/work/result-base.json \
  --segment-id P0003 --segment-id P0004

python3 "$SKILL_DIR/scripts/translation_io.py" exclude \
  --segments /app/work/segments.jsonl --source-map /app/work/source-map.json \
  --result-base /app/work/result-base.json --source-block-id D001-B0002 \
  --exclusion-type repeated_header_footer --reason "多页完全相同的运行页眉" --verified
```

`merge` 只处理 `pending` 段，按给定顺序合并源块和源句，保留第一个段号。`exclude` 只处理未翻译的单块段；任务内排除必须含匹配原文哈希、真实理由、类型和实际核实标记。`repeated_header_footer` 与 `duplicate` 还需存在至少两个同哈希源块。这些操作均使相关复核失效。

## 2. 增量译文：`batch-NNN.json`

输入可以是非空数组，或 `{"items":[...]}`。每项必须含稳定 `id`；正式译文还需 `translation` 和简洁 `rationale`。一一对应时省略 `alignment`，工具自动生成；非一一对应必须显式提供。

```json
{
  "items": [
    {
      "id": "P0001",
      "translation": "[T1] 相分离在 37 °C 下发生，但仅在存在 ATP 时发生 [1]。",
      "rationale": "相分离采用锁定译名；only 的限定作用域完整保留。",
      "uncertainty": [],
      "protected": ["[1]"]
    }
  ]
}
```

应用命令：

```bash
python3 "$SKILL_DIR/scripts/translation_io.py" apply \
  --segments /app/work/segments.jsonl \
  --batch /app/work/batch-001.json \
  --result-base /app/work/result-base.json
```

整批验证通过后才原子替换段清单。未知或重复段号、空正式译文、非连续句号、缺少非一一对应映射、空未完成原因均拒绝写入。不得通过批次修改源文或源块分配。

## 3. 术语表：`glossary.json`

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
      "rationale": "依据标题语境确定，不用‘相位分离’。"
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

`status` 为 `locked` 或 `provisional`；后者是未解决项。`sense` 必填，`source_ids` 列出该义项的实际证据段。审计按段内义项和出现次数检查，不因另一种同形义项或一次正确出现而误判通过。术语例外可用 `occurrences` 表示合理省略次数；未复核例外仍阻止 `success`。改译必须回填全部受影响段。

## 4. 结果基座与内容哈希复核

`result-base.json` 保存 `case_id`、原始 `output_contract` 的案例特有字段、`coverage` 与 `semantic_review`。`translation`、`glossary`、`sources` 由实际工作文件派生，旧 base 不得覆盖它们。

```json
{
  "case_id": "SYNTH-001",
  "coverage": {
    "scope": "合成示例的全部源块",
    "expected_segments": 2,
    "pages_in_scope": [1],
    "excluded_blocks": [],
    "reading_order_checked": true
  },
  "semantic_review": {
    "completed": true,
    "reviewed_segment_ids": ["P0001", "P0002"],
    "reviewed_segment_hashes": {"P0001": "由 review 命令计算", "P0002": "由 review 命令计算"},
    "checks": ["completeness", "terminology", "anaphora", "negation", "qualification", "causality", "comparison", "modality", "cross_references", "number_object_relation"],
    "not_applicable": []
  }
}
```

实际文件中的哈希必须是 64 位当前内容哈希，上述中文仅为字段示意。不要手工编造哈希；实际阅读源文和译文后运行：

```bash
python3 "$SKILL_DIR/scripts/translation_io.py" review \
  --segments /app/work/segments.jsonl --glossary /app/work/glossary.json \
  --result-base /app/work/result-base.json \
  --segment-id P0001 --segment-id P0002 \
  --checks completeness terminology anaphora negation qualification causality comparison modality cross_references number_object_relation \
  --complete
```

`--complete` 要求每个正式译文段都有当前哈希。`checks` 与 `not_applicable` 不得重叠，未知段号、重复段号、缺失或过期哈希均报错。早期部分结果允许 `completed:false`，但最终仍为 `partial`。

## 5. 最终审计与输出

```bash
python3 "$SKILL_DIR/scripts/translation_audit.py" \
  --case /input/case.json \
  --segments /app/work/segments.jsonl \
  --glossary /app/work/glossary.json \
  --result-base /app/work/result-base.json \
  --source-map /app/work/source-map.json \
  --source /input/environment/materials/example.pdf \
  --output-dir /app/output
```

输出如下：

- `bilingual.md`：来源、术语状态、段定位、整段原文/正式译文、逐句相邻对照、每段译法依据和具体未完成原因。
- `translation.json`：完整结构化译文、术语表、覆盖与复核记录、来源摘要和变更记录。
- `audit.json`：逐项错误、警告、计数、输入清单和 `generation_id`。
- `result.json`：原始合同全部字段、完整主结果、来源、状态、不确定性、变更记录、产物路径、输入清单和核验摘要。

确定性检查包括：源块完整分配与排除证据、源文规范化一致性、文档与页码对应、段号和定位、连续非空句号与对齐、数字及顺序、常见数值单位、Unicode 正负号和上下标、LaTeX 数学环境、数值与 LaTeX 引用、受保护 token 次数、术语义项和次数、复核哈希、合同类型及常见约束。`$ref`、`allOf`、`anyOf` 等未支持约束会明确报错，不能据此宣称完全验证。

脚本发现内容或合同错误时保存可接管结果并返回 `2`；输入、JSON 或来源不可读时返回 `1`，并尽可能写最小 `result.json` 与 `audit.json`。合法部分结果可返回 `0`，但状态仍为 `partial`；退出码只表示工具执行与审计结果，不等于翻译完成度。

## 6. 最小合成端到端示例

合成 `case.json`：

```json
{"case_id":"SYNTH-001","output_contract":{"type":"object","properties":{"case_id":{"type":"string"},"translation":{"type":"array"},"glossary":{"type":"array"},"status":{"type":"string"},"sources":{"type":"array"},"uncertainty":{"type":"array"},"change_records":{"type":"array"}}}}
```

合成 `paper.txt`：

```text
Results

Phase separation occurs at 37 °C. ATP is present [1].
```

依次运行 `prepare`，将两个段的译文写入批次，建立 `phase separation → 相分离` 的合成术语条目，运行 `apply` 和实际复核后的 `review --complete`，最后运行审计。示意结果是两个正式译文段、两个已分配源块、三个源句和三个译句；只有全部检查通过才为 `success`。该示例不包含任何正式案例内容。

## 7. 限制与维护

默认 PDF 提取可能错序复杂多栏、表格、脚注和图片公式，必须借助版面或页面渲染核对。断词和句边界规则是保守启发式，不应删除科学符号；无法可靠拆句时可保留较大单元并记录复核。数字与 token 一致不代表语义正确，语义复核记录也不能替代实际阅读。新增字段时须同步更新 `SKILL.md`、本说明、两个脚本与合成测试，禁止混用 v1/v2 格式。

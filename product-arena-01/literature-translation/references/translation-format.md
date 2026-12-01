# 数据格式、调用与维护说明（v3）

本文件定义 `literature-translation` 的可复用源块、增量翻译、复核与输出格式。所有示例均为合成内容，不是平台固定案例、白板或预生成答案。

## 依赖、路径与可靠性

三个脚本均只使用 Python 3.9 或更高版本的标准库。PDF 提取另需任务环境声明的 `pdftotext`；扫描件使用环境声明的 OCR。脚本使用显式绝对路径，可从任意工作目录调用。准备、合并、排除、应用和最终写出均使用同目录临时文件及 `os.replace`；`result.json` 最后写出。准备命令拒绝覆盖既有 `source-map.json` 或 `segments.jsonl`，续跑时必须复用已有工作目录。`compare_runs.py` 仅用于离线真实双运行比较，不进入正式翻译流程。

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
| `clean_operations` | 换行、ligature、行尾连字符保留等实际清洗记录；不得未经核实猜删词内连字符 |

`page_ledger` 逐页记录 `document_id`、`page`、`blocks`、`characters`、`status`。任务内 `no_text_layer` 页在 `coverage.page_reviews` 中保持未解决，直至有渲染/OCR 证据。高置信表格行保留换行；参考文献段从 `References`/`Bibliography` 标题起按整项处理。

`documents` 保存实际来源路径、来源 SHA-256、原始提取文本路径及其哈希。默认 `pdftotext` 的阅读顺序仍需版面核对；源块闭环只证明提取文本均被分配，不证明视觉提取无遗漏。

每个初始段包含：

| 字段 | 约定 |
|---|---|
| `id` | 稳定段号 `P0001…`；合并或排除后允许编号有空缺 |
| `kind` | `title`、`heading`、`paragraph`、`caption`、`table`、`equation`、`reference`、`other` |
| `document_id`、`source_block_ids` | 段所对应的文档和全部源块；跨页段按阅读顺序列多个块 |
| `locator` | 非空定位；`pages` 必须等于源块页码并集 |
| `source` | 完整清洗源文，内部句边界为连续 `[S1]`、`[S2]`，每句非空；原文自身的 `[S1]` 等补充引文写成 `\[S1]` 以消除歧义 |
| `translation` | 完整译文，连续 `[T1]`、`[T2]`；未译时为空 |
| `alignment` | `{"S1":["T1","T2"]}`；允许一对多、多对一和重排 |
| `status` | `translated`、`draft`、`pending`、`untranslated` |
| `rationale` | 正式译文必填的一句实际译法依据 |
| `uncertainty` | 非空字符串数组；无未解决项时为 `[]` |
| `protected` | 可选特殊 token；源文与译文出现次数必须一致 |
| `term_senses` | 可选多义词消歧，如 `{"bank":"river"}` |
| `term_exceptions` | 可选术语例外，含 `source_term`、`reason`、`occurrences`、`reviewed` |
| `order_exceptions` | 可选数字或单位重排例外，按 `numbers`、`units` 分键，各含 `reason`、`reviewed:true` |
| `boundary_operations` | 合并段的逐边界记录：`left_block_id`、`right_block_id`、`action`、`verified`；审计按此重放派生源文 |

`draft` 表示可编辑但尚未核验的译文；不会作为正式译文展示或计入完成数。`pending` 是尚未处理，`untranslated` 是实际尝试后仍无法可靠翻译；二者均需具体原因。

### 版面修正

```bash
python3 "$SKILL_DIR/scripts/translation_io.py" merge \
  --segments /app/work/segments.jsonl --result-base /app/work/result-base.json \
  --segment-id P0003 --segment-id P0004 --boundary-action dehyphenate --verified

python3 "$SKILL_DIR/scripts/translation_io.py" exclude \
  --segments /app/work/segments.jsonl --source-map /app/work/source-map.json \
  --result-base /app/work/result-base.json --source-block-id D001-B0002 \
  --exclusion-type repeated_header_footer --reason "多页完全相同的运行页眉" --verified
```

`merge` 只处理 `pending` 段，按给定顺序合并源块和源句，保留第一个段号。每个边界依次对应一个 `--boundary-action`：默认 `space` 保持独立句；`keep-hyphen` 保留真实复合词连字符并去掉换行空格；`dehyphenate` 仅在左端为 ASCII 字母加连字符、右端为小写字母时删除词内断字符。后两者必须经实际版面/词汇核实并附 `--verified`。`exclude` 只处理未翻译的单块段；任务内排除必须含匹配原文哈希、真实理由、类型和实际核实标记。`repeated_header_footer` 与 `duplicate` 还需存在至少两个同哈希源块。零文字页使用无 `source_block_id` 的页面级排除和 `page_reviews`，不能伪造块号。这些操作均使相关复核失效。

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
    "page_reviews": [],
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

`--complete` 要求每个正式译文段都有当前哈希。复核哈希只绑定该段实际出现的术语及其变更，新增无关段术语不会使全篇过期；修改相关译名、义项、别名或证据段仍会使旧哈希失效。`checks` 与 `not_applicable` 不得重叠，未知段号、重复段号、缺失或过期哈希均报错。早期部分结果允许 `completed:false`，但最终仍为 `partial`。

零文字页的 `page_reviews` 项包含 `document_id`、`page`、`resolved`、`reason`；解决后另含 `resolution`（`blank_page`、`visual_content_accounted`、`ocr_text_added`）和非空 `evidence`。对应页面排除项改为 `blank_page` 或 `visual_only_page` 且 `verified:true`。OCR 文本必须另行进入源块和翻译，单纯改状态不算补全。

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

确定性检查包括：源块完整分配与排除证据、边界操作重放、源文规范化一致性、文档与页码对应、零文字页核验、段号和定位、连续非空句号与对齐、数字及顺序、常见数值单位、Unicode 正负号和上下标、LaTeX 数学环境、数值/转义补充/LaTeX 引用、受保护 token 次数、术语义项和次数、复核哈希、合同类型及常见约束。`$ref`、`allOf`、`anyOf` 等未支持约束会明确报错，不能据此宣称完全验证。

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

## 7. 离线增益验证

`compare_runs.py` 比较两个真实 `result.json`：只有 `case_id` 和全部来源 SHA-256 相同才设置 `fair_input_match=true`，输出覆盖、完成、错误、警告、耗时和请求数差值；缺失指标始终为 `null`。它不计算语义准确率，也不把基础输出当标准答案。完整公平对照、盲评评分表、合成题集口径和公开项目参考见 `evaluation-protocol.md`。

## 8. 限制与维护

默认 PDF 提取可能错序复杂多栏、表格、脚注和图片公式，必须借助版面或页面渲染核对。断词和句边界规则是保守启发式：行尾连字符默认保留，只有明确边界记录才可重放修复；无法可靠拆句时可保留较大单元并记录复核。数字与 token 一致不代表语义正确，语义复核记录也不能替代实际阅读。新增字段时须同步更新 `SKILL.md`、本说明、三个脚本与合成测试，禁止混用 v1/v2/v3 格式。

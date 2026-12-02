# 结构化笔记合同与核心优先示例

本文件定义默认接口；`/input/task.md` 与 `case.json` 的原始要求始终优先。示例均为**合成材料与示意输出**，不是平台正式案例、真实论文结论或 Benchmark 结果。

## 1. 顶层字段与冲突回退

`result.json` 顶层保留原始 `case_id` 和全部 `output_contract` 字段。无类型冲突时补充：

| 字段 | 类型 | 核心/扩展与含义 |
|---|---|---|
| `paper_card` | object | 核心；元数据、研究问题、数据/材料、方法条件、发现、结论与限制 |
| `section_notes` | array | 核心；全部识别章节的清单与摘要，保留原标题和顺序 |
| `knowledge_points` | array | 扩展；任务需要知识点库或有余量时填写，无扩展时为 `[]` |
| `notes_markdown` | string | 核心；主笔记路径，推荐 `notes.md` |
| `source_index` | string/null | 使用页块工具时为路径，否则为 `null` |
| `sources` | array | 核心；来源定位、摘录及由 `relink` 派生的论断回链 |
| `status` | string | `success`、`partial`、`not_determinable`、`refused` 或 `failed` |
| `status_reason` | string | 完成范围；非成功状态说明具体原因和人工接管位置 |
| `uncertainties` | array | 缺报、冲突、未解决章节和语义不确定项 |
| `change_records` | array | 只记录影响解释的回退、失败、修正与未解决变更；无则 `[]` |

若原合同声明或顶层实际值与上述默认字段不兼容，原字段保持不变，将全部扩展字段放入 `structured_notes` 对象；若该名称也是原合同字段，依次使用 `_structured_notes`、`__structured_notes`，直至名称不冲突。`case_id` 和原始合同字段始终留在顶层。回链、渲染和审计共用同一根节点选择规则。

## 2. 核心论文卡片与 NoteItem

`paper_card.metadata` 为对象，可含 `title`、`authors`、`year`、`venue`、`doi`、`study_type`。未知值不得根据常识补齐。

核心科学字段为 `research_question`、`data_and_materials`、`methods_and_conditions`、`main_findings`、`conclusions`、`author_limitations`，均使用 NoteItem 数组。`research_gap`、`inferred_limitations`、`reproducibility` 是有实际内容或任务要求时才添加的扩展字段。`success` 要求六类核心字段非空；未报告内容用明确的 NoteItem 和 uncertainty 表达，而不是编造内容。

```json
{"id":"Q1","text":"论文明确陈述的研究问题","status":"reported","anchors":["S1#p0001-b002"]}
```

NoteItem 的 `status` 为 `reported`、`inferred`、`not_reported` 或 `uncertain`。`reported` 仅用于原文直接支持的内容；`inferred` 必须有证据并在文本中说明是推断。`not_reported` 和 `uncertain` 不要求来源锚点，但必须在 `uncertainties` 中以相同 `item_id` 记录原因和检查范围。`uncertainties` 每项使用 `item_id`、`reason`，并可加 `scope`、`handoff` 和 `anchors`。

## 3. 原文章节：轻量核心与详细扩展

每个章节必须包含 `section_id`、`title`、`order`、`coverage`。ID 和顺序不得重复；`parent_id` 与 `page_range` 能确定时添加，不知道页码时可为 `null`。

`coverage` 为 `summarized`、`task_excluded`、`not_relevant` 或 `unresolved`。后三者必须有 `exclusion_reason`；`unresolved` 还需同 ID 的 uncertainty，且不得标为 `success`。参考文献可标为 `not_relevant` 并说明不逐条总结。

默认总结章节使用轻量结构，不要求逐节 NoteItem：

```json
{"section_id":"SEC2","title":"2 Method","order":2,"coverage":"summarized","summary":"方法使用 12 个合成条目，每个条目计数一次。","anchors":["S1#p0001-b003"]}
```

`summary` 必须非空，`anchors` 必须至少引用一条来源。只有需要独立复用的重要论断才使用 `items` NoteItem 数组；`purpose`、`transition` 也可在实际有信息增量时添加。详细模式与轻量模式可以混用，但不要重复创作同一内容。

## 4. 可选知识点与来源闭环

任务明确要求知识点、术语库或跨论文复用时，`knowledge_points` 每项包含 `id`、`term`、`aliases`、`type`、`statement`、`conditions`、`anchors`、`tags`。`type` 为 `concept`、`method`、`condition`、`finding`、`conclusion`、`limitation` 或 `conflict`。`conditions` 记录对象、范围、参数和比较条件。知识点只收录有可核验来源的原子论断，不使用 `not_reported` 或 `uncertain`；此类内容保留为 NoteItem 并登记 uncertainty。**核心任务完成不要求知识点数组非空。**

`sources` 每项包含：

| 字段 | 要求 |
|---|---|
| `evidence_id` | 唯一稳定 ID，如 `E1`；无页块时供条目锚点引用 |
| `source_id` | 文献编号，如 `S1` |
| `block_id` | 如 `S1#p0001-b002`；无页块时为 `null` |
| `pdf_page` / `printed_page` | 物理 PDF 页/印刷页；未知为 `null`，二者不得混用 |
| `section_path` | 原章节路径数组；题名等前置材料允许 `[]`，但 `locator` 必须明确 |
| `locator` | 页码、段落、图、表、公式或面板定位 |
| `evidence_type` | `text` 或 `visual` |
| `quote` | 文本证据为对应页块内逐字短摘录；视觉证据可为 `null`，不得伪造 |
| `supports` | 由 `relink` 派生的 NoteItem、轻量章节或知识点 ID；最终来源应有非空回链 |

Agent 只手写条目的 `anchors`：有页块时引用 `block_id`，无页块时引用 `evidence_id`。随后运行 `relink` 生成 `sources.supports`，不要手工维护两个方向。视觉证据必须有正整数物理 `pdf_page` 和图/表/公式定位；没有页块索引时不要把页块形字符串当成已验证锚点，应直接使用 `evidence_id`。

## 5. 主笔记与渲染

默认先写核心 `notes.md`，再把同一内容映射到 JSON。核心主笔记包含论文卡片、原文章节、限制/冲突/未报告和带来源定位的台账；只有实际存在知识点或重要变更时才增加相应部分。手工笔记无需重复展示所有内部 ID，但关键论断后的块锚点或 `evidence_id` 必须可见，原章节标题必须保留。

若选择 JSON-first，可运行 `relink` 后使用 `render` 一次生成 `notes.md`。页块编号至少三位，超过 999 继续递增，例如 `b001`、`b1000`。`p0003` 是物理 PDF 第 3 页，不自动等于印刷页码；纯文本无分页时，`p0001` 只是文本片段，索引会明确警告。摘录匹配仅做 Unicode 兼容规范化与空白折叠，不做同义改写。

## 6. 可运行核心示例（合成）

`/app/work/synthetic.txt` 的精确内容为：

```text
Example Study

Abstract
This study asks whether a synthetic counter works. The study evaluates one fixed sample.

2 Method
The synthetic sample contains 12 items. We count each item once.

3 Results
The synthetic score was 1.5 units. We conclude the counter works for this sample. External validity was not tested.
```

`/input/case.json` 为：

```json
{"case_id":"synthetic-demo","output_contract":{"summary":"string"}}
```

调用方式如下；安装目录以实际加载路径为准：

```bash
python3 /skills/weekly-skill/scripts/paper_notes.py index \
  --input /app/work/synthetic.txt --output /app/output/source_index.json --source-id S1
# Agent 阅读任务和索引后写入下方 /app/output/result.json
python3 /skills/weekly-skill/scripts/paper_notes.py relink \
  --case /input/case.json --result /app/output/result.json --output /app/output/result.json
python3 /skills/weekly-skill/scripts/paper_notes.py render \
  --case /input/case.json --result /app/output/result.json --output /app/output/notes.md
python3 /skills/weekly-skill/scripts/paper_notes.py audit \
  --case /input/case.json --result /app/output/result.json \
  --index /app/output/source_index.json --output /app/output/audit.json
```

完整核心示意 `result.json`；该示例没有独立知识点，也不含扩展卡片字段：

```json
{
  "case_id":"synthetic-demo",
  "summary":"合成示例按原文章节整理研究问题、样本、计数方法、结果、结论与限制。",
  "paper_card":{
    "metadata":{"title":"Example Study"},
    "research_question":[{"id":"Q1","text":"研究合成计数器是否有效。","status":"reported","anchors":["S1#p0001-b002"]}],
    "data_and_materials":[{"id":"D1","text":"合成样本包含 12 个条目。","status":"reported","anchors":["S1#p0001-b003"]}],
    "methods_and_conditions":[{"id":"M1","text":"每个条目计数一次。","status":"reported","anchors":["S1#p0001-b003"]}],
    "main_findings":[{"id":"F1","text":"合成得分为 1.5 单位。","status":"reported","anchors":["S1#p0001-b004"]}],
    "conclusions":[{"id":"C1","text":"作者仅对该样本得出计数器有效的结论。","status":"reported","anchors":["S1#p0001-b004"]}],
    "author_limitations":[{"id":"L1","text":"作者明确说明未检验外部效度。","status":"reported","anchors":["S1#p0001-b004"]}]
  },
  "section_notes":[
    {"section_id":"SEC1","title":"Abstract","order":1,"coverage":"summarized","summary":"研究关注合成计数器是否有效，并评估一个固定样本。","anchors":["S1#p0001-b002"]},
    {"section_id":"SEC2","title":"2 Method","order":2,"coverage":"summarized","summary":"方法使用 12 个合成条目，每个条目计数一次。","anchors":["S1#p0001-b003"]},
    {"section_id":"SEC3","title":"3 Results","order":3,"coverage":"summarized","summary":"合成得分为 1.5 单位；作者得出样本内有效结论，同时指出未检验外部效度。","anchors":["S1#p0001-b004"]}
  ],
  "knowledge_points":[],
  "notes_markdown":"notes.md",
  "source_index":"source_index.json",
  "sources":[
    {"evidence_id":"E1","source_id":"S1","block_id":"S1#p0001-b002","pdf_page":null,"printed_page":null,"section_path":["Abstract"],"locator":"text segment 1, abstract","evidence_type":"text","quote":"This study asks whether a synthetic counter works.","supports":["Q1","SEC1"]},
    {"evidence_id":"E2","source_id":"S1","block_id":"S1#p0001-b003","pdf_page":null,"printed_page":null,"section_path":["2 Method"],"locator":"text segment 1, method block","evidence_type":"text","quote":"The synthetic sample contains 12 items.","supports":["D1","M1","SEC2"]},
    {"evidence_id":"E3","source_id":"S1","block_id":"S1#p0001-b004","pdf_page":null,"printed_page":null,"section_path":["3 Results"],"locator":"text segment 1, results block","evidence_type":"text","quote":"External validity was not tested.","supports":["F1","C1","L1","SEC3"]}
  ],
  "status":"success",
  "status_reason":"合成输入的三个章节和六类核心科学字段均已处理；独立知识点不属于本示例任务范围。",
  "uncertainties":[],
  "change_records":[]
}
```

该示例只证明核心接口可运行；正式论文仍需按实际范围深读，不能用合成示例的三节结构代替原文。

## 7. 公平验证与维护

自行比较基础 Agent 与本 Skill 时，固定论文集合、输入副本、解析工具及参数、模型与预算，分别保存原始输出和异常记录；比较章节覆盖、字段正确性、有效回链比例、人工返工项、耗时与失败率。文本相似度不等于正确率，语义质量需回读原文盲评。正式案例无需且不得自行重建白板或基线答案。

脚本仅依赖 Python 3 标准库；PDF 索引额外调用已安装的 Poppler `pdftotext`，默认超时 45 秒。工具不可用时使用 Agent 已有的 PDF/OCR 阅读路径。维护者应同时回归轻量核心与旧详细结构，并同步更新合同、脚本和示例。

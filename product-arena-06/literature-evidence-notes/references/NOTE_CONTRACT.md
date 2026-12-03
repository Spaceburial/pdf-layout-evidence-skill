# 结构化笔记合同与最小示例

本文件定义默认接口；`/input/task.md` 与 `case.json` 的原始要求始终优先。示例均为**合成材料与示意输出**，不是平台正式案例、真实论文结论或 Benchmark 结果。

## 1. 顶层字段与冲突回退

`result.json` 顶层保留原始 `case_id` 和全部 `output_contract` 字段。无类型冲突时补充：

| 字段 | 类型 | 含义与完成条件 |
|---|---|---|
| `paper_card` | object | 元数据、研究问题、缺口、数据/材料、方法条件、发现、结论、限制和复现资源 |
| `section_notes` | array | 全部识别章节的清单与笔记；保留原标题、层级、顺序及承接关系 |
| `knowledge_points` | array | 可检索的原子知识点；一个条目只表达一个主要论断 |
| `notes_markdown` | string | 默认主笔记完整 Markdown 正文；仅原合同明确要求路径时填路径 |
| `notes_path` | string | 独立主笔记文件路径，推荐 `notes.md`；由 `render` 与正文同步 |
| `source_index` | string/null | 页块索引路径；未生成时为 `null` 并记录回退 |
| `sources` | array | 来源定位、摘录及论断回链 |
| `status` | string | `success`、`partial`、`not_determinable`、`refused` 或 `failed` |
| `status_reason` | string | 完成范围；非成功状态说明具体原因和人工接管位置 |
| `uncertainties` | array | 缺报、冲突、未解决章节和语义不确定项 |
| `change_records` | array | 实际解析选择、回退、修正、审计和未解决变更 |

若原合同声明或顶层实际值与上述默认字段不兼容，原字段保持不变，将全部扩展字段放入 `structured_notes` 对象；若该名称也是原合同字段，依次使用 `_structured_notes`、`__structured_notes`，直至名称不冲突。`case_id` 和原始合同字段始终留在顶层。回链、渲染和审计共用同一根节点选择规则，不会仅因出现多余的 `structured_notes` 就忽略有效顶层内容。

**类型相同不等于语义相同。** 逐字段读取 `description`/`title` 和 `task.md`：`notes_markdown` 要求“Markdown 正文、内容、content”或语义不明确时，必须填完整正文；只有明确写“路径、文件位置、path、file name”时才填路径。独立 `notes_path` 始终用于文件定位。正文模式下 `notes_markdown` 必须与 `notes_path` 文件逐字一致，路径模式下两者必须指向同一路径。

## 2. 论文卡片与 NoteItem

`paper_card.metadata` 为对象，可含 `title`、`authors`、`year`、`venue`、`doi`、`study_type`。未知值不得根据常识补齐。以下科学字段均为 NoteItem 数组，即使部分完成也保留字段：

`research_question`、`research_gap`、`data_and_materials`、`methods_and_conditions`、`main_findings`、`conclusions`、`author_limitations`、`inferred_limitations`、`reproducibility`。

```json
{
  "id": "Q1",
  "text": "论文明确陈述的研究问题",
  "status": "reported",
  "anchors": ["S1#p0001-b002"]
}
```

NoteItem 的 `status` 为 `reported`、`inferred`、`not_reported` 或 `uncertain`。`reported` 仅用于原文直接支持的内容；`inferred` 必须有证据并在文本中说明是推断。`not_reported` 和 `uncertain` 不要求来源锚点，但必须在 `uncertainties` 中以相同 `item_id` 记录原因和检查范围。`uncertainties` 每项使用 `item_id`、`reason`，并可加 `scope`、`handoff` 和 `anchors`。

## 3. 原文章节清单

`section_notes` 每项包含：

- `section_id`、`title`、`parent_id`、`order`：稳定标识、原标题、父级与顺序；ID 和顺序不得重复，父级必须可解析；
- `page_range`：物理 PDF 页范围，不知道则为 `null`；
- `coverage`：`summarized`、`task_excluded`、`not_relevant` 或 `unresolved`；
- `purpose`、`items`、`transition`：总结章节的本节目的、NoteItem 数组和论证承接；
- `exclusion_reason`：排除或未解决的具体原因，后三类覆盖状态必填。

`success` 不得含 `unresolved` 章节；`unresolved` 章节必须有同 ID 的 uncertainty。`partial` 可以仅由明确范围缺口触发，不强制制造语义不确定性。参考文献可保留为 `not_relevant` 并说明不逐条总结，不能从章节清单中静默消失。

## 4. 知识点与来源闭环

`knowledge_points` 每项包含 `id`、`term`、`aliases`、`type`、`statement`、`conditions`、`anchors`、`tags`。`type` 为 `concept`、`method`、`condition`、`finding`、`conclusion`、`limitation` 或 `conflict`。术语与缩写保留原文；`conditions` 记录对象、范围、参数和比较条件。知识点只收录有可核验来源的原子论断，不使用 `not_reported` 或 `uncertain` 状态；若论断或条件尚不确定，保留为相应 NoteItem 并登记 uncertainty，待核实后再转为知识点。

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
| `quote` | 文本证据为对应页块内逐字短摘录；视觉证据可为 `null`，不得伪造；多论断共用时须覆盖其关键数值、条件与结论 |
| `supports` | 该来源支持的 NoteItem/知识点 ID 非空数组 |

每个 `reported`、`inferred` NoteItem 和每个知识点至少关联一条来源。条目的 `anchors` 引用来源 `block_id`，无页块时引用 `evidence_id`；来源的 `supports` 回指条目 ID，两个方向必须同时存在。一个来源可支持多个条目并不自动证明它足够支持这些论断，仍需语义复核。审计会警告条目数值未出现在关联文本摘录中的情况；此时应扩大为能覆盖论断的连续原文、缩小支持范围或记录换算，而不是只追求回链形式。

## 5. 主笔记与渲染

优先只生成结构化 JSON，再用 `relink` 按条目锚点确定性填充 `sources.supports`，最后运行 `render` 得到 `notes.md`。`render` 还会设置 `notes_path` 并按上述合同语义同步 `notes_markdown`；默认直接嵌入完整正文，避免模型再次手写。默认主笔记包含：论文卡片、原文章节与论证、知识点清单、限制/冲突/未报告、检索与复用、来源台账、运行与变更。章节标题、数量和内部要素随论文变化，模板中的小项均可省略；空卡片字段不渲染，不机械填空。

页块编号至少三位，超过 999 继续递增，例如 `b001`、`b1000`。`p0003` 是物理 PDF 第 3 页，不自动等于印刷页码；纯文本无分页时，`p0001` 只是文本片段，索引会明确警告。摘录匹配仅做 Unicode 兼容规范化与空白折叠，不做同义改写。

## 6. 完整最小调用示例（合成）

`/app/work/synthetic.txt` 的精确内容为：

```text
Example Study

2 Method
The synthetic sample contains 12 items.
```

`/input/case.json` 为：

```json
{"case_id":"synthetic-demo","output_contract":{"summary":"string"}}
```

调用方式如下；安装目录以实际加载路径为准：

```bash
python3 /skills/weekly-skill/scripts/paper_notes.py index \
  --input /app/work/synthetic.txt \
  --output /app/output/source_index.json --source-id S1
# Agent 阅读任务和索引后写入下方 /app/output/result.json
python3 /skills/weekly-skill/scripts/paper_notes.py relink \
  --case /input/case.json --result /app/output/result.json \
  --output /app/output/result.json
python3 /skills/weekly-skill/scripts/paper_notes.py render \
  --case /input/case.json --result /app/output/result.json \
  --output /app/output/notes.md
python3 /skills/weekly-skill/scripts/paper_notes.py audit \
  --case /input/case.json --result /app/output/result.json \
  --index /app/output/source_index.json --output /app/output/audit.json
```

完整示意 `result.json`：

```json
{
  "case_id": "synthetic-demo",
  "summary": "合成示例仅整理论文方法中的样本量。",
  "paper_card": {
    "metadata": {"title": "Example Study"},
    "research_question": [],
    "research_gap": [],
    "data_and_materials": [
      {"id":"D1","text":"合成样本包含 12 个条目。","status":"reported","anchors":["S1#p0001-b002"]}
    ],
    "methods_and_conditions": [],
    "main_findings": [],
    "conclusions": [],
    "author_limitations": [],
    "inferred_limitations": [],
    "reproducibility": []
  },
  "section_notes": [],
  "knowledge_points": [],
  "notes_markdown": "",
  "notes_path": "notes.md",
  "source_index": "source_index.json",
  "sources": [
    {
      "evidence_id": "E1",
      "source_id": "S1",
      "block_id": "S1#p0001-b002",
      "pdf_page": null,
      "printed_page": null,
      "section_path": ["2 Method"],
      "locator": "text segment 1, block 2",
      "evidence_type": "text",
      "quote": "The synthetic sample contains 12 items.",
      "supports": ["D1"]
    }
  ],
  "status": "partial",
  "status_reason": "合成输入只有方法片段；其余字段留空，未宣称完成整篇论文阅读。",
  "uncertainties": [],
  "change_records": [
    {"stage":"index","action":"indexed UTF-8 text","reason":"No PDF page information was supplied."}
  ]
}
```

该部分完成示例可通过结构审计；它只演示接口，不能作为正式任务应留空章节或知识点的依据。

## 7. 公平验证与维护

自行比较基础 Agent 与本 Skill 时，固定论文集合、输入副本、解析工具及参数、模型与预算，分别保存原始输出和异常记录；比较章节覆盖、字段正确性、有效回链比例、人工返工项、耗时与失败率。文本相似度不等于正确率，语义质量需回读原文盲评。正式案例无需且不得自行重建白板或基线答案。

脚本仅依赖 Python 3 标准库；PDF 索引额外调用已安装的 Poppler `pdftotext`，默认超时 45 秒。工具不可用时使用 Agent 已有的 PDF/OCR 阅读路径。维护者应通过合成夹具和合法公开论文回归测试修改，并同步更新合同、脚本和示例。

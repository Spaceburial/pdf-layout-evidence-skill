---
name: literature-evidence-notes
description: 将真实科研论文整理为原文章节对齐摘要、结构化论文卡片、原子知识点和可检索 Markdown 笔记，并为研究问题、方法条件、结果、结论与限制保留页块或图表证据锚点。适用于“精读论文并做结构化笔记”“按原章节总结”“整理论文卡片/知识点”“生成可核验、可复用文献笔记”等请求；不适用于脱离原文的一般问答、只做全文翻译、只润色已有笔记或没有科研材料的写作任务。
---

# 文献总结与证据化结构笔记

## 目标与交付

以实际论文和任务要求为唯一事实依据，同时交付：

- `/app/output/result.json`：原始 `case_id`、全部原始 `output_contract` 字段及结构化笔记；逐字段保留原合同语义，不能用同名字符串掩盖“正文”与“路径”的差异；
- `/app/output/notes.md`：可阅读、可检索、可继续加工的主笔记；
- `/app/output/source_index.json`：若使用页块工具，则保留可回查的索引；
- `/app/output/audit.json`：确定性审计结果，不代替语义复核。

先读 `references/NOTE_CONTRACT.md` 的字段字典、锚点格式和合成示例。正式案例只处理平台材料，不寻找白板、基础 Agent 答案或预生成结果。

## 1. 识别合同与真实材料

1. 完整读取 `/input/task.md`、`/input/case.json` 和实际存在的 `resources.yaml`；保留任务语言、范围、字段及类型。bundled 路径相对 `resources.yaml` 所在 `environment/` 目录解析。
2. 区分论文、补充材料、接口说明和工具配置；实际阅读论文，不依据文件名、领域标签或常识补写。多份论文分别使用 `S1`、`S2`，不跨文献混合证据。
3. 建立 `/app/work` 与 `/app/output`，尽早写入并原子更新诚实的部分结果；占位内容不得标为 `success`。
4. 检查缺失、加密、权限、扫描页、空白页、乱码、双栏错序及图表公式可读性。材料缺失、无法判断和运行失败分别记录；不能读取的部分给出页码和人工接管位置。

## 2. 建立可复核的阅读底稿

正式环境中本 Skill 通常位于 `/skills/weekly-skill`。若 `python3` 与 `pdftotext` 可用，对每个 PDF 建立独立索引：

```bash
python3 /skills/weekly-skill/scripts/paper_notes.py index \
  --input /实际路径/paper.pdf --output /app/work/S1.json --source-id S1
```

单论文将最终索引复制为 `/app/output/source_index.json`；多论文使用 `merge-index --inputs /app/work/S1.json /app/work/S2.json --output /app/output/source_index.json`。默认采用阅读顺序，只有明显错序时才用 `--layout` 重建并记录原因。索引调用默认 45 秒超时，可用 `--timeout` 调整。

文本抽取不等于视觉核验：抽查首页、章节起始页、关键结果页和异常页；必要时使用已有渲染/OCR 工具并记录页级缺口。工具不可用时直接用运行环境已有的 PDF 阅读路径继续主任务，采用“物理 PDF 页＋原章节＋段落/图表＋短摘录”的 `locator`，不要为安装依赖或修复辅助脚本耗尽预算。

## 3. 先还原论文自身结构，再总结

1. 扫描标题层级、摘要、正文、结论、限制声明及任务相关附录，按原顺序将全部识别章节写入 `section_notes`。保留原标题和编号；每节标记 `summarized`、`task_excluded`、`not_relevant` 或 `unresolved`，后三类必须有具体原因。参考文献可标为 `not_relevant`，不必逐条总结。
2. 每个总结章节记录本节目的、重要概念、方法/论证步骤、数据/证据、主要结果、作者结论及承接关系；无某要素时省略，不编造填充。任务未要求深读的章节也应保留在清单中并说明排除原因。
3. 按章节或若干页批次阅读，不为每个页块单独发起模型请求。长文优先任务相关章节，未读部分进入 `unresolved` 并使用 `partial`。当剩余预算不足以再做一次原文复核时，停止新增知识点，优先完成回链、渲染、审计和真实缺口修正；始终预留最终写入所需预算。
4. 区分作者报告、作者解释、笔记推断和外部知识；默认不使用外部知识。保留否定、适用范围、比较对象、因果/相关语义与不确定性。关键数值逐项核对样本量、数据划分、变量、参数、单位、基线和统计条件；公式记录符号、假设和作用；图表只记录可辨认信息。

## 4. 形成两层可复用笔记

先在 `result.json` 写入完整结构化结果，再自动回填来源回链并用确定性渲染生成主笔记，避免重复生成同一内容：

```bash
python3 /skills/weekly-skill/scripts/paper_notes.py relink \
  --case /input/case.json --result /app/output/result.json \
  --output /app/output/result.json
python3 /skills/weekly-skill/scripts/paper_notes.py render \
  --case /input/case.json --result /app/output/result.json \
  --output /app/output/notes.md
```

`render` 同时写入 `notes.md` 并同步 `result.json`：独立 `notes_path` 保存文件路径；`notes_markdown` 默认保存完整 Markdown 正文，只有原始合同明确描述为“路径/path”时才保存路径。正文模式下两者必须与文件逐字一致，不需要模型再次抄写全文。

原始 `output_contract` 的名称、实际值、类型和字段说明优先。无冲突时采用参考文件定义的 `paper_card`、`section_notes`、`knowledge_points`、`sources`、`notes_markdown`、`notes_path`、`status`、`status_reason`、`uncertainties` 和 `change_records`。类型相同不代表语义相同：若原字段要求 Markdown 内容，不得填 `notes.md` 代替正文。若原合同声明或实际值与上述默认字段不兼容，保留原字段不变，并将全部扩展字段放入 `structured_notes`；若该名称也是原合同字段，依次增加前导下划线直至不冲突。回链、渲染和审计共用这一解析规则。

论文卡片、章节笔记和知识点必须实际写入 JSON，不得只出现在最终回复。使用稳定 ID、术语原名、缩写、别名和标签支持检索；只合并意义与范围均相同的条目，冲突观点或不同条件下的结果分别保留。工具不可用时可手工按相同合同写 `notes.md`，并记录回退。

## 5. 证据与边界

- 页块锚点形如 `S1#p0003-b002`。每条 `sources` 记录同时给出唯一 `evidence_id`、物理 PDF 页、原章节路径、`locator`、`evidence_type` 和 `supports`。文本证据的 `quote` 必须从对应页块逐字复制；跨块论断使用多个来源，不拼接虚假引文。同一来源支持多个条目时，摘录必须覆盖这些条目共同依赖的数值、条件和结论；不能只摘限制句却支撑同段的发现。审计发现数值未出现在关联摘录时，应扩展为完整连续原文、缩小 `supports` 或记录单位换算，不能忽略。
- NoteItem 或知识点的 `anchors` 使用来源的 `block_id`；无页块时使用来源的 `evidence_id`。`sources.supports` 指向条目 ID，条目锚点与来源支持关系必须双向一致。
- 视觉证据设 `evidence_type=visual`，可使用页块或 `evidence_id`，`quote=null`，但必须给出物理页和图/表/公式面板定位，并接受人工视觉复核。
- 研究问题、关键方法条件、主要发现、结论和限制至少各有一个对应来源；一条来源不能自动支持多个独立论断。
- 未报告写 `not_reported`，无法支持判断写 `uncertain`，推断写 `inferred`；前两者必须在 `uncertainties` 中以相同 `item_id` 说明检查范围或原因。作者限制与推断限制分开。
- 脚本只能检查合同、章节清单、回链和摘录匹配；科学含义、数字语境及证据支持力度必须由 Agent 回读原文复核。

## 6. 审计、状态与完成

```bash
python3 /skills/weekly-skill/scripts/paper_notes.py audit \
  --case /input/case.json --result /app/output/result.json \
  --index /app/output/source_index.json --output /app/output/audit.json
```

无索引时省略 `--index` 并保留 `source_index=null`。修复合同、正文/文件一致性、锚点或来源真实性错误；警告需判断是否反映真实缺口，尤其是关键数值未出现在关联摘录中的情况。工具失败时在 `change_records` 记录阶段、原因和人工替代检查，不得把“脚本通过”当作科学正确性的证明。仍有关键章节、字段或证据缺口时使用 `partial`；`not_determinable`、`refused` 和 `failed` 分别给出具体原因。

最终回复只概述状态、产物路径和具体限制，不重复整篇笔记。禁止宣称未实际执行的公平对照或平台增益；平台负责正式基础 Agent 对照。自行验证时固定论文、解析方式和预算，保留原始输出、耗时与失败记录。

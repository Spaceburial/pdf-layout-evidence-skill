---
name: literature-evidence-notes
description: 将真实科研论文整理为原文章节对齐摘要、结构化论文卡片和可检索 Markdown 笔记，并为研究问题、数据材料、方法条件、结果、结论与限制保留页块或图表证据锚点；按需生成原子知识点。适用于“精读论文并做结构化笔记”“按原章节总结”“整理论文卡片/知识点”“生成可核验、可复用文献笔记”等请求；不适用于脱离原文的一般问答、只做全文翻译、只润色已有笔记或没有科研材料的写作任务。
---

# 文献总结与证据化结构笔记

## 目标与交付优先级

以实际论文和任务要求为唯一事实依据。**核心交付先于扩展结构**：

1. `/app/output/notes.md`：先形成可读、可检索的完整核心笔记；
2. `/app/output/result.json`：保留原始 `case_id`、全部原始 `output_contract` 字段及同一内容的结构化表示；
3. `/app/output/source_index.json`：仅在使用页块工具时保留；
4. `/app/output/audit.json`：核心内容完成后按需运行确定性审计，不代替语义复核。

先读 `references/NOTE_CONTRACT.md` 的核心字段、锚点规则和合成示例；只有任务明确需要知识点库或跨条目复用时，才采用其中的扩展结构。正式案例只处理平台材料，不寻找白板、基础 Agent 答案或预生成结果。

## 1. 识别合同与真实材料

1. 完整读取 `/input/task.md`、`/input/case.json` 和实际存在的 `resources.yaml`；保留任务语言、范围、字段及类型。bundled 路径相对 `resources.yaml` 所在 `environment/` 目录解析。
2. 区分论文、补充材料、接口说明和工具配置；实际阅读论文，不依据文件名、领域标签或常识补写。多份论文分别使用 `S1`、`S2`，不跨文献混合证据。
3. 建立 `/app/work` 与 `/app/output`，尽早写入并原子更新诚实的部分结果；占位内容不得标为 `success`。
4. 检查缺失、加密、权限、扫描页、空白页、乱码、双栏错序及图表公式可读性。不能读取的部分给出页码和人工接管位置。

## 2. 建立可复核的阅读底稿

正式环境中本 Skill 通常位于 `/skills/weekly-skill`。若 `python3` 与 `pdftotext` 可用，对每个 PDF 建立独立索引：

```bash
python3 /skills/weekly-skill/scripts/paper_notes.py index \
  --input /实际路径/paper.pdf --output /app/work/S1.json --source-id S1
```

单论文将最终索引复制为 `/app/output/source_index.json`；多论文使用 `merge-index --inputs /app/work/S1.json /app/work/S2.json --output /app/output/source_index.json`。默认采用阅读顺序，只有明显错序时才用 `--layout` 重建并记录原因。索引调用默认 45 秒超时，可用 `--timeout` 调整。

文本抽取不等于视觉核验：抽查首页、章节起始页、关键结果页和异常页；必要时使用已有渲染/OCR 工具并记录页级缺口。工具不可用时直接采用运行环境已有的 PDF 阅读路径，以“物理 PDF 页＋原章节＋段落/图表＋短摘录”定位，不要为安装依赖或修复辅助脚本耗尽预算。

## 3. 先完成原文章节与核心科学内容

1. 扫描标题层级、摘要、正文、结论、限制声明及任务相关附录，按原顺序将全部识别章节写入 `section_notes`。保留原标题和编号；每节标记 `summarized`、`task_excluded`、`not_relevant` 或 `unresolved`，后三类必须有具体原因。参考文献可标为 `not_relevant`，不必逐条总结。
2. 默认每个总结章节写一段有来源的 `summary` 和章节级 `anchors`，覆盖本节目的、重要概念、方法/证据、结果与结论中实际存在的要素。只有需要独立复用的重要论断才拆成 NoteItem；不必为每节制造 `purpose`、`transition` 或多条重复条目。
3. 核心论文卡片保留研究问题、数据/材料、方法条件、主要发现、结论和作者限制。研究缺口、推断限制、复现资源在有实际内容或任务要求时添加；未报告内容如实标记，不为填满字段造句。
4. 按章节或若干页批次阅读，不为每个页块单独发起模型请求。长文优先任务相关章节，未读部分进入 `unresolved` 并使用 `partial`。
5. 区分作者报告、作者解释、笔记推断和外部知识；默认不使用外部知识。保留否定、适用范围、比较对象、因果/相关语义与不确定性。关键数值逐项核对样本量、数据划分、变量、参数、单位、基线和统计条件；公式记录符号、假设和作用；图表只记录可辨认信息。

## 4. 同一内容只创作一次

默认先在 `notes.md` 写核心内容，再将同一内容映射到 `result.json`，不得分别为卡片、章节和知识点重新创作三遍。若选择 JSON-first，则用 `render` 一次生成主笔记，不再手工另写一份：

```bash
python3 /skills/weekly-skill/scripts/paper_notes.py render \
  --case /input/case.json --result /app/output/result.json --output /app/output/notes.md
```

原始 `output_contract` 的名称、实际值和类型优先。无冲突时采用参考文件定义的核心字段。若原合同声明或实际值与默认字段不兼容，保留原字段不变，并将扩展字段放入 `structured_notes`；若该名称也冲突，依次增加前导下划线直至不冲突。回链、渲染和审计共用这一解析规则。

`knowledge_points`、逐节 NoteItem、别名和标签仅在任务明确要求知识点/术语库/跨论文复用，或核心交付已经完成且有余量时生成。没有独立知识点不妨碍核心任务据实标为 `success`。核心卡片与章节必须实际写入 JSON，不得只出现在最终回复。

## 5. 证据与边界

- 页块锚点形如 `S1#p0003-b002`。每条 `sources` 记录唯一 `evidence_id`、`source_id`、物理 PDF 页、原章节路径、`locator`、`evidence_type` 和 `quote`。文本摘录必须从对应页块逐字复制；跨块论断使用多个来源，不拼接虚假引文。
- NoteItem、知识点或轻量章节的 `anchors` 使用来源 `block_id`；无页块时使用 `evidence_id`。**Agent 只维护这一条边**，随后运行 `relink` 派生 `sources.supports`，不要手工双写：

```bash
python3 /skills/weekly-skill/scripts/paper_notes.py relink \
  --case /input/case.json --result /app/output/result.json --output /app/output/result.json
```

- 视觉证据设 `evidence_type=visual`，可使用页块或 `evidence_id`，`quote=null`，但必须给出物理页和图/表/公式面板定位，并接受人工视觉复核。
- 研究问题、关键方法条件、主要发现、结论和限制至少各有一个对应来源；一条来源不能自动证明多个独立论断均成立。
- 未报告写 `not_reported`，无法支持判断写 `uncertain`，推断写 `inferred`；前两者必须在 `uncertainties` 中以相同 `item_id` 说明检查范围或原因。作者限制与推断限制分开。
- 脚本只能检查合同、章节清单、回链和摘录匹配；科学含义、数字语境及证据支持力度必须由 Agent 回读原文复核。

## 6. 预算、审计与诚实完成

预算余量依次用于：补未读核心章节与关键发现/限制；核对关键数值和证据；完成合法 JSON 与主笔记；最后才扩展知识点或详细 NoteItem。距离预算末端只够一次回读时，选择核心内容复核，不新增扩展结构。

核心交付完成后可运行：

```bash
python3 /skills/weekly-skill/scripts/paper_notes.py audit \
  --case /input/case.json --result /app/output/result.json \
  --index /app/output/source_index.json --output /app/output/audit.json
```

无索引时省略 `--index` 并保留 `source_index=null`。修复合同、锚点或来源真实性错误；不得为消审计错误牺牲尚未完成的论文阅读。工具失败时做一次短回退，继续用 `evidence_id＋页码/章节＋短摘录` 交付，并在 `change_records` 记录影响解释的失败与人工检查；正常调用无需流水账。

仍有关键章节、字段或证据缺口时使用 `partial`；`not_determinable`、`refused` 和 `failed` 分别给出具体原因。最终回复只概述状态、产物路径和具体限制，不重复整篇笔记。禁止宣称未实际执行的公平对照或平台增益。

---
name: literature-translation
description: >-
  将科研论文、章节或指定段落翻译为可核验的段落级、句级双语对照，适用于术语一致性、长文分段续译、跨页跨栏整理、公式与引文保护及译文质检。用户要求科研文献翻译、双语对照、继续翻译或核对既有译文时使用；仅做摘要、普通问答、原语言润色或无关通用翻译时不使用。
---

# 科研文献可核验翻译

## 目标与优先级

交付完整、可编辑的双语译文，而不是摘要、改写或预制答案。优先级依次为：实际合同与来源诚实、任务范围覆盖、科学关系准确、术语与句级对应、文字流畅。`translation_io.py` 负责源块清单、译文增量合并和复核哈希；`translation_audit.py` 负责确定性检查与最终产物。模型主要翻译和复核，不重复抄录已知源文、定位或完整术语表。

## 1. 读取合同并建立部分交付

1. 完整读取 `/input/task.md`、`/input/case.json`；若存在 `/input/environment/resources.yaml`，同时读取并解析 bundled 与 preinstalled 路径。非平台调用时读取用户实际指定的任务、材料和输出路径。
2. 从材料确定目标语言、页码或章节范围、排除项和用户术语。未指定目标语言且源文为英文时译为简体中文；其他歧义写入 `uncertainty`，不得猜测。
3. 原样保留 `case_id` 和 `output_contract` 声明的**全部字段及类型**，包括未列入 JSON Schema `required` 的已声明字段。案例特有字段写入 `/app/work/result-base.json`，不能用示例替代。
4. 首个检查点就生成 `/app/output/result.json` 和 `bilingual.md`。已有译文但尚未完成复核时标为 `partial`，不得等超时后才保存。

## 2. 在 64 次请求和 900 秒内完成

记录实际开始时间，以较严格的平台预算为准。64 次请求必须覆盖输入、生成批次、写入/apply、必要读取、检查点和最终响应，不能只计算译文生成。初始上限为：输入、准备与版面核对 8 次；完整翻译批次最多 24 次；分批语义复核 8 次；定向修复 4 次；最终答复 1 次；其余用于读取、检查点、服务或格式失败。首批后按实际消耗重新估算剩余完整批次数，不能机械用完 24 次。准备命令的 120 秒×来源数也计入 900 秒总时限。

- 翻译按语义边界分批，通常每批 1000–1600 个源词；公式、表格或长句密集时减小批次。单批输出应控制在约 12000 tokens 内，为推理和系统开销留余量。
- 到 600 秒时停止扩展非必要分析，优先完成已提取范围；到 780 秒、剩余请求达到预留量或工具持续失败时，停止新批次并生成 `partial`。不得为追求 `success` 删除待译段或伪造复核。
- 每批只携带当前章节路径、必要的相邻句、用户锁定术语和本批命中的术语子集；不要重复发送全篇或完整 glossary。新术语按增量合并。离线对照分析只在平台评测之外使用，不占用本流程预算。

## 3. 从真实材料准备源块

将本 Skill 所在目录记为 `SKILL_DIR`。对任务声明的每个真实来源运行一次准备命令；多个 `--source` 按命令顺序分配 `D001`、`D002`。仅当任务限定页码时添加 `--pages 2-5,8`。

```bash
python3 "$SKILL_DIR/scripts/translation_io.py" prepare \
  --case /input/case.json \
  --source /实际路径/论文.pdf \
  --output-dir /app/work
```

该命令生成 `source-map.json`、`segments.jsonl`、`glossary.json`、`result-base.json` 和原始提取文本。PDF 使用 `pdftotext`；无文字层时使用案例声明的 OCR，将实际 OCR 的 UTF-8 文本作为 `--source` 准备，并在最终 `--source` 中同时列出原 PDF 与 OCR 文本。准备命令拒绝覆盖已有工作；续跑时读取既有清单，不得重新 prepare 抹掉译文。

`source-map.json` 的 `page_ledger` 逐页记录块数和字符数。任务内零文字页进入 `coverage.page_reviews`，初始 `resolved:false`，不得静默省略；渲染核实后将 `resolution` 设为 `blank_page`、`visual_content_accounted` 或 `ocr_text_added`，填写实际 `evidence`，并把对应页面排除项更新为已核实的 `blank_page` 或 `visual_only_page`。OCR 补入的文本还必须实际进入源块与译文，不能只改状态。高置信表格块保留行边界；无法恢复行列时保留线性原文并说明，不编造表格结构。

源块清单只证明**提取文本**的覆盖，不证明 PDF 视觉版面绝对完整。对跨栏、跨页、表格、公式或阅读顺序存疑处，使用已声明的版面提取、`pdftotext -layout` 或 `pdftoppm` 核对。翻译前完成以下修正：

```bash
# 仅合并未翻译的相邻段；保留全部 source_block_ids，并重排源句号
python3 "$SKILL_DIR/scripts/translation_io.py" merge \
  --segments /app/work/segments.jsonl --result-base /app/work/result-base.json \
  --segment-id P0003 --segment-id P0004

# 仅排除实际核实过的未译单块段；正文不得冒充页眉排除
python3 "$SKILL_DIR/scripts/translation_io.py" exclude \
  --segments /app/work/segments.jsonl --source-map /app/work/source-map.json \
  --result-base /app/work/result-base.json --source-block-id D001-B0002 \
  --exclusion-type repeated_header_footer --reason "多页完全相同的运行页眉" --verified
```

完成版面核对后才将 `coverage.reading_order_checked` 设为 `true`。普通边界默认 `space`；若已渲染确认页尾 `experi-` 与次页 `mental` 是同一词，可在上述 merge 命令添加 `--boundary-action dehyphenate --verified`。真实复合词硬连字符使用 `keep-hyphen --verified`，不得一律删除。多个边界按顺序重复 `--boundary-action`。所有非默认操作写入 `boundary_operations`，由审计器重放核对。无法可靠清理时保留原文并记录不确定性，不能猜测。

## 4. 建立可执行术语表

`glossary.json` 的每个条目包含 `source_term`、`target_term`、`aliases`、`sense`、`status`、`source_ids`、`rationale`。用户译名优先；`source_ids` 列出该义项实际出现的段号。多义词按 `sense` 分条，并在相关段写入 `term_senses`，例如 `{"bank":"river"}`；未消歧前保持 `partial`。

同一义项全篇使用同一译名。缩写的首次展开、后文省略或保留原文须有依据；合理例外写入该段 `term_exceptions`，包含 `source_term`、`reason`、`occurrences` 和复核后的 `reviewed:true`。后续改译写入 `changes`，回查所有 `source_ids` 并实际回填；只改术语表不算完成。

## 5. 只提交译文增量

从 `segments.jsonl` 读取下一批源段，写入 `/app/work/batch-NNN.json`。模型输出仅含以下必要字段，不回显 `source`、`locator` 或 `source_block_ids`：

```json
{"items":[{"id":"P0002","translation":"[T1] 完整译文。","rationale":"简洁说明术语、指代或限定关系处理","uncertainty":[]}]}
```

- 一一对应时可省略 `alignment`，合并工具自动生成；一对多、多对一或重排必须显式给出 `{"S1":["T1","T2"]}`。
- 内部句标只使用 `[S数字]`、`[T数字]`。原文自身的补充引文 `[S1]` 已转义为 `\[S1]`，译文必须原样保留该转义形式，不能把它误当句标重编号。参考文献条目按整项翻译，不按作者首字母或期刊缩写拆成碎片。
- 每段 `rationale` 用一句有实际内容的话说明译法依据，不写模板化自我评价。未核验内容使用 `status:"draft"`；无法翻译使用 `untranslated` 并给出具体原因。`draft` 可接管但不计入完成数。
- 准确保留否定及作用域、限定条件、指代对象、比较对象、因果与让步、情态和证据强度。数字、有效数字、Unicode/ASCII 正负号、上下标、单位、公式、图表编号和引用不得增删改号。
- 公式、LaTeX 引用和常见数值单位由审计器自动检查；特殊 token 才加入 `protected`。确需改变数字或单位出现顺序时，在 `order_exceptions` 中分别记录 `reason` 与 `reviewed:true`，并确认对象绑定不变。

```bash
python3 "$SKILL_DIR/scripts/translation_io.py" apply \
  --segments /app/work/segments.jsonl \
  --batch /app/work/batch-NNN.json \
  --result-base /app/work/result-base.json
```

`apply` 先验证整批，再原子写入；未知段号、重复段号或非法对齐不会破坏最近检查点。修改译文、对齐或复核记录会使相应旧复核失效。

## 6. 检查点与实际语义复核

首批译文后立即运行最终生成命令，之后至少每 5 批或约 120 秒运行一次，始终保留可用 `partial`。机器检查不能判断全部语义；在翻译过程中按批复读源文与译文，检查 `completeness`、`terminology`、`anaphora`、`negation`、`qualification`、`causality`、`comparison`、`modality`、`cross_references`、`number_object_relation`。确实不存在的项目才列入 `not_applicable`。

只有实际完成所列复核后，才记录当前内容哈希：

```bash
python3 "$SKILL_DIR/scripts/translation_io.py" review \
  --segments /app/work/segments.jsonl --glossary /app/work/glossary.json \
  --result-base /app/work/result-base.json \
  --segment-id P0001 --segment-id P0002 \
  --checks completeness terminology anaphora negation qualification causality comparison modality cross_references number_object_relation
```

全部正式译文均实际复核后才使用 `--all-translated --complete`。该命令只是绑定复核时的源文、译文、对齐与该段实际相关术语的哈希，不能替代阅读；新增无关术语不会使全篇过期，之后修改本段译文、对齐或相关术语仍必须重新复核。

## 7. 生成、修复与最终合同

```bash
python3 "$SKILL_DIR/scripts/translation_audit.py" \
  --case /input/case.json \
  --segments /app/work/segments.jsonl \
  --glossary /app/work/glossary.json \
  --result-base /app/work/result-base.json \
  --source-map /app/work/source-map.json \
  --source /实际路径/论文.pdf \
  --output-dir /app/output
```

多个 `--source` 可重复使用，必须与准备阶段的实际文件一致。脚本生成 `bilingual.md`、`translation.json`、`audit.json` 和 `result.json`，检查原始源块分配、源文哈希与边界重放、段号、连续非空句号、显式对齐、数字及顺序、常见单位、Unicode 上下标、公式环境、数值/转义补充/LaTeX 引用、受保护 token 次数、术语义项与出现次数、零文字页核验、覆盖记录、复核哈希及原始合同。错误按段号定向修复后重跑，不重译整篇。输出逐文件原子替换，`result.json` 最后提交并带 `generation_id`。

`bilingual.md` 同时给出整段原文、正式译文和逐句相邻对照；草稿、待译与无法翻译分别标注。仅当任务范围全部翻译、源块闭环、阅读顺序和语义复核完成、合同完整且无错误或 unresolved 项时使用 `success`。已有可用译文但仍有缺口时使用 `partial`；全部内容因材料或语义问题无法可靠翻译时使用 `unable_to_determine`。输入失败也尽可能留下最小接管结果。

最终回复只说明实际完成范围、状态、产物路径和人工接管点。不得宣称未测得的平台分数、相对基础 Agent 的增益或视觉版面绝对无误。详细字段和合成示例见 `references/translation-format.md`。公开方法借鉴、可复用题集口径、公平对照和评分表见 `references/evaluation-protocol.md`；`scripts/compare_runs.py` 仅用于评测结束后的真实双运行比较，不是本案例的额外代理步骤。

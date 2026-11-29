---
name: pdf-layout-evidence
description: 解析科研 PDF 并恢复可复核的版面结构与阅读顺序。当任务要求文献文档解析、多栏/跨栏正文提取、章节层级、复杂表格候选行、公式与特殊字符、扫描页 OCR、逐段页码和坐标证据，或输入合同要求结构化 PDF 解析结果时使用。适用于文字层 PDF 与图像型 PDF 的分诊、解析、渲染核验和不确定项报告；不用于已有纯文本的一般摘要或问答、不依赖 PDF 的文献知识图谱构建，以及与版面解析无关的格式转换。
---

# PDF layout and evidence workflow

以实际 PDF、`task.md` 和 `case.json` 为事实依据。核心交付不是一段看似完整的全文，而是可回查到页码、区块和坐标的结构化解析，以及按原始合同完成的案例结果。

## 输入与运行边界

1. 完整读取 `/input/task.md`、`/input/case.json`；若存在 `/input/environment/resources.yaml`，同时读取。`resources.yaml` 中的相对路径相对于其所在 `environment/` 目录解析。只处理实际存在的材料，不依据文件名或领域标签猜内容。
2. 保留原始 `case_id`、每个 `output_contract` 字段及其要求的类型。不要用本 Skill 的通用字段替换合同字段。
3. 中间文件写入 `/app/work`，最终解析、预览和 `/app/output/result.json` 写入 `/app/output`。多份 PDF 使用独立的 `<source-id>/` 子目录，避免覆盖。
4. 从本 `SKILL.md` 所在目录解析脚本；评测安装目录通常为 `/skills/weekly-skill`。不要依赖当前工作目录或作者机器路径。

## 最小调用

当需要确定性文字坐标、多栏重排、表格候选或 OCR 时，可对相应 PDF 运行；若现有读取工具已能准确完成合同，不必为调用而调用：

```bash
python3 /skills/weekly-skill/scripts/parse_pdf.py \
  --pdf /input/environment/ACTUAL.pdf \
  --output-dir /app/output/ACTUAL_SOURCE \
  --work-dir /app/work/ACTUAL_SOURCE \
  --ocr auto \
  --render-pages 1
```

输出为 `document.json`、可读证据图 `document.md`、`extraction_audit.json`，以及所请求或低文字量页面的 `previews/page-NNNN.png`。脚本失败返回非零，但仍尽量留下 `status=failed` 的 `document.json`；不得因此声称解析成功。

若已运行解析器，可用下列命令尽早初始化案例结果；也可直接按 `case.json` 创建等价结构：

```bash
python3 /skills/weekly-skill/scripts/result_contract.py init \
  --case /input/case.json \
  --document /app/output/ACTUAL_SOURCE/document.json \
  --result /app/output/result.json
```

`init` 只创建含全部合同字段的 `partial` 或 `failed` 占位结果，字段值为 `null`，不代表任务完成。若已有 `result.json`，先读取；只有明确需要重建时才使用 `--force`。多 PDF 案例只初始化一次，再汇总各来源。

## 执行顺序

### 1. 分诊与保存部分结果

若运行了解析器，先查看 `extraction_audit.json`：确认来源 SHA-256、页数、工具版本、低文字量页、替换字符和内部词项一致性；若直接读取 PDF，则记录实际工具、来源与不可读页。`internal_token_coverage` 只比较两种 Poppler 输出的一致性，不是视觉转写准确率。无文字层、OCR 不可用、加密或损坏、工具超时必须分别记录。

没有 OCR 时，不安装未声明软件；使用题面提供的 OCR 工具，或将相关页面标为不可读并给出人工接管位置。Tesseract 存在时，`--ocr auto` 仅自动处理零原生词页面；混合文字层/扫描页必须另行渲染核查，不能直接合并两份文本。

### 2. 阅读与版面核验

若生成了解析结果，优先阅读 `document.md`，按需定位 `document.json` 中的页、区块、行和词，避免把超长 JSON 全部载入上下文；若直接读取 PDF，仍须保留等价的页码和区块证据。每个解析区块保留 `native_index`；`native_block_order` 与 `reading_order` 均可审计。阅读顺序是确定性版面假设，不是天然真值。

至少渲染并检查：首页、栏位转换页、低文字量页，以及最终答案实际使用的每个表格或公式页。追加单页预览可使用：

```bash
pdftoppm -f PAGE -l PAGE -r 180 -png -singlefile \
  /input/environment/ACTUAL.pdf /app/output/previews/page-PAGE
```

对最终答案引用的表格、公式或密集区块，优先按 `document.json` 中的真实 ID 生成 300 dpi 局部图，避免整页小字难以核对：

```bash
python3 /skills/weekly-skill/scripts/render_regions.py \
  --document /app/output/ACTUAL_SOURCE/document.json \
  --pdf /input/environment/ACTUAL.pdf \
  --output-dir /app/output/ACTUAL_SOURCE/previews \
  --region ACTUAL_TABLE_OR_BLOCK_ID
```

裁剪工具会核验 PDF SHA-256，并在 `region_previews.json` 保留页码、原始 bbox、裁剪范围和生成状态；局部图只用于视觉核验，不自动证明结构正确。

核查正文是否串栏、跨栏标题是否误置、页眉页脚是否混入正文、跨页句子是否被误拼接。不要静默去连字符、改 Unicode、上下标或希腊字母。视觉核验后的人工修正必须记录原区块 ID、修正内容和原因。

### 3. 处理结构候选

- **前置元数据与章节**：`title_candidate`、`front_matter_candidate` 和章节层级均需结合首页/标题页核验。节号与标题合并时，`merged_from` 保留原区块 ID。
- **图**：`figure_text` 是图题前方区域内疑似图内文字；必须根据渲染图决定保留为图结构还是恢复为正文。
- **表**：`table_candidates` 来自同基线线段和大间距，可能缺少单单元格行，不能自动推断合并单元格或多层表头。逐行对照页面后，才可把案例结果中的相应结构标为已核验；空白、跨行跨列和续表不得凭常识补齐。只有明确出现 `continued/续表` 时才链接续表。
- **公式**：保留 `raw_text`、公式编号、页码和 bbox。只有逐符号对照渲染图后才输出 LaTeX 或声称保真；否则明确标记不确定。
- **OCR**：词置信度不是正确率。低置信度词、上下标、表格和公式必须视觉复核；未复核 OCR 文本不得标为逐字原文。

方法、输出结构和限制详见 [references/method.md](references/method.md)。

### 4. 完成原始案例合同

按 `task.md` 和 `output_contract` 填充 `result.json`，而非一律倾倒全部解析结果。关键结论或提取项应携带可复核来源：`file_name` 或 `source_id`、`page`、适用的 `block_id`、`bbox` 和支持该结论的短原文。原文引句必须来自已检查的文字层或页面图像；解析不确定性与科学结论不确定性分开记录。

若合同要求 Markdown、CSV 或其他可编辑产物，将实际文件放在 `/app/output` 并在结果中引用相对路径。只有实际生成 Office、幻灯片或图形编辑产物时，才另附真实 PDF/PNG 预览；本 Skill 的纯 JSON/Markdown 输出不需要伪造 Office 文件。

状态使用以下含义：

- `success`：合同字段均已填充、`sources` 非空，任务要求的关键内容已完成必要核验，并已移除初始化器的 `unfinished_case` 占位记录。`document.status` 只描述自动解析限制，不直接决定案例状态；已说明的真实不确定性可与 `success` 共存。
- `partial`：已有可用结果，但仍有缺页、未核验结构或工具限制；逐项说明限制。
- `undetermined`：材料不足以判断；保留字段并说明缺少什么，不编造答案。
- `failed`：执行未完成；记录失败工具、错误与人工接管位置。
- `refused`：仅用于实际不能执行的请求，并说明原因。

在 `uncertainty` 中记录未报告、不可读、无法判断和冲突；在 `changes` 中记录初始化、脚本解析、人工/视觉修正及最终核验。不得把空结果写成 `success`。

### 5. 最终自查

无论采用哪条读取路径，都可运行结构检查：

```bash
python3 /skills/weekly-skill/scripts/result_contract.py check \
  --case /input/case.json \
  --result /app/output/result.json \
  --report /app/output/validation.json
```

返回 0 仅表示结构合同通过；返回 1 时按 `errors` 修复，返回 2 时检查 JSON 或输入路径。另需人工确认：所有原始字段与 `case_id` 不变、来源可回查、最终状态与不确定性一致、预览确实对应同一 SHA-256 的 PDF。验证器不评价科学正确性或视觉转写正确率。

## 依赖与限制

必需：Python 3.10+ 标准库、Poppler `pdftotext` 与 `pdftoppm`。可选：Tesseract OCR（按需语言包）。均使用题面声明的预装运行时，脚本记录实际版本；无需联网或 `pip install`。资源来源为本 Skill 随附源码及上述声明工具。

该工具不保证复杂表格、数学公式、竖排文本或 OCR 的自动完全还原，不替代逐页视觉核验。900 秒预算内优先保存所有页面的文本层与证据，再核验任务实际引用的结构，避免无目标地渲染整份长文档。

最小合成调用与示意输出见 [references/minimal-example.md](references/minimal-example.md)。

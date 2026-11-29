# 方法与输出说明

## 方法

解析器调用 `pdftotext -bbox-layout -enc UTF-8`，从 XHTML 中恢复页、区块、行、词及坐标；另调用普通 `pdftotext` 计算词项多重集一致性。所有坐标使用 PDF point，原点位于页面左上角，格式为 `[x0, y0, x1, y1]`。

阅读顺序采用确定性版面规则：先分离极端页边的页眉页脚，再识别跨栏区块并形成水平带；带内寻找中央垂直空白沟槽，先左栏后右栏，无法分栏时按纵坐标和横坐标排序。原始 `native_block_order` 始终保留，以便在复杂版式中回退比较。

同基线的纯节号与短标题合并为章节候选，合并区块记录 `merged_from`。图题之前的短小区块标为 `figure_text`，但不删除原文。表格同时检查题注之前和之后：先按行基线聚合相邻区块，再保留原始线段边界，并在线段内部按大水平间距细分单元格。该策略兼容整行存储与逐列存储两类文字层；其结果仍是候选，不能仅凭脚本输出断言合并单元格或多层表头已经还原。

零原生词页面在 Tesseract 可用时经 300 dpi 渲染和 TSV OCR 恢复词坐标及置信度。非零但少于 20 词的页面只标记混合内容风险，不自动覆盖原文字层。所有 OCR 文本均带不确定性。

`render_regions.py` 接收区块 ID、表格 ID 或精确表题标签，将原 bbox 加指定边距后交给 `pdftoppm` 生成局部 PNG，默认 300 dpi。工具在渲染前重新计算 PDF SHA-256 并与 `document.json` 比较，防止图文错配；表格区域包含题注与所有候选行。`region_previews.json` 保留页码、原坐标、实际裁剪坐标、像素范围、路径和失败原因。

## 主要输出

`document.json` 包含：

- `source`：输入文件名、字节数和 SHA-256；
- `tools`：实际调用的 Poppler/Tesseract 版本或 `unavailable`；
- `pages[].blocks[]`：`id`、`kind`、原文、行/词、bbox、原生序号、阅读序号、栏位、来源和不确定性；
- `front_matter`、`sections`、`captions`、`figures`、`equation_candidates`、`table_candidates`：指向区块 ID 的结构索引；
- `audit.internal_token_coverage`：bbox 与普通文本输出的内部一致性，不是视觉准确率；
- `previews`：真实生成页面 PNG 的路径和状态；
- `uncertainty`、`changes`：全局限制与解析记录。

`document.md` 是同一内容的可读证据图，保留页码、区块类型和坐标。`extraction_audit.json` 是供分诊使用的简短摘要。候选结构经页面图像核验后，案例结果才可提高其确认状态；任何手工改动都应追加到 `changes`，而不是覆盖历史。

## 结果合同

`result_contract.py init` 支持简单字段映射、字段列表和常见 JSON Schema `properties` 形式。遇到其他结构时返回非零，此时应直接读取 `case.json` 并手工保留字段，不能猜测接口。`check` 只检查 JSON、字段存在性、`case_id`、状态、来源、不确定性和变更记录；`partial/undetermined/failed` 允许字段为 `null`，但必须解释限制，`success` 不允许未填充字段、空 `sources` 或残留的 `unfinished_case` 初始化占位。`document.status` 的自动解析警告不直接决定案例状态，完成合同后应移除该占位并保留真实不确定性。

## 依赖、安装与来源

无需安装本 Skill 的 Python 包。将完整目录复制到目标 Skill 根目录即可；所有资源均相对该目录解析。运行时使用 Python 3.10+ 标准库、Poppler `pdftotext`/`pdftoppm`；OCR 为可选 Tesseract 及相应语言包。题面固定镜像提供这些工具时直接使用，版本以输出记录为准。本地缺少 Tesseract 不代表平台也缺少，反之亦然。

## 已知限制与人工接管

1. 不自动理解图表或公式的科学含义，不把共现文本转为科学结论。
2. 复杂表格的空单元格、合并单元格、对齐和跨页续表需要视觉确认；跨页仅链接明确标注的续表，不盲目拼接。
3. 字体 ToUnicode 映射错误、字距拆词和上下标可能造成文字层与视觉内容不一致；替换字符或内部一致性下降时应检查渲染页。
4. 加密、损坏、加密权限限制和工具超时不能靠重排算法解决；保留失败状态、错误与页码。
5. 自动栏位与图区判定是版面启发式，不适用于所有竖排、自由排版或密集页面；必须利用 `native_block_order` 和预览回查。
6. 验证报告不构成科学正确性、OCR 准确率或正式平台成绩证明。

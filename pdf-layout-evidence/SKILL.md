---
name: pdf-layout-evidence
description: 解析科研 PDF 并恢复可复核的版面结构与阅读顺序。当任务要求文献文档解析、多栏/跨栏正文提取、章节层级、复杂表格候选行、公式与特殊字符、扫描页 OCR、逐段页码和坐标证据，或输入合同要求结构化 PDF 解析结果时使用。适用于文字层 PDF 与图像型 PDF 的分诊、解析、渲染核验和不确定项报告；不用于已有纯文本的一般摘要或问答、不依赖 PDF 的文献知识图谱构建，以及与版面解析无关的格式转换。
---

# PDF layout and evidence workflow

以实际材料、`task.md` 和 `case.json` 为准。目标是完成案例要求的解析、翻译、问答或提取，并给出可回查证据；不要用看似完整的全文代替原始答案和合同字段。

## 调用与合同

1. 完整读取 `/input/task.md`、`/input/case.json`，以及存在的 `/input/environment/resources.yaml`。资源相对路径以其所在 `environment/` 目录为基准。保留原 `case_id`、全部 `output_contract` 字段和类型。
2. 中间文件写入 `/app/work`，最终结果与可编辑产物写入 `/app/output`。多份 PDF 使用不同的 `<source-id>/` 子目录。脚本路径相对于本 Skill 目录，不依赖当前工作目录。
3. 对每份实际 PDF 运行一次解析；失败会返回非零并尽量留下 `status=failed` 的 `document.json`，不要反复重试或声称成功。

```bash
python /skills/weekly-skill/scripts/parse_pdf.py --pdf /input/environment/ACTUAL.pdf --output-dir /app/output/ACTUAL_SOURCE --work-dir /app/work/ACTUAL_SOURCE --ocr auto --render-pages 1
python /skills/weekly-skill/scripts/result_contract.py init --case /input/case.json --document /app/output/ACTUAL_SOURCE/document.json --result /app/output/result.json
```

`init` 只生成 `partial` 或 `failed` 占位结果，多 PDF 案例只初始化一次。已有结果先读取，只有明确重建时才用 `--force`。若合同结构不受工具支持，直接读取 `case.json` 并保留字段，不猜测接口。

## 阅读、核验与完成

1. 先看 `extraction_audit.json`，再读 `document.md`；按需从 `document.json` 定位页、区块、行和词，避免载入整份超长 JSON。原生顺序与阅读顺序均保留，阅读顺序只是需要核验的版面假设。
2. 渲染并检查最终答案实际使用的表格、公式、低文字量页及栏位转换页。需要追加单页图像时运行：

```bash
pdftoppm -f PAGE -l PAGE -r 180 -png -singlefile /input/environment/ACTUAL.pdf /app/output/previews/page-PAGE
```

3. 核查串栏、跨栏标题、页眉页脚、跨页拼接和漏行。章节应覆盖任务需要的标题、作者单位、摘要、层级、题注、脚注与参考文献。表格逐行对照页面，包括单单元格分组行；不得猜测空白、跨行跨列或未标注的续表。公式保留原文、编号、页码和 bbox，逐符号核验后才输出 LaTeX。不要静默修正 Unicode、上下标、希腊字母或 OCR 文本。
4. `--ocr auto` 仅处理零原生词页面；OCR 不可用、混合扫描页、加密、损坏、替换字符和工具超时都要明确记录。OCR 置信度和两种 Poppler 输出的一致性都不是视觉正确率。只使用题面提供的 Python 3.10+、Poppler 和可选 Tesseract，不联网安装依赖。
5. 按原合同填写答案或提取物，而不是倾倒全部解析 JSON。关键项附上 `file_name` 或 `source_id`、`page`、适用的 `block_id`、`bbox` 和支持它的短原文。合同要求的 Markdown、CSV 等文件必须实际生成并在结果中引用相对路径。
6. 尽早保存 `/app/output/result.json`，包含全部原字段以及 `status`、`sources`、`uncertainty`、`changes`。状态只取 `success`、`partial`、`undetermined`、`failed`、`refused`；部分完成或不可读必须逐项说明，空结果不得标为成功。人工或视觉修正应追加原区块 ID、改动和原因。
7. 在 900 秒内优先完成任务要求和关键证据核验，不无目标地渲染整份长文档。方法、字段和限制见 [references/method.md](references/method.md)，合成调用示例见 [references/minimal-example.md](references/minimal-example.md)。

## 最终检查

```bash
python /skills/weekly-skill/scripts/result_contract.py check --case /input/case.json --result /app/output/result.json --report /app/output/validation.json
```

返回 0 只表示结构合同通过，不证明科学内容或视觉转写正确。最后确认 `case_id` 和字段未变、来源可回查、状态与不确定性一致、预览对应同一 PDF。

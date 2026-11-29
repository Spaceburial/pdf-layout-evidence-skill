# 最小调用示例（合成）

本例仅说明接口，所有输入和数值均为合成内容，不是组织方案例、真实论文结果或平台输出。

## 输入

假设 `/app/work/example/synthetic.pdf` 是一页双栏 PDF，左栏依次含标记 `L1`、`L2`，右栏依次含 `R1`、`R2`，并含下表：

| Sample | Alpha | Beta |
|---|---:|---:|
| S1 | 1.0 | 2.0 |
| S2 | 3.0 | 4.0 |

`/app/work/example/case.json`：

```json
{
  "case_id": "synthetic-layout-001",
  "output_contract": {
    "document": "Structured page/block extraction with source coordinates",
    "tables": "Candidate table rows and uncertainties",
    "status": "success | partial | undetermined | failed",
    "case_id": "Input identifier"
  }
}
```

## 调用

```bash
python3 /skills/weekly-skill/scripts/parse_pdf.py \
  --pdf /app/work/example/synthetic.pdf \
  --output-dir /app/output/example \
  --work-dir /app/work/example/parser \
  --ocr auto \
  --render-pages 1

python3 /skills/weekly-skill/scripts/result_contract.py init \
  --case /app/work/example/case.json \
  --document /app/output/example/document.json \
  --result /app/output/result.json
```

阅读 `/app/output/example/document.md` 并检查 `previews/page-0001.png`。若输出中的合成表格 ID 为 `table-0001`，可生成局部核验图：

```bash
python3 /skills/weekly-skill/scripts/render_regions.py \
  --document /app/output/example/document.json \
  --pdf /app/work/example/synthetic.pdf \
  --output-dir /app/output/example/previews \
  --region table-0001
```

确认栏序、表格和文字后，将合同字段填入 `result.json`，再执行：

```bash
python3 /skills/weekly-skill/scripts/result_contract.py check \
  --case /app/work/example/case.json \
  --result /app/output/result.json \
  --report /app/output/validation.json
```

## 示意输出

以下是经过页面核验后的**示意** `result.json`，不是脚本自动声称的表格真值：

```json
{
  "case_id": "synthetic-layout-001",
  "document": {
    "path": "example/document.json",
    "reading_order": ["L1", "L2", "R1", "R2"],
    "source_sha256": "ACTUAL_SHA256_FROM_DOCUMENT_JSON"
  },
  "tables": [
    {
      "label": "Table 1",
      "structure_status": "visually_verified",
      "rows": [["S1", "1.0", "2.0"], ["S2", "3.0", "4.0"]],
      "source": {"page": 1, "block_id": "ACTUAL_CAPTION_BLOCK_ID"}
    }
  ],
  "status": "success",
  "sources": [{"file_name": "synthetic.pdf", "sha256": "ACTUAL_SHA256_FROM_DOCUMENT_JSON"}],
  "uncertainty": [],
  "changes": [{"action": "visually_verified_synthetic_example"}]
}
```

`ACTUAL_*` 表示调用时必须从本次真实输出复制的值，不能原样照抄示意占位符。若页面不可读，则将状态改为 `partial` 或 `undetermined`，保留相关字段并在 `uncertainty` 中写明页码和原因。

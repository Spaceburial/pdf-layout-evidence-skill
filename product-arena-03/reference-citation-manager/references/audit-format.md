# 审计工作区格式

`citation_audit.py` 接收 UTF-8 JSON，不直接解析 PDF/DOCX。Agent 必须从实际原稿和文献库建立对象，并在写回后从最终成品重新提取。脚本仅支持 `citation_mode: "numeric"`；其他引用制必须拒绝数值审计并采用有记录的人工检查。

## 顶层字段

- `schema_version`：固定为 `citation-workspace/v1`。
- `case_id`：原样复制输入标识。
- `citation_mode`：固定为 `numeric`。
- `source_artifact`：最终可编辑成品的 `path`、小写 `sha256`、`extraction_method`。CLI `audit` 实际读取该文件并复核哈希；`renumber` 后该值被清空，必须在写回后重新绑定。
- `blocks`：按真实阅读顺序排列的正文文本块，不包含参考文献表。
- `references`：原始文献记录及归并关系，而非只保留最终显示条目。
- `bibliography_entries`：最终可见文献表条目，按稳定 ID 与主记录核对。
- `citation_links`：论断级逐文献评估；`prepare` 和分类后填写。
- `allow_uncited_bibliography`：可选 JSON 布尔值，默认 `false`；允许孤立条目不意味着允许编号断档。
- `numeric_style`：可选，含 `sort`（默认 `true`）、`collapse_ranges`（默认 `false`）、`delimiter`（默认 `", "`）、`range_dash`（默认 `"–"`）。分隔符和连接号采用白名单，防止重排后改变引用身份。

## 文本块与候选分类

```json
{
  "block_id": "introduction-p1",
  "section": "1 Introduction",
  "kind": "paragraph",
  "text": "论断甲[2,1]，数组为[0,1]。",
  "parse_numeric_citations": true,
  "exclude_spans": [
    {"start": 12, "end": 17, "reason": "array notation"}
  ]
}
```

`block_id` 必须唯一；`parse_numeric_citations` 必须显式为 `true` 或 `false`。`kind` 可标明 paragraph、caption、table-note、footnote、endnote、appendix 等。排除跨度为零基字符区间 `[start,end)`，必须有序、不重叠、在文本内并说明原因；仅整块非引文时关闭解析，混合段落优先用排除跨度。

`prepare` 将 `[1]`、`［1］`、多引与区间提取为候选，`<sup>` 等外包装不属于替换跨度。每个候选含 `occurrence_id`、原文跨度、标记、编号和 `is_citation: null`。Agent 必须逐一改为 `true` 或 `false`；只有真实引文参与重排和证据覆盖。任何未分类或陈旧候选均阻止 `renumber`，并使 `audit` 失败。

## 文献记录与标识符

```json
{
  "reference_id": "lib-017",
  "canonical_id": "lib-017",
  "number": 2,
  "in_bibliography": true,
  "title": "Actual title",
  "authors": ["Family, Given"],
  "year": "2024",
  "doi": "https://doi.org/10.xxxx/example",
  "pmid": "12345678",
  "arxiv_id": "2401.12345v2",
  "origin": {"path": "library.ris", "locator": "record 17"},
  "verification": {
    "status": "verified",
    "source": "https://api.crossref.org/works/10.xxxx/example",
    "checked_at": "2026-01-01T00:00:00Z",
    "record_locator": "response.message",
    "field_comparisons": {
      "title": "match", "authors": "match", "year": "match",
      "doi": "match", "pmid": "match", "arxiv": "match"
    }
  },
  "merge_evidence": null
}
```

DOI、PMID、arXiv ID 分别规范化；也可在 `identifiers` 数组中提供 `{ "type": "doi|pmid|arxiv", "value": "..." }`。arXiv 版本号在生成候选时归并到同一作品，但仍须审查版本关系。非法或占位标识符不得充当强证据。DOI 不去除可能属于真实后缀的句点等字符。

别名记录以 `canonical_id` 直接指向保留记录，`in_bibliography=false`、`number=null`，并提供含 `reason`、`evidence` 的 `merge_evidence`。保留记录的 `canonical_id` 等于自身。`verification.status` 为 `verified`、`unverified` 或 `mismatch`；`verified` 必须有来源、查询时间、返回记录定位及题名、作者、年份和全部已给标识符的 `match` 比较。

## 可见文献表

```json
{
  "reference_id": "lib-017",
  "number": 2,
  "formatted_text": "FAMILY G. Actual title. Journal, 2024."
}
```

`formatted_text` 是不含显示编号的实际可见条目内容。每个 `in_bibliography=true` 的规范记录恰好出现一次，别名和已排除记录不得出现；条目编号与主记录一致，完整编号集合必须为 `1..N`，可见顺序必须按新编号升序。脚本比较身份、编号、顺序和文本非空，Agent 仍须在真实成品中检查渲染文本和样式。

## 论断级逐文献评估

```json
{
  "occurrence_id": "introduction-p1@5",
  "claim": "需要来源支撑的具体论断",
  "assessments": [
    {
      "reference_id": "lib-017",
      "role": "提供实验效应量",
      "support": "direct",
      "evidence": [
        {"path": "paper-a.pdf", "locator": "p. 4, Results, paragraph 2", "quote": "直接对应论断的短原文"},
        {"path": "paper-a.pdf", "locator": "Table 2", "quote": "同一来源的补充证据"}
      ]
    },
    {
      "reference_id": "lib-004",
      "role": "提供研究背景",
      "support": "background",
      "evidence": [
        {"path": "paper-b.pdf", "locator": "p. 1, final paragraph", "quote": "背景论断的短原文"}
      ]
    }
  ]
}
```

`support` 可取 `direct`、`partial`、`background`、`contradicted`、`unsupported`、`unverified`。每个来源独立记录角色、支持和多段证据，不能把多篇文献压缩为同一个判断。直接、部分、背景或矛盾判断必须有原文路径、定位和短引文；无支持或矛盾属于未解决错误，部分支持或未核验属于明确警告。只有元数据时选 `unverified`，不得伪造原文引句。

## 命令、状态和退出码

- `prepare`：校验结构、重新抽取未分类候选并列出 DOI/PMID/arXiv/题名候选，不修改输入。
- `renumber`：要求所有候选已分类且可见文献表一致；按首现顺序原子更新真实引文跨度和文献编号，同步调整其后的排除跨度，保留非引文候选，更新偏移变化后的 `occurrence_id`，按新号排列可见条目，并逐标记重解析核对身份。
- `audit`：重新从最终文本抽取候选，核对分类、映射、编号、可见列表、去重、元数据、证据和成品哈希；输出 `pass`、`pass_with_warnings` 或 `fail`。
- `--require-pass`：只有无错误且无警告时退出 0；需人工处置的结果返回 2；输入或运行错误返回 1。

所有输出采用显式路径和原子写入，禁止原地覆盖输入。脚本检测结构、所提供证据和成品哈希，不证明短引文确实存在于外部原文，也不替代语义复核或 Office 渲染检查。

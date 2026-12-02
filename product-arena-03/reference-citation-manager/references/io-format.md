# 真实文件导入、写回与格式转换

`citation_io.py` 是 `citation_audit.py` 的可选确定性适配器，只使用 Python 3.10+ 标准库。它减少手工构造工作区和写回文本的工作量，不替代论断分类、来源核验、文献语义判断或期刊样式渲染。以下示例均为合成接口说明，不是正式案例结果。

## 支持边界

| 对象 | 确定性支持 | 必须转人工或其他真实工具的情况 |
|---|---|---|
| 稿件 | UTF-8/UTF-8-BOM 的 `.txt`、`.md`、`.markdown`；统一 LF 或 CRLF；末尾数字文献表 | PDF、DOCX、LaTeX、混合换行、单独 CR、非末尾或无法解析的文献表 |
| 文内标记 | 现有 `[1]`、`［1］`、多引和区间，经 `citation_audit.py` 逐项分类 | 作者—出版年、脚注、LaTeX `\cite`、Word 域和修订 |
| 可见文献表 | `[1] 条目`、`［1］ 条目`、`1. 条目`，统一前缀；支持审查后的删除与别名归并 | 任意新增条目、任意改写条目显示文本、混合前缀、完全相同的重复显示文本 |
| 文献库 | 常见 BibTeX、RIS、CSL-JSON 数组的保守解析与转换 | EndNote/Zotero 私有字段、不能安全表示的宏或记录结构 |
| 样式 | 字段语法转换与既有数字前缀保持 | GB/T、APA、IEEE 等完整排版；须使用指定 CSL/citeproc 或人工规范复核 |

完全相同的可见条目在导入时即拒绝，因为相同显示文本在调序后无法保持可观察身份。应先通过人工去重流程确定保留记录、别名和合并依据。不符合边界的输入会失败关闭，不会静默生成近似稿。

## 导入

```bash
python3 /skills/weekly-skill/scripts/citation_io.py import \
  --case /input/case.json \
  --manuscript /app/work/source.md \
  --library /app/work/library.ris \
  --output /app/work/citation_workspace.json \
  --report /app/work/import-report.json
```

导入器执行以下动作：

- 原样复制 `case_id`，记录稿件和文献库的实际 SHA-256、编码、换行和格式；
- 按真实阅读顺序建立段落、标题和围栏代码块；代码块关闭数字解析，参考文献表不参与首现扫描；
- 为文本块保存零基、半开 Unicode 字符跨度 `[start,end)` 和 `original_text`，坐标不包含可选 BOM；
- 从可见数字条目建立稳定 `reference_id`、原编号和 `bibliography_entries`；显示编号不是身份来源；
- 只在可见条目和库记录各自具有唯一、规范化且完全相同的 DOI 时绑定并补充题录，其他记录保持 `unresolved`，不按顺序或题名猜测；
- 所有导入题录保持 `verification.status=unverified`，不自动分类数字候选。

## 分类、重排与安全写回

```bash
python3 /skills/weekly-skill/scripts/citation_audit.py prepare \
  --input /app/work/citation_workspace.json --output /app/work/prepared.json
# 将每个候选项明确分类为 true 或 false；完成所需编辑、去重和证据记录。
python3 /skills/weekly-skill/scripts/citation_audit.py renumber \
  --input /app/work/prepared.json --output /app/work/renumbered.json
python3 /skills/weekly-skill/scripts/citation_io.py apply \
  --workspace /app/work/renumbered.json \
  --output /app/output/revised.md \
  --report /app/work/apply-report.json \
  --final-workspace /app/work/final_workspace.json
```

`apply` 在写入前检查原稿哈希、所有源跨度、块顺序、条目身份、编号连续性、别名证据和目标路径。正文与文献表使用倒序跨度一次应用；文献表按新编号排列，保留原前缀风格、BOM、CRLF/LF 和非目标文本。

条目删除必须使被删除主记录转为非可见记录；别名使用 `canonical_id` 指向仍保留的可见规范记录，并保留非空合并理由与证据。不能新增原导入中不存在的可见 ID，也不能借 `apply` 任意修改显示条目文本。

输出先写到同目录临时文件，重新读取并提取，逐块和逐条目与重排工作区比较后才原子提升。最终工作区从实际成品重新提取并绑定新 SHA-256；候选分类和 `citation_links` 不盲目继承，须重新执行 `prepare`、分类和证据补齐。验证失败时不提升临时输出。

若输出提升后发生后续 I/O 错误，报告会明确 `output_promoted=true` 并返回 2；不得把这种状态写成未生成产物或完整成功。

## 文献库转换

```bash
python3 /skills/weekly-skill/scripts/citation_io.py convert \
  --input /app/work/library.bib --from auto \
  --output /app/output/library.json --to csl-json \
  --report /app/output/conversion_report.json
```

`--from` 和 `--to` 可显式使用 `bibtex`、`ris`、`csl-json`。输出记录和作者保持输入顺序；合法且唯一的 BibTeX key 或 CSL `id` 保留，其他 ID 由完整原始记录的内容哈希确定，完全相同的记录使用确定性序号后缀。

保守映射包括文献类型、题名、作者、出版年、DOI、PMID、arXiv、刊名或会议名、卷、期、页码和文章号。作者空格形式不猜测拆分，文章号不转成页码，在线或访问日期不替代正式出版日期。BibTeX 宏与拼接不展开；冲突标识符不相互覆盖。RIS 值中的标签样续行和单独 CR 会被拒绝，防止注入新记录。

每个未映射、重复或目标格式不能表示的值均保留在 `conversion_report.json`，包括原字段、原值、原因、原始记录和来源定位。目标文件与报告共同构成转换交付；不能仅凭目标文件声称无损。

可选严格模式：

```bash
python3 /skills/weekly-skill/scripts/citation_io.py convert \
  --input /app/work/library.ris --from ris \
  --output /app/output/library.bib --to bibtex \
  --report /app/output/conversion_report.json --require-lossless
```

存在未表示字段时仍生成目标文件和报告，但退出 2。语法转换不证明元数据真实、不证明重复记录是同一研究，也不证明满足目标期刊样式。

## 退出码与文件保护

- `0`：请求的输出已生成，相应结构检查通过；语义任务仍需人工复核。
- `1`：输入、解析、路径、源跨度或验证错误阻止有效输出；保护原稿和已有输出。
- `2`：已生成产物但存在严格损失警告，或输出提升后发生明确的后续错误；读取报告确定实际状态。

所有输入、输出和报告路径必须可区分。脚本使用解析后的真实路径和现有文件身份检查防止别名覆盖；任何失败报告均不得写入原稿、工作区、案例或文献库。所有输出使用显式路径和同目录原子写入，禁止原地覆盖输入。

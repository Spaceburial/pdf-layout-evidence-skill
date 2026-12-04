# 文献总结与结构化笔记：方法、复现与验证

## 交付范围

本目录对应 Challenge `product-arena-06-6d8cf72b`。可加载 Skill 位于 `literature-evidence-notes/`，正式 ZIP 只包含该目录中的 `SKILL.md`、`GITHUB_URL.txt`、`references/NOTE_CONTRACT.md` 和 `scripts/paper_notes.py`。其余文件用于公开验证，不进入正式运行包。

当前提交包 `v3.0.1-github-url` 仅将 `GITHUB_URL.txt` 修正为直接包含 `SKILL.md` 的本目录；科学工作流仍为 `v3.0-contract-fidelity`，其余三个运行文件未变。该工作流恢复完整章节、论文卡片和知识点的默认结构，并修复原合同语义与证据摘录问题：

- `notes_path` 独立记录主笔记路径；`notes_markdown` 默认包含完整 Markdown 正文，只有原合同明确写“路径/path”时才填路径。
- `render` 确定性同步 `notes.md` 与 `result.json`；正文模式下审计要求二者逐字一致，路径模式下要求两个路径一致。
- 同一摘录支持多个论断时，必须覆盖其关键数值、条件与结论；审计会警告论断数值未出现在关联文本摘录中的情况。

## 方法参考及采用边界

- GROBID 的公开文档展示了布局 token、页块和原始 PDF 坐标之间的同步关系。本工作仅借鉴“保留物理页与可定位块”的原则，没有复制代码，也不依赖 GROBID 服务。 [GROBID 原理](https://grobid.readthedocs.io/en/latest/Principles/) [GROBID 坐标](https://grobid.readthedocs.io/en/latest/Coordinates-in-PDF/) [Apache-2.0](https://raw.githubusercontent.com/kermitt2/grobid/master/LICENSE)
- PaperQA2 的公开流程将证据收集、上下文摘要和最终回答分开，并保留页码引用。本工作借鉴证据先行的组织方式，不集成其模型、嵌入、在线元数据服务或代码。 [PaperQA2](https://github.com/Future-House/paper-qa) [Apache-2.0](https://raw.githubusercontent.com/Future-House/paper-qa/main/LICENSE)
- 为遵守 900 秒与 64 次请求的运行预算，正式包只使用 Python 标准库和已有 `pdftotext`；工具缺失时回退到 Agent 已有的 PDF/OCR 阅读路径。Agent 只创作结构化科学内容，`relink` 与 `render` 负责确定性回链、主笔记和内联正文同步。

## 本地复现

需要 Python 3。完整 PDF 索引测试另需 Poppler `pdftotext`；合成回归不需要第三方 Python 包。

```bash
python -m unittest discover -s tests -v
python build_submission.py
python verify_submission.py
```

`verify_submission.py` 为避免覆盖已有验证证据，只接受全新的 `dist/unpacked-v3.0.1` 与 `dist/unpacked-run-v3.0.1` 路径。若需重复验证，应在新的版本化副本中运行，而不是删除历史证据。

最小合成输入、原始合同和结果位于 `fixtures/minimal-*`。完整真实论文示例位于 `fixtures/attention-example-v3/`，原论文 PDF 位于 `fixtures/attention-is-all-you-need.pdf`。它们均为公开示例，不是组织方正式案例答案。

## 已执行验证

- 合成与对抗回归：**48/48 通过**。覆盖合同字段和类型、正文/路径语义、内联正文与文件一致性、旧路径兼容、数值摘录覆盖、双向回链、多论文合并、视觉证据、无索引回退、缺失材料、空壳笔记和异常输入。
- 最小合成示例：`index → relink → render → audit` 全部成功；解包后审计 **338 项通过、无错误**。
- 真实公开论文完整示例：*Attention Is All You Need*，15 页、294 个页块；**26 个章节节点、19 个知识点、45 条来源、74 个回链论断**。独立重跑审计 **4471 项检查、0 错误、0 警告**；`notes_markdown` 与 `notes.md` 逐字一致。
- 示例保留同一 PDF 中英法 BLEU 的内部差异：摘要/表 2 为 41.8，机器翻译正文为 41.0，不擅自统一。附录可视化仅依据抽取文本和图注，未冒充图像像素级视觉证据。
- v3.0 正式 ZIP：4 个 UTF-8/LF 文本文件，总计 71,712 bytes；v3.0.1 仅修正 GitHub 目录链接，总计 71,738 bytes。两版均通过 ZIP CRC、成员 allowlist、无软链接、无私有路径和凭据模式检查。

## 正式结果与版本边界

- `v1.0-evidence-backlinks`：attempt `133086`，正式成绩 **59.6667/100**。
- `v2.0-core-first`：attempt `137284`，正式成绩 **59.3333/100**；降低扩展结构严格度没有形成可见提升。另一个同包 attempt `134460` 长期停留在队列，不作为有效成绩。
- `v3.0-contract-fidelity`：attempt `138569`，正式成绩 **70.3333/100**。平台复核确认未加 GitHub 分，原因是 `GITHUB_URL.txt` 指向不含 `SKILL.md` 的父目录。
- `v3.0.1-github-url`：只修正上述链接并重新上传至同一 attempt `138569`，不创建新 attempt，不改变科学内容或脚本。

本地测试证明已测接口与代码路径，不代替平台评分。未访问组织方固定案例、白板或基础 Agent 输出，也未执行同预算基础 Agent 对照，因此不宣称公平相对增益。真实论文示例覆盖全文文本、章节结构和来源回链，但不等于逐页视觉完整性验证或训练复现。

# 文献总结与结构化笔记：方法、复现与验证

## 交付范围

本目录对应 Challenge `product-arena-06-6d8cf72b`。可加载 Skill 位于 `literature-evidence-notes/`，正式 ZIP 只包含该目录中的 `SKILL.md`、`GITHUB_URL.txt`、`references/NOTE_CONTRACT.md` 和 `scripts/paper_notes.py`。其余文件用于公开验证，不进入正式运行包。

当前版本 `v2.0-core-first` 采用核心交付优先：先形成可读 `notes.md` 和最小合法 `result.json`，覆盖原文章节清单、研究问题、数据/材料、方法条件、发现、结论、作者限制和证据来源；独立知识点、逐节 NoteItem、别名标签与完整变更流水账不再阻塞核心完成。关键论断仍通过页块或 `evidence_id` 回链，未报告、推断、不确定和部分完成分别标记。

## 方法参考及采用边界

- GROBID 的公开文档展示了布局 token、页块和原始 PDF 坐标之间的同步关系。本工作仅借鉴“保留物理页与可定位块”的原则，没有复制代码，也不依赖 GROBID 服务。 [GROBID 原理](https://grobid.readthedocs.io/en/latest/Principles/) [GROBID 坐标](https://grobid.readthedocs.io/en/latest/Coordinates-in-PDF/) [Apache-2.0](https://raw.githubusercontent.com/kermitt2/grobid/master/LICENSE)
- PaperQA2 的公开流程将证据收集、上下文摘要和最终回答分开，并保留页码引用。本工作借鉴证据先行的组织方式，不集成其模型、嵌入、在线元数据服务或代码。 [PaperQA2](https://github.com/Future-House/paper-qa) [Apache-2.0](https://raw.githubusercontent.com/Future-House/paper-qa/main/LICENSE)
- 为遵守 900 秒与 64 次请求的运行预算，正式包只使用 Python 标准库和已有 `pdftotext`；工具缺失时回退到 Agent 已有的 PDF/OCR 阅读路径。Agent 只维护条目到来源的锚点，`relink` 确定性派生反向 `supports`，减少重复维护；`render` 仅在 JSON-first 路径生成一次主笔记。

## 本地复现

需要 Python 3。完整 PDF 索引测试另需 Poppler `pdftotext`；合成回归不需要第三方 Python 包。

```bash
python -m unittest discover -s tests -v
python build_submission.py
python verify_submission.py
```

`verify_submission.py` 为避免覆盖已有验证证据，只接受全新的 `dist/unpacked-v2.0` 与 `dist/unpacked-run-v2.0` 路径。若需重复验证，应在新的版本化副本中运行，而不是删除历史证据。

最小合成输入、原始合同和完整核心结果位于 `fixtures/`。它们是明确标注的接口示例，不是正式案例答案。

## 已执行验证

- 合成与对抗回归：**43/43 通过**。除原始合同、回链、多来源、视觉证据、异常输入等检查外，新增轻量核心成功、章节级自动回链、缺摘要/锚点失败、手工笔记不强制内部 ID，以及核心科学字段不可省略。
- 文档核心示例：`index → relink → render → audit` 全部成功；9 个核心论断、3 条来源均完成回链，最终审计 **330 项检查通过、无错误**。
- 真实公开论文检查：对 Vaswani 等人的 *Attention Is All You Need* PDF 成功建立 **15 个物理页、294 个页块**的索引；从无关工作目录调用成功。首页渲染图与抽取文本中的题名、作者、摘要和 28.4/41.8 BLEU 数值一致。 [论文 PDF](https://arxiv.org/pdf/1706.03762)
- v2.0 正式 ZIP：4 个 UTF-8/LF 文本文件，总计 69,352 bytes；ZIP CRC、成员 allowlist、无软链接、无私有路径和凭据模式检查通过；解包后核心流程再次通过 330 项审计。

## 正式结果与版本边界

- `v1.0-evidence-backlinks`：attempt `133086`，正式成绩 **59.6667/100**，`final/completed/scoreIsFinal=true`。平台仅提供总分与通用 partial-credit 评语，没有案例级或维度级反馈。
- `v2.0-core-first` 是针对“扩展结构可能挤占核心阅读与写作预算”的单变量候选；该因果尚未由平台验证，不能从本地测试推断其正式得分。

本地测试只证明已测接口与代码路径，不是平台分数代理。未访问组织方固定案例、白板或基础 Agent 输出，未执行同预算基础 Agent 对照，因此不宣称实际质量、效率或平台分数增益。真实论文检查覆盖全文文本索引和首页视觉抽查，不等于逐页视觉完整性验证；本地渲染曾报告 Symbol/ArialUnicode 显示字体缺失，因此公式和符号页仍需在正式运行中按需视觉复核。

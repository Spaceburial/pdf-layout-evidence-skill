# 文献总结与结构化笔记：方法、复现与验证

## 交付范围

本目录对应 Challenge `product-arena-06-6d8cf72b`。可加载 Skill 位于 `literature-evidence-notes/`，正式 ZIP 只包含该目录中的 `SKILL.md`、`GITHUB_URL.txt`、`references/NOTE_CONTRACT.md` 和 `scripts/paper_notes.py`。其余文件用于公开验证，不进入正式运行包。

该 Skill 将真实论文转化为双层产物：结构化 `result.json` 用于字段比较和机器审计，`notes.md` 用于继续阅读、检索和写作。原文章节清单保留标题、层级、顺序和排除原因；论文卡片、章节条目及知识点通过页块或 `evidence_id` 与来源台账双向回链。未报告、推断、不确定和部分完成分别标记，不能用脚本审计代替科学语义复核。

## 方法参考及采用边界

- GROBID 的公开文档展示了布局 token、页块和原始 PDF 坐标之间的同步关系。本工作仅借鉴“保留物理页与可定位块”的原则，没有复制代码，也不依赖 GROBID 服务。 [GROBID 原理](https://grobid.readthedocs.io/en/latest/Principles/) [GROBID 坐标](https://grobid.readthedocs.io/en/latest/Coordinates-in-PDF/) [Apache-2.0](https://raw.githubusercontent.com/kermitt2/grobid/master/LICENSE)
- PaperQA2 的公开流程将证据收集、上下文摘要和最终回答分开，并保留页码引用。本工作借鉴证据先行的组织方式，不集成其模型、嵌入、在线元数据服务或代码。 [PaperQA2](https://github.com/Future-House/paper-qa) [Apache-2.0](https://raw.githubusercontent.com/Future-House/paper-qa/main/LICENSE)
- 为遵守 900 秒与 64 次请求的运行预算，正式包只使用 Python 标准库和已有 `pdftotext`；工具缺失时回退到 Agent 已有的 PDF/OCR 阅读路径。确定性 `relink` 和 `render` 用于减少手工维护来源回链及重复撰写笔记的开销。

## 本地复现

需要 Python 3。完整 PDF 索引测试另需 Poppler `pdftotext`；合成回归不需要第三方 Python 包。

```bash
python -m unittest discover -s tests -v
python build_submission.py
python verify_submission.py
```

`verify_submission.py` 为避免覆盖已有验证证据，只接受全新的 `dist/unpacked-v1.0` 与 `dist/unpacked-run-v1.0` 路径。若需重复验证，应在新的版本化副本中运行，而不是删除历史证据。

最小合成输入、原始合同和结果片段位于 `fixtures/`。它们是明确标注的接口示例，不是正式案例答案。

## 已执行验证

- 合成与对抗回归：**38/38 通过**。覆盖原始合同字段和类型、同名异类型及可空值回退、重复/未知 ID、空壳笔记、错误摘录、非互反回链、双论文合并、视觉证据、未报告项、未解决章节、无索引回退、缺失材料、1000+ 页块和异常输入结构化报错。
- 文档最小示例：`index → relink → render → audit` 全部成功；最终审计 **100 项检查通过、无错误**。
- 真实公开论文检查：对 Vaswani 等人的 *Attention Is All You Need* PDF 成功建立 **15 个物理页、294 个页块**的索引；从无关工作目录调用成功。首页渲染图与抽取文本中的题名、作者、摘要和 28.4/41.8 BLEU 数值一致。 [论文 PDF](https://arxiv.org/pdf/1706.03762)
- 正式 ZIP：4 个 UTF-8/LF 文本文件，总计 64,165 bytes；ZIP CRC、成员 allowlist、无软链接、无私有路径和凭据模式检查通过；解包后最小流程再次通过 100 项审计。

## 验证边界

本地测试只证明已测接口与代码路径，不是平台分数代理。未访问组织方固定案例、白板或基础 Agent 输出，未执行同预算基础 Agent 对照，因此不宣称实际质量、效率或平台分数增益。真实论文检查覆盖全文文本索引和首页视觉抽查，不等于逐页视觉完整性验证；本地渲染曾报告 Symbol/ArialUnicode 显示字体缺失，因此公式和符号页仍需在正式运行中按需视觉复核。

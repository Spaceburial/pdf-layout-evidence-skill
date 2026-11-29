# PDF Layout Evidence Skill

面向科研 PDF 的可复核版面解析 Skill。核心能力包括多栏阅读顺序、页眉页脚分离、节号—标题合并、图内文字分诊、题注前后表格候选行重建、公式编号与特殊字符保留、零文字层页面 OCR 回退，以及页码—区块—坐标证据链。

## 目录

- `pdf-layout-evidence/`：可编辑 Skill 工作副本，也是正式包内容来源；
- `tests/`：合成 PDF 生成、回归和局部对照脚本；
- `build_submission.py`：明确 allowlist 的正式包构建与验证；
- `SUBMISSION_LEDGER.md`：真实平台提交账本。

## 使用

运行时只需 Python 3.10+ 标准库和 Poppler `pdftotext`/`pdftoppm`；自动 OCR 可选 Tesseract 与对应语言包。完整调用和合同处理见 `pdf-layout-evidence/SKILL.md`，方法及限制见 `pdf-layout-evidence/references/method.md`。

```bash
python3 pdf-layout-evidence/scripts/parse_pdf.py \
  --pdf /path/to/paper.pdf \
  --output-dir /path/to/output \
  --work-dir /path/to/work \
  --ocr auto \
  --render-pages 1
```

输出包括 `document.json`、`document.md` 和 `extraction_audit.json`。所有表格、公式、OCR 与版面候选均需按任务影响进行页面渲染核验；自动输出不能直接视为视觉真值。

## 本地验证

开发测试额外使用 Matplotlib 生成明确标注的合成 PDF，不需要正式案例或网络：

```bash
python3 tests/run_tests.py
python3 tests/benchmark.py
```

当前本地回归为 6/6 通过，覆盖无关目录调用、双栏顺序、章节、表格、特殊字符、结果合同、缺失 PDF、不确定状态和图像型 PDF 的 OCR 不可用回退，并验证 `success` 不得残留初始化占位或空来源。合成对照中，普通 Poppler 文本的六个标记顺序为 `R1,L1,R2,L2,R3,L3`，Skill 为预期的 `L1,L2,L3,R1,R2,R3`；15 对顺序关系准确率分别为 0.60 与 1.00，合成 3×3 表格精确匹配。该结果只描述一个受控合成页面，不是平台成绩或普遍性能结论。

另以 16 页真实双栏开放论文作烟雾测试；第 6 页 Table 1 的 7 个候选行及 10 个主表头列已与页面 PNG 人工核对一致。测试来源为 arXiv:1810.04805；其他页面与表格未因此获得全面正确性证明。[arXiv PDF](https://arxiv.org/pdf/1810.04805)

## 平台实测与版本选择

- `v1.0-candidate`：attempt `125610` 正式得分 **65.6667/100**，为此前最佳版本和保留回退点。
- `v1.1-table-rows`：attempt `125723` 正式得分 **61.6667/100**，相对下降 4.0000，已回滚。该试验只保留表格内部的单单元格分组行；平台没有提供案例级分数，不能对降幅作进一步归因。
- `v2.0-concise-skill`：attempt `125988` 正式得分 **63.6667/100**，相对最佳下降 2.0000，已回滚。该试验仅将主指令从 107 行压缩到 44 行，所有运行资源保持不变。
- `v2.1-optional-tools`：attempt `126206` 正式得分 **65.6667/100**，与 v1.0 并列此前最佳。该试验仅将解析与合同脚本改为按需调用，没有改变算法。
- `v2.2-finalization-contract`：attempt `126406` 正式得分 **66.6667/100**，提高 1.0000。该试验区分自动解析状态与案例完成状态，并拒绝带初始化占位或空来源的 `success`。
- `v2.3-python3-invocation`：attempt `126595` 正式得分 **71.6667/100**，提高 5.0000，为当前最佳。该试验仅将 6 处运行命令改为 `python3`；距离 75 分目标还差 3.3333，不能对总分增幅作案例级归因。
- `v3.0-region-previews`：attempt `126764` 正式得分 **63.6667/100**，相对最佳下降 8.0000，已回滚。局部裁剪的本地正向与失败测试均通过，真实表格图也可读，但未转化为平台得分提升；当前运行包不包含该试验脚本。
- `v3.1-front-matter-boundary`：attempt `126948` 正式得分 **66.3333/100**，相对最佳下降 5.3334，已回滚。该最终实验修复了合成页摘要后正文误标，真实 BERT 首页角色保持不变，但仍未提高平台总分。按用户要求，此后只重提最高分 v2.3，不再开发新变体。
- `final-resubmit-v2.3`：attempt `127098`，job `99563`，使用与 attempt `126595` 完全相同的 bundle。最后已知状态为 `queued`，正式分数为 `null`；用户要求停止监控并结束，因此不参与最佳分数比较。

当前最佳回退资源为 `build/v2.3-attempt-126595.zip`，SHA-256 为 `5fcc24bdc55a093c5894e8b93e29ca922b587ebfa1e6820de911e2d086d26f5c`，与 attempt `126595` 的保存包逐字节一致。所有候选均单独冻结，当前公开运行内容已恢复为该最佳版本；完整版本、轨迹和监控记录见 `SUBMISSION_LEDGER.md` 与 `monitoring_summary.json`。

## 经验总结与下一题

- `OPTIMIZATION_EXPERIENCE.md`：合并上一题 77 分最佳记录与本题全部实验，区分事实、假设和可复用流程。
- `NEXT_SKILL_TASK_PROMPT.md`：可复制到下一对话的新题提示词，包含官方合同核对、验证、发布、提交、监控、单变量优化和停止规则。

## 构建正式包

```bash
python3 build_submission.py --github-url https://github.com/OWNER/REPOSITORY/tree/main/pdf-layout-evidence
```

构建器仅接收 5 个 Skill 文本资源并生成根部 `GITHUB_URL.txt`，检查 UTF-8、LF、frontmatter、相对引用、Python 语法、凭据模式、文件数量与大小、软链接及 ZIP 逐项哈希。测试、缓存、真实论文、正式答案和提交日志不会进入正式包。

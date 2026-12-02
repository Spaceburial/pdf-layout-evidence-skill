---
name: reference-citation-manager
description: 整理真实稿件及其文献库，执行论断级引用插入与校正、编号和交叉引用同步、可解释去重、BibTeX/RIS/CSL-JSON 等格式转换、目标样式排版、DOI/元数据与原文支持核验，并交付可编辑稿和逐条审计记录。用户提到正文引文、参考文献表、引用编号、文献去重、引用格式或正文—文献一致性时使用；普通论文摘要、无稿件和文献库的文献推荐、系统综述检索筛选不适用。
---

# 参考文献与引用管理

以原始稿件、文献库和指定规范为唯一事实边界。完成实际改稿，而非只给建议；每条结论均须能回溯到输入记录或明确标为待确认。

## 输入、调用与输出

1. 依次读取 `/input/task.md`、`/input/case.json` 和实际提供的 `/input/environment/resources.yaml`；bundled 路径相对于 `environment/` 解析。保留原 `case_id`、`output_contract` 的全部字段和类型，在 `/app/work` 处理，在 `/app/output` 交付。
2. 确认稿件、文献库、目标样式、允许改动范围及受众。支持实际材料中的 Word、LaTeX、Markdown、BibTeX、RIS、EndNote、CSL-JSON 和纯文本；不得把标签或文件名当成内容。
3. 先保存可编辑的阶段稿和含诚实状态的 `result.json`，再迭代完善，并为写回、渲染和终检预留时间与请求预算。最终通常包含：修订稿（保留原格式）、同步文献表、`citation_map.json`、`changes.md`、`citation_audit.json`、`result.json`。Office 成果另附真实渲染的 PDF 或 PNG 预览。若任务指定文件名或字段，以任务为准。
4. 两个脚本仅需 Python 3.10+ 标准库，不依赖网络。数值引用使用以下确定性流程；作者—出版年制不得套用数值脚本，应维护稳定 ID、文内键、同年后缀和文献表排序，并执行同等覆盖的人工审计：

```bash
python3 /skills/weekly-skill/scripts/citation_audit.py prepare --input /app/work/citation_workspace.json --output /app/work/prepared.json
```

逐个人工分类 `prepared.json` 中的候选：真实引文设 `is_citation=true`，数组、公式或其他数字标记设 `false`；存在 `null` 时禁止重排。随后执行：

```bash
python3 /skills/weekly-skill/scripts/citation_audit.py renumber --input /app/work/prepared.json --output /app/work/renumbered.json
```

将结果写回真实稿件，更新文献表。`renumber` 会清空旧成品绑定；从最终成品重新提取文本块和可见文献表，绑定新 SHA-256，再次 `prepare`、分类并补齐证据后运行：

```bash
python3 /skills/weekly-skill/scripts/citation_audit.py audit --input /app/work/final_workspace.json --output /app/output/citation_audit.json --require-pass
python3 /skills/weekly-skill/scripts/result_contract.py --case /input/case.json --result /app/output/result.json --output-root /app/output --citation-audit /app/output/citation_audit.json --report /app/work/result-check.json
```

若 `python3` 不存在，检查并使用可用的 `python`；脚本失败时读取错误、修复输入或直接人工完成，不得跳过终稿核验。非数值制由人工审计时不向结果检查器传 `--citation-audit`，须在结果中记录手工检查范围。工作区结构见 [审计格式](references/audit-format.md)，完整合成调用见 [最小示例](references/minimal-example.md)，方法边界见 [核验与格式方法](references/methods.md)。

## 执行顺序

### 1. 固定来源与原稿基线

- 枚举实际文件并记录路径、角色、SHA-256、可读性和来源定位；原件只读，工作副本可编辑。损坏、缺件和不可解析分别记录。
- 按真实阅读顺序建立稳定的 `block_id`，覆盖全部要求的章节、摘要、图表题注、表格注、脚注/尾注、附录及交叉引用；将可见参考文献表与正文引用区分开。公式、代码、数组等区域使用排除跨度或关闭该块解析。
- 保存原始段落、引文标记、文献条目和格式快照。不得为便于处理而把 Word 等格式静默降级为纯文本。

### 2. 建立文献主记录

为每条原始记录分配永久 `reference_id`，保存原始字段、来源文件与记录定位。规范化 DOI、PMID、arXiv ID 时保留原值；作者保持顺序，未知字段留空。另设 `canonical_id`、别名和合并依据，不能以数组下标或显示编号作为身份。可见文献表用 `bibliography_entries` 单独登记，并与主记录稳定 ID 和编号一致。

### 3. 逐论断选择并定位引用

- 先确定需要外部来源的具体论断、数据、定义、方法或优先权陈述，再选择真正支持它的来源。引用紧随所支撑的句或从句，不默认堆在段末、题注附近或一整段之后。
- 一句多引时为每篇文献分别记录 `support`、不同 `role` 和一段或多段原文证据；多句一引时确保引文覆盖范围无歧义。不得为了覆盖率添加无关文献，也不得把“主题相近”写成“结论受支持”。
- 每个真实引用点记录 `occurrence_id`、原论断和逐文献评估。支持类型区分直接、部分、背景、矛盾、无支持和未核验。只有题录或摘要可用时，不声称已核验全文结论。

### 4. 去重与版本归并

- 规范化 DOI、PMID、arXiv ID 完全相同是强重复证据；规范化题名＋第一作者＋年份仅生成候选，不能单独触发合并。不同 DOI 的标点或版本差异不得被不可逆清洗掉。
- 中英文题名、数据库字段差异可结合原始全文和元数据核验；预印本—正式版、会议—期刊扩展版必须有明确版本关系和范围判断，不得把不同研究自动合并。
- 选定保留记录时逐字段保留来源，冲突不静默覆盖。所有旧键和旧编号保留为别名并指向 `canonical_id`；合并理由、证据和受影响引用点写入 `changes.md`。

### 5. 同步编号、列表与格式

- 数值制按全部已批准文本块的首次出现顺序计算一次“稳定 ID—旧号—新号”映射，以整标记跨度一次性应用，禁止逐号循环替换造成 `1→2、2→1` 连锁错误。同步正文、可见文献表、图表注、脚注/尾注和附录。
- 按目标规范处理多引排序、连续区间、括号/上标和标点前后位置；脚本保留已有上标包装并重新解析新标记，若引用身份改变则拒绝输出。作者—出版年制处理同年后缀、消歧和文末排序。
- 严格使用任务指定样式及其版本。可用 citeproc/CSL 时记录样式 ID、来源和版本；不可用时按明确规则排版并标注限制，不把近似结果称为完全符合。GB/T 7714—2015、APA 7、IEEE 等不得互相套用标点、作者截断或文献类型规则。
- 格式转换保留 DOI、卷期页/文章号、文献类型、作者顺序、标题大小写保护和未映射原字段；缺失字段按原合同类型留空并列入人工确认，不编造。

### 6. 核验真实性与论断匹配

优先用 DOI 注册机构记录、出版者页面和实际全文交叉核验，保存查询端点、查询时间、返回记录定位和逐字段比较。DOI 可解析仅证明注册记录存在；还须比对题名、作者、年份、所给标识符和版本，并单独判断正文论断是否受原文支持。网络失败、无全文、元数据冲突和内容不支持分别标为未核验、待确认或错误，不能统一写成 verified。

### 7. 写回、渲染与终稿审计

- 将变更应用到可编辑原格式，保护非目标正文、样式、书签、域和链接；必要时刷新引用域。Office 输出实际渲染并检查引用换行、上标、文献表分页和乱码，不只验证文件可打开。
- 从最终稿重新生成工作区并运行 `audit`。检查候选均已分类、每个真实引用点有逐文献证据映射、所有标记可解析、完整文献表编号连续且符合首现顺序、可见列表无双号/孤立项、别名均归并、元数据错配已解决；绑定并核验最终成品 SHA-256。比较原稿与终稿，非目标内容不得丢失。
- 相同输入重复运行应得到相同文本、稳定 ID 对应和审计结果。脚本退出码不证明语义正确，须回到原文复核全部高风险引用及剩余候选。

## 结果状态与异常

`result.json` 最后更新，包含 `artifacts`、来源、`uncertainty`、`change_records` 和运行状态；若合同已有同义字段则填入原字段，不改变类型。数值制的结果检查还要求审计 `case_id` 与当前案例一致、实际核验过最终文件哈希，且被审计成品属于已交付 `artifacts`。仅当要求动作全部完成、引用审计通过且结果合同有效时用 `success`；可用但有缺料、未核验或歧义时用 `partial` 并逐项说明影响；无法形成可用主产物时用 `failed`。材料缺失、无法判断、工具失败分别记录，不用空泛免责声明代替定位。`--require-pass` 或结果检查未通过时不得宣称完整成功。

## 最小示例与维护

[最小示例](references/minimal-example.md) 是明确标注的合成输入，不是正式案例或基准答案。本 Skill 不内置论文事实、固定案例答案或白名单文献；新增样式必须记录规范版本和验证样例，新增去重规则必须保留反例与人工确认路径。

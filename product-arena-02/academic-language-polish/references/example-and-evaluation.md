# 合成调用示例、验收表与维护说明

本文件仅用于说明接口和独立复用。以下文本与结果均为**合成示例**，不是平台正式案例、白板、真实实验结果或基准分数。

## 1. 最小调用示例

### 调用方式

> 请使用 `academic-language-polish` 对下面的英文摘要进行语言润色，不改变数据和结论强度。交付完整改稿及逐句修改说明。

### 合成输入

```text
The results proves that the catalyst was stable at 800 °C, and it may be useful for all reactions [2]. Fig. 1 shows the conversion increased from 62% to 71%.
```

文体为期刊摘要；未提供额外术语表。语言润色模式不根据常识削弱 `prove` 或扩大、缩小 `may` 和 `all` 的范围。

### 合成示意输出：完整改稿

```text
The results prove that the catalyst was stable at 800 °C, and it may be useful for all reactions [2]. Fig. 1 shows the conversion increased from 62% to 71%.
```

### 合成示意输出：逐句记录

| source_id | original | revised | change_type | reason | evidence | status |
|---|---|---|---|---|---|---|
| S1.P01.S01 | The results proves that the catalyst was stable at 800 °C, and it may be useful for all reactions [2]. | The results prove that the catalyst was stable at 800 °C, and it may be useful for all reactions [2]. | grammar | 主语 `results` 为复数，将 `proves` 改为 `prove`；温度、引用、可能性和范围不变。 | S1.P01.S01；editing-guide §1、§2 | changed |
| S1.P01.S02 | Fig. 1 shows the conversion increased from 62% to 71%. | Fig. 1 shows the conversion increased from 62% to 71%. | [] | 原句语法完整，省略 `that` 不构成错误；按最小编辑原则保留，数值和图号不变。 | S1.P01.S02；editing-guide §1、§5 | unchanged |

### 合成结构化结果字段

实际运行时先保留 `case.json` 的全部 `output_contract` 字段；以下仅展示无冲突的附加字段形态。

```json
{
  "case_id": "synthetic-demo",
  "status": "success",
  "main_artifact": "polished.md",
  "sources": [
    {"path": "synthetic-input.md", "locator": "S1.P01.S01-S1.P01.S02", "role": "source_text"}
  ],
  "uncertainty": [],
  "change_records": [
    {
      "source_id": "S1.P01.S01",
      "location": "synthetic-input.md / S1.P01",
      "original": "The results proves that the catalyst was stable at 800 °C, and it may be useful for all reactions [2].",
      "revised": "The results prove that the catalyst was stable at 800 °C, and it may be useful for all reactions [2].",
      "change_type": ["grammar"],
      "reason": "主语 results 为复数，将 proves 改为 prove；其余命题保持不变。",
      "evidence": "S1.P01.S01；editing-guide §1、§2",
      "status": "changed"
    },
    {
      "source_id": "S1.P01.S02",
      "location": "synthetic-input.md / S1.P01",
      "original": "Fig. 1 shows the conversion increased from 62% to 71%.",
      "revised": "Fig. 1 shows the conversion increased from 62% to 71%.",
      "change_type": [],
      "reason": "原句语法完整，按最小编辑原则保留。",
      "evidence": "S1.P01.S02；editing-guide §1、§5",
      "status": "unchanged"
    }
  ],
  "coverage": {"total": 2, "changed": 1, "unchanged": 1, "needs_confirmation": 0, "remaining": 0},
  "verification": {"manual_semantic_review": "passed_for_synthetic_example", "deterministic_audit": "not_run"}
}
```

示例完整列出两条内部审计记录，适用于原合同没有句级修改数组的分支；实际任务同样不得省略源句。若原合同已有 `changes` 等数组，则直接按原嵌套合同填写该唯一台账，不再附加上述完整 `change_records`。

## 2. 可复用术语与风格配置

复制 `assets/terminology.csv` 后按实际材料填写。合成条目示例如下，不得带入其他任务：

```csv
concept_id,source_term,target_term,abbreviation,allowed_variants,forbidden_variants,source_locator,note
C001,catalyst,catalyst,,,,synthetic-demo/S1.P01.S01,合成示例；未提供禁用变体
```

可选风格配置使用 JSON；只记录任务明确给出或从材料确认的约束：

```json
{
  "language": "en",
  "genre": "journal_article",
  "audience": "domain_researchers",
  "english_variant": "preserve_source_unless_specified",
  "claim_strength": "preserve",
  "structure": "preserve",
  "word_limit": null,
  "custom_rules": []
}
```

未知值使用 `null` 或空数组，不编造期刊、作者偏好或字数限制。

## 3. 可选审计脚本

脚本需要 Python 3.10 或更高版本，仅使用标准库，不需要网络或模型调用。将 `<skill-dir>` 替换为本 Skill 的安装目录，所有输入输出路径显式指定：

```bash
python3 <skill-dir>/scripts/polish_audit.py \
  --source <source-file> \
  --revised <polished-file> \
  --case <case.json> \
  --result <result.json> \
  --glossary <filled-terminology.csv> \
  --report <qa_report.json>
```

`--glossary` 可省略。退出码 `0` 表示所执行的确定性检查未发现错误，`1` 表示输入、编码或 JSON/CSV 读取失败，`2` 表示存在合同或保护项错误。警告和零错误都不证明语义等价、语法完全正确或平台得分。

## 4. 独立验收与公平比较

对自己的稿件可采用以下 0—2 分验收表：`0=未满足`、`1=部分满足`、`2=满足且可定位证据`。它是复用工具，不是官方评分换算公式。

| 检查项 | 验收证据 |
|---|---|
| 范围完整 | 指定章节和源句 ID 均有最终处置，无静默遗漏 |
| 语言正确 | 语法、搭配、标点和句法问题被具体修正 |
| 文体贴合 | 受众、语域、篇幅和格式符合任务约束 |
| 术语一致 | 概念、译法、缩写和符号有全篇回扫记录 |
| 语义守恒 | 条件、否定、因果、比较和限定强度经逐句复核 |
| 事实守恒 | 数字、单位、引用和图表指向可回溯 |
| 修改可核验 | 每处有原文、改文、类型、理由和证据 |
| 异常诚实 | 材料缺失、无法判断、工具失败和部分完成分别记录 |

比较基础 Agent、通用写作工具、翻译工具或人工润色时，必须提供相同原文、术语表、风格规则、编辑授权和验收标准。可采用隐藏方法名称的随机顺序盲评，并保留评分人对具体句跨度的判断。不得把文本相似度当作语义正确率，不得在未实际执行比较时声称相对增益。

## 5. 适用范围、限制与维护

本 Skill 面向已有科研文本的语言级修改和有材料依据的改写，不替代科学审查、统计复核、参考文献核验或作者最终决定。确定性脚本只能发现部分表面不变量差异，不能证明语义保持；无法读取的输入和未运行的检查必须保留为明确限制。

维护时保持领域中立，不加入固定案例答案、特定论文事实或强制外部依赖。修改输出字段、术语表列或脚本参数时，应同步更新本合成示例、`SKILL.md` 和合成回归测试；任何自述提升都需要相同输入下的实际对照记录。

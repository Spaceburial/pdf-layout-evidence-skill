# 方法、接口与维护说明

## 1. 适用范围与依赖

本 Skill 面向已有或新建科研 LaTeX 工程的可复核修改与构建，不验证数学证明、实验真实性或文献观点本身。纯语言润色、Typst、无工程的语法问答不触发完整流程。

运行依赖分为三层：

1. `scripts/latex_audit.py`：Python 3.10+，仅标准库；无网络、无第三方包、无自动写源码行为。
2. 实际构建：案例指定的 TeX 发行版、引擎、模板及 BibTeX/Biber；`latexmk` 可用时负责依赖分析和必要重跑。任务指定或明确允许时也可使用 Tectonic 的自动文献后端与重跑机制。Skill 不捆绑 TeX 发行版，不静默联网安装宏包或字体。
3. 视觉终验：案例提供的 PDF render 工具，或 Poppler `pdftoppm`/`pdftotext`；不可用时保留源码和日志结果，并明确标记未完成视觉核验。

在普通本地环境可安装 TeX Live 或 MiKTeX 后使用相同流程；正式评测中优先采用 `environment/resources.yaml` 声明的 pinned 路径。依赖版本必须来自实际 `--version`、类/宏包文件或资源清单，不能用本文档版本替代案例版本。

## 2. 审计器接口

```text
python3 scripts/latex_audit.py --main MAIN.tex --project-root PROJECT \
  [--log BUILD.log] [--log BIB.blg] [--baseline EARLIER.json] \
  [--overfull-threshold 5.0] --output AUDIT.json
```

- 所有输入均显式给出；项目根目录默认是主文件父目录。为避免误读，递归源码和参考文献只读取项目根目录内文件。
- 正常完成审计时退出码为 0，即使发现 LaTeX 错误；主文件不存在、显式输入不可读、参数矛盾、输出覆盖输入或基线不兼容时退出码非 0。可读主文件伴随日志读取失败时仍尽量写出 `audit_status="incomplete"` 的部分报告；`summary.operational_errors` 记录操作错误数。
- 输出 `sources`、`bibliographies` 和 `logs` 的路径、字节数及 SHA-256；`findings` 保留严重度、规则码、文件、源行、日志行、键和原始证据。为避免长日志淹没主任务，最多展示 400 条，`findings_omitted` 记录省略数。
- `summary.by_code` 是完整诊断计数；`errors/warnings/info` 只描述审计发现，不是案例运行状态。
- `--baseline` 生成计数差异、新增和消失的诊断指纹。行号变化不直接构成新诊断，数字差异在指纹中归一化；该比较不是科学正确率或平台得分。
- `--overfull-threshold` 默认 5 pt，仅将较严重溢出标为 `overfull_box_review`；阈值不是通用排版合格线，仍须检查实际页面。

### 静态规则边界

解析前屏蔽注释、常见 verbatim/listing/minted 环境和行内 `verb`，保留原始行号。随后检查：

- `input/include` 和普通参考文献路径按文档约定的构建工作目录，即项目根目录解析；`import` 等非普通命令须另行分析。检查缺失目标、绝对路径和项目边界；
- `includegraphics` 按项目根目录及全局 `graphicspath` 检查常见 PDF/PNG/JPEG/EPS 目标；
- `label` 与常见 `ref/eqref/cref` 系列、重复标签和未解析键；
- 常见 cite 系列、`bibliography/addbibresource`、BibTeX 条目和重复键；
- 单文件 `begin/end` 环境配对。

该解析器不展开宏，不完整模拟 TeX 条件分支，也不解析所有自定义引用命令。使用 `xr` 时，本地未找到的标签标为 `external_reference_unverified`，须由实际编译确认。环境配对按单文件进行，跨文件非常规配对需人工判断。 Latin-1 回退只用于读取并产生警告，不悄然改写原文件编码。

### 日志规则边界

优先识别 `-file-line-error` 产生的 `file:line:message`，也读取 `!` 错误及邻近 `l.N` 行号、未定义引用/引文、rerun、overfull、missing character 和 `Output written on`。Biber 的 `ERROR/WARN -` 与 BibTeX 的 `Warning--`、常见 `I ...` 错误及 `line N of file` 定位单独分类；多个 PDF 输出记录只保留最后一个。日志换行、宏包装和自定义宏包会影响归因，因此必须打开原始日志和源文件上下文复核。`Output written on` 只证明日志声称写出 PDF，不能排除旧文件、后续错误或科学内容错误。

## 3. 根因分类与安全回退

| 类别 | 需要确认的证据 | 禁止的伪修复 |
|---|---|---|
| 工具缺失或权限不足 | 可执行文件实际路径、版本、退出码、权限错误 | 把工具缺失写成源码编译失败，或把静态检查写成编译通过 |
| 类/宏包/字体缺失 | `kpsewhich`、资源文件树、字体发现和日志中的准确名称 | 空宏 stub、删除必需包、无依据替换模板或字体 |
| 语法与环境 | `file:line`、邻近 `l.N`、括号/环境及宏定义上下文 | 全局删命令、注释整段正文、只处理最后一条级联错误 |
| 数学内容 | 原材料公式、符号表、正文定义、编号与引用 | 为排版擅自改运算符、上下标、条件或数值 |
| 表格与浮动体 | 原始表格逐格内容、列说明、模板允许环境、渲染页 | 改数值凑齐、以缩放隐藏溢出、丢失跨页表头 |
| 引用与文献 | label/cite/BibTeX 键、样式、后端、`.log/.blg` | 编造条目或 DOI、用静态相似度替代来源核验、为消除未定义警告而删除原句 |
| 不收敛 | 相邻轮次日志、aux/bbl 变化、反复变化的标签 | 仅增加固定轮次后宣称收敛 |

当一次修改使构建恶化时，恢复到该修改前的已哈希工作副本，保留失败日志，再依据新证据处理。不得为保持表面“成功”而删除失败记录。900 秒或请求预算接近上限时，优先冻结满足任务要求的可编辑主工程，从交付源码完成一次全新终验，并把新 PDF、日志和诚实 `result.json` 保存到 `/app/output`，再补充辅助证据。

## 4. 交付自查与比较

最终复核按以下顺序进行：

1. **合同**：`case_id`、原始 `output_contract` 字段/类型/文件名和指定改动逐项存在。
2. **可维护源码**：相对路径有效，本地类/宏包/bib/图完整，无私人路径、缓存依赖和空宏伪修复。
3. **任务与科学保真**：受众、文体、双语、篇幅、结构和格式逐项满足；数字、单位、符号、公式、表格、图题和引文能回到原材料定位；冲突与未知没有被填造。
4. **构建与交付**：从交付目录的全新构建实际退出 0，后端和轮次已记录，最终日志无未解决错误或 rerun 要求；本次 PDF 已复制到 `/app/output` 的合同路径，复制前后 SHA-256 相同，最终引擎与后端日志也保存在 `/app/output`。
5. **视觉与引用**：渲染改动页，检查编号、引用、表格宽度、公式断行、字体和裁切；检查范围可追溯。
6. **证据一致性**：`result.json` 中产物均存在且哈希匹配；初始/最终审计、日志、命令、修改记录与最终源码属于同一版本。
7. **状态**：有未解决材料、编译、合同或必要核验缺口时使用 `partial`，不得用空泛免责声明代替具体限制。

平台自行完成基础 Agent 与 Skill Agent 的公平对照。本 Skill 的可选初始/最终差异只用于绑定本次工作前后的诊断，不能替代平台对照，也不宣称固定分数增益。

## 5. 公开方法参考与复用边界

- `latexmk` 文档（读取版本 4.90，2026-11-25，GPL-2.0）说明其依据 `.fls/.log/.aux` 自动判断依赖、重跑及 BibTeX/Biber；本 Skill 采用这一构建原则，但未复制其代码，也不捆绑该软件。<https://ctan.org/tex-archive/support/latexmk?lang=en>
- TeXLogParser（MIT）提示使用 `-file-line-error`、完整日志和启发式解析边界；本检查器为独立的标准库实现，未引入 Ruby 依赖或复制其代码。<https://github.com/reitzig/texlogparser>
- 公开 `compile-latex` Skill（仓库 MIT）提供了引擎/文献后端识别和构建前后差异的流程参考；本 Skill 不复制其脚本，不采用私人同步目录或图形自动改写流程。<https://github.com/ericluo04/claude-academic-workflow>

## 6. 维护

修改规则时至少保留一个正向工程、一个缺失输入、一个信息不足场景、一个附近不触发请求，并加入能复现该缺陷的畸形日志/连续操作反例。运行脚本回归、从无关目录调用、正式 ZIP 解包后重跑；本地通过不等于正式案例得分。维护者应在公开源码中同步更新测试和真实提交账本，不把合成示例写成官方案例。

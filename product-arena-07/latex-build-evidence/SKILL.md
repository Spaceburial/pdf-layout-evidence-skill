---
name: latex-build-evidence
description: 用于科研 LaTeX 工程的模板适配、公式/表格/引用修订、编译失败诊断和可重复构建；当任务需要交付可编辑 .tex、定位 file:line 根因并保留来源与构建证据时使用。不用于纯文本润色、Typst、仅解释 LaTeX 语法而不处理工程，或没有材料却要求补造科研事实的请求。
---

# LaTeX 可复核构建与最小修复

## 目标与边界

围绕一个明确闭环工作：**读取真实工程与事实材料 → 保存初始证据 → 完成指定修改 → 定位并最小修复 → 从交付源码重新构建 → 交付可编辑工程、PDF 和结构化证据**。编译退出码、静态检查和 PDF 存在分别证明不同事实，任何一项均不能单独证明任务正确。

优先遵守任务指定模板、TeX 发行版、引擎、命令、轮次、文件名和 `output_contract`。不得为通过编译而替换模板、删去科学内容、伪造宏/文献/字体、隐藏错误或把旧 PDF 当作新产物。无需 LaTeX 的普通写作和 Typst 任务不套用本流程。

## 输入、路径与早期交付

1. 完整读取 `/input/task.md`、`/input/case.json` 和实际材料。若存在 `/input/environment/resources.yaml`，其中 bundled 路径相对于该 `environment/` 目录解析；使用其中声明的 pinned 工具路径，不凭资源名称猜测内容。
2. 保留原始 `case_id` 及 `output_contract` 的每个字段、原始类型和指定路径。具体交付名以案例合同为先；未指定时采用：
   - `/app/output/project/`：完整可编辑工程，含 `.tex`、`.bib`、本地 `.cls/.sty`、图和其他构建必需文件；
   - `/app/output/project/<main>.pdf`：由本次最终源码实际生成的 PDF；
   - `/app/output/evidence/`：初始/最终日志、审计和 `build-record.json`；
   - `/app/output/result.json`：主结果、状态、来源、修改、构建和不确定性。
3. 在 `/app/work/` 复制并修改工程，不直接改写 `/input/`。全程受 64 次模型请求和 900 秒运行预算约束：先完成可交付主工程，再做非必要增强；最后必须保留一次全新终验和合同核验的时间，同一失败策略连续两次无效即停止重复。读完合同即原子写出诚实的 `result.json`：`status="partial"`，只列已经存在的产物，并记录当前缺口。每次得到可用版本即更新；最后以临时文件替换，避免中断留下半个 JSON。
4. 主文件判定顺序：案例显式指定 → 模板/构建配置 → 唯一含 `\documentclass` 的入口。存在多个候选时依据 `\input` 关系和任务范围选择，并在 `uncertainty` 记录剩余歧义；不得仅按文件名猜测。

## 依赖与确定性检查

`scripts/latex_audit.py` 仅需 Python 3.10+ 标准库，不修改源码、不访问网络。`$SKILL_DIR` 表示已加载 Skill 目录（官方镜像为 `/skills/weekly-skill`）；以绝对路径调用，避免依赖当前目录。优先 `python3`，不可用时尝试 `python`。脚本失败不得中断主产物：保存错误，人工完成同等检查，并把该限制写入结果。

在修改前运行静态审计；有初始日志时同时解析：

```bash
python3 "$SKILL_DIR/scripts/latex_audit.py" \
  --main "$PROJECT/main.tex" --project-root "$PROJECT" \
  --output /app/output/evidence/audit-initial.json
# 有日志时追加：--log "$BUILD/main.log"；BibTeX/Biber 日志可重复添加 --log
```

该检查覆盖递归 `input/include`、文件哈希、缺失图/源文件、环境闭合、重复标签、未解析引用/引文、常见日志错误和 overfull box。宏展开、复杂条件和外部 `xr` 引用仍需编译确认；检查器不自动修复，也不把诊断数当作分数。

## 构建与诊断闭环

### 1. 保存初始构建证据

使用独立、全新的 `$BUILD`，避免旧 `.aux/.bbl/.pdf` 造成假成功。记录实际工具路径、`--version` 首行、模板/类/宏包/字体可获得的版本、工作目录、完整命令、每轮退出码、日志哈希和 PDF 哈希；未知版本写 `null` 并说明检查方式，不编造。

任务未规定命令且有 `latexmk` 时，在工程根目录运行与指定引擎对应的命令：

```bash
latexmk -pdf    -interaction=nonstopmode -file-line-error -max-repeat=5 -outdir="$BUILD" main.tex  # pdfLaTeX
latexmk -xelatex -interaction=nonstopmode -file-line-error -max-repeat=5 -outdir="$BUILD" main.tex  # XeLaTeX
# LuaLaTeX 使用 -lualatex；只执行与案例匹配的一条
```

`latexmk` 负责按依赖和引用状态调用引擎及 BibTeX/Biber；不要用固定轮次替代其判断，也不要加 `-f` 掩盖失败。无 `latexmk` 但有指定引擎时，使用“引擎 → 所需 biber/bibtex → 引擎 → 引擎”的显式回退，保留每份日志；仍有引用变化时在预算内再运行引擎并复核。引擎选择只依据任务/模板、magic comment 和实际宏包需求，不能为避错擅换。

### 2. 先完成任务改动，再修根因

建立简洁的逐项映射：`要求或事实 → 原始文件:行/页/表/式 → 修改文件:行 → 验证证据 → 状态`。受众、文体、语言/双语、篇幅、结构和交付格式与公式、表格、引用同为必检要求；编译成功不能替代实际写作或改稿完成。数字、符号、表格单元格、图题、引用和关键论断只能来自实际材料；原始 PDF 与提取文本冲突时渲染原页核对。材料不足不得用领域常识补齐。

对编译错误读取完整 `.log`、报错文件上下文、相关宏定义和宏包加载顺序。优先最早的实质根因，同时检查后续是否存在独立错误；级联症状不逐项盲改。初始与最终构建原则上各一次；中间仅在需要定位独立根因或验证高风险修复时重编译，不为固定流程重复消耗预算。相互独立的错误可在源码证据支持下成组修复，逐项记录，再由交付源码的全新终建统一验证。任务要求的内容修改可先成组完成并逐项核验，不做无依据的全局替换；预算紧张时优先保证主产物和最终终验，而非增加中间轮次。

| 证据类型 | 最小处置原则 |
|---|---|
| 缺 `.cls/.sty`、字体或执行权限 | 用 `kpsewhich`、资源清单和实际字体工具确认；恢复原文件或声明的环境路径。不得伪造宏、删除必需功能或声称已编译。 |
| Undefined control sequence / option clash | 检查拼写、定义作用域、引擎、宏包来源与重复加载；合并所需选项或调整有依据的顺序，不添加空宏 stub。 |
| 缺图、缺子文件、大小写路径错误 | 以工程实际树修复相对路径和文件名；保留目录结构，不硬编码私人绝对路径。 |
| 公式与编号 | 对照原式保留运算、上下标、符号定义和引用意图；按语义选 `align/gather/split` 等环境，标签置于对应编号对象。 |
| 表格与浮动体 | 逐格核对数值、表头、单位和合并关系；用模板支持的 `booktabs/tabularx/longtable` 与合理列宽，避免用 `\resizebox` 缩小来掩盖溢出。 |
| 引用与参考文献 | 核对 label/ref/cite 与真实 `.bib` 条目、样式及后端；解决重复键和未定义键，不重编号或编造 DOI、作者、年份。未定义引用不等于多余内容：优先从原稿标签、邻近公式/图表和真实条目恢复目标；证据不足时保留原句及引用、明确标记 `partial`，不得仅为消除警告而删句。 |
| Overfull、缺字、错误换页 | 定位源行并渲染对应 PDF 页；区分任务相关版式缺陷与无影响提示，记录未解决项。 |

### 3. 从实际交付源码做全新终验

1. 将完整工程复制到 `/app/output/project/`（或合同指定位置），排除缓存、无关日志和私人路径；建立全新的 `/app/work/final-build`，从**该交付目录**执行同一构建命令。最终编译后不得再改源码而不重验。
2. 终建实际退出 0 后，将本次生成的 PDF 复制到 `/app/output/project/<main>.pdf`（或合同指定路径），将最终引擎及 BibTeX/Biber 日志复制到 `/app/output/evidence/`；复制前后 PDF 哈希必须相同。若未生成本次新 PDF，不得复制旧文件凑数，状态保持 `partial` 并记录缺口。所有最终产物须位于 `/app/output`，不能只留在 `/app/work`。
3. 最终审计必须指向交付主文件和已保留的最终日志，并加入初始基线：

```bash
python3 "$SKILL_DIR/scripts/latex_audit.py" \
  --main /app/output/project/main.tex --project-root /app/output/project \
  --log /app/output/evidence/main.log --baseline /app/output/evidence/audit-initial.json \
  --output /app/output/evidence/audit-final.json
```

4. 确认最终引擎退出码为 0、交付 PDF 是本次生成且与终建 PDF 哈希一致，无未解决致命错误/未定义引用/引文/rerun 要求，并审查所有新增警告。从交付 PDF 渲染每个改动页及目录/参考文献页，核对公式、表格、编号、`??`、裁切、缺字和模板必填项；未实际渲染即写“未完成视觉核验”，不能声称无版式问题。
5. `build-record.json` 至少记录初始与最终的工具/模板版本、命令、实际轮次、退出码、日志与产物 SHA-256、PDF 复制前后哈希、静态/日志检查、视觉检查范围及基线差异。字节哈希用于绑定证据，不要求不同 TeX 环境的 PDF 必然逐字节一致。
6. 对照任务逐项勾销，不以辅助审计替代主工程。详细错误分类、回退和自查见 `references/method.md`；接口示例见 `references/minimal-example.md`。

## `result.json` 与完成条件

先满足原始 `output_contract`；若原合同未覆盖以下信息，则补充同名字段，且不得改变原字段类型：

- `case_id`：原始值；`status`：`success`、`partial` 或 `failed`；`main_result`：主产物摘要与入口；
- `artifacts`：实际存在文件的相对 `/app/output/` 路径、类型和 SHA-256，不列计划产物；
- `sources`：每项关键事实/数字/引文的真实输入路径、页/节/表/式或源码行定位；
- `changes`：每处任务改动的原始定位、修改后定位、理由和验证结果，可用统一 diff 加逐项索引；
- `build`：实际引擎、命令、轮次、退出码、日志、初始/最终审计与 PDF 证据；
- `uncertainty`：具体材料缺口、冲突、未确认模板项、未执行检查或环境限制；无则空数组。

仅当指定改动全部完成、模板必填项有依据、交付源码全新编译通过、引用收敛、所需产物齐全且没有未披露不确定性时标记 `success`。任务要求或改动涉及版式时，未完成视觉核验不得标记 `success`；其他情况也须披露实际检查范围。已有可用工程但仍缺材料、编译器、必要核验或所需字段时用 `partial` 并逐项说明；没有可交付主产物或流程无法执行时用 `failed`。工具一次失败但经已记录的回退完成全部验证，不单独迫使最终状态降级。

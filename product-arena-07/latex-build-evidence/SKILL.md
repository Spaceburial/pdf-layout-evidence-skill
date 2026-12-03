---
name: latex-build-evidence
description: 用于基于真实科研材料生成或修改 LaTeX 工程、适配模板、修订公式/表格/引用、诊断编译失败并交付可复核 PDF；需要可编辑 .tex、file:line 根因、来源记录或可重复构建时使用。不用于纯文本润色、Typst、仅解释语法而不处理工程，或补造材料外科研事实。
---

# LaTeX 主产物优先与可复核构建

## 1. 合同、路径与早期交付

1. 完整读取 `/input/task.md`、`/input/case.json` 和全部实际材料。若存在 `/input/environment/resources.yaml`，bundled 路径相对于该 `environment/` 目录；优先使用其中声明的 pinned 工具路径。不得按文件名或领域标签猜内容。
2. 原始 `case_id`、`output_contract` 的全部字段、类型、文件名和指定路径优先于本说明。未指定时使用：`/app/output/project/` 保存完整可编辑工程，`/app/output/evidence/` 保存日志、审计和 `build-record.json`，`/app/output/result.json` 保存结构化结果。
3. 在 `/app/work/` 复制并修改工程，不改写 `/input/`。主文件依次由案例指定、构建配置、唯一 `\documentclass` 入口及 `\input` 关系确定；多个候选的剩余歧义写入 `uncertainty`。
4. 读完合同即写出诚实的 `result.json`（先为 `partial`），并尽早保存完整主稿与配套文件；每次得到可用版本即原子更新。**先保证实际 `.tex` 成果，再完善证据，不让台账或审计替代主产物。** 全程受 64 次模型请求和 900 秒约束，必须预留最终全新构建与合同核验时间。
5. 不换指定模板或引擎，不删科学内容，不伪造宏、字体、文献、数据、工具状态或旧 PDF。材料缺失、运行失败和需要人工确认分别记录，不用空泛免责声明代替具体缺口。

## 2. 先完成真实任务

建立逐项映射：`任务要求或事实 → 原始文件:行/页/表/式 → 修改文件:行 → 验证证据 → 状态`，并至少覆盖：

- **写作与格式**：受众、文体、语言/双语、篇幅、结构、模板必填项及指定改动逐项落实；编译通过不等于写作完成。
- **科学保真**：数字、单位、符号、公式、表格单元格、图题和关键论断只能来自实际材料；PDF 与提取文本冲突时渲染原页核对，材料不足不得用领域常识补齐。
- **公式与表格**：保留运算、上下标、编号和引用意图；逐格核对表头、单位、合并关系与列宽，使用模板支持的环境，不用缩放掩盖溢出。
- **引用**：核对 label/ref/cite、真实 `.bib`、样式和后端。未定义引用不等于多余内容；优先从原稿标签、邻近对象和真实条目恢复目标，证据不足时保留原句及引用并标记 `partial`，不得为消除警告删句或编造 DOI、作者、年份。
- **可维护性**：保留合理子文件结构、本地类/宏包/图和相对路径，不硬编码私人路径，不添加空宏 stub。

任务要求且相互独立的内容修改可成组完成，但必须逐项核验；不做无依据全局替换。

## 3. 按需诊断，避免无效重复构建

1. 记录实际工具路径、`--version` 首行和可获得的模板/类/宏包/字体版本；未知写 `null` 并说明检查方式。
2. 若任务是诊断既有编译失败，先用全新 `/app/work/initial-build` 复现并保存日志；若主要是生成或内容修改，先完成主稿再构建，不为固定流程制造初始失败。除定位独立根因或验证高风险修复外，不增加中间全量构建。
3. 任务未规定命令且有 `latexmk` 时，在工程根目录按指定引擎运行：

```bash
latexmk -pdf     -interaction=nonstopmode -file-line-error -max-repeat=5 -outdir="$BUILD" main.tex
latexmk -xelatex -interaction=nonstopmode -file-line-error -max-repeat=5 -outdir="$BUILD" main.tex
# LuaLaTeX 用 -lualatex；只执行与案例匹配的一条
```

`latexmk` 负责依赖、BibTeX/Biber 和必要重跑，不加 `-f`。任务指定或明确允许 Tectonic 且实际可用时，可运行 `tectonic --untrusted --keep-intermediates --keep-logs --outdir="$BUILD" main.tex`；它会按需执行 BibTeX 和重跑。无 `latexmk` 时也可用指定引擎按“引擎 → 所需文献后端 → 引擎 → 引擎”回退，仍须用日志确认收敛。不得为避错擅换引擎或静默联网安装依赖。

4. 对错误读取完整 `.log`、报错文件上下文、相关宏定义及宏包顺序。优先最早的实质根因，同时检查后续独立错误；缺文件先核对真实工程树、资源清单与 `kpsewhich`，option clash 检查重复加载，缺字与 overfull 必须结合渲染页。每个根因记录 `file:line`、证据、修改和结果；级联症状不逐项盲改，同一失败策略连续两次无效即停止。

## 4. 从交付源码全新终验并保留实际产物

1. 将最终完整工程放入 `/app/output/project/`（或合同位置），建立全新的 `/app/work/final-build`，从**交付目录**运行同一构建命令。终建后不得再改源码而不重验。
2. 实际退出 0 后，把本次 PDF 复制到 `/app/output/project/<main>.pdf`（或合同路径），把最终引擎和 BibTeX/Biber 日志复制到 `/app/output/evidence/`；复制前后 PDF SHA-256 必须一致。没有新 PDF 时不得复制旧文件，状态保持 `partial`。最终产物不能只留在 `/app/work`。
3. 用最终日志确认无致命错误、未定义引用/引文和 rerun 要求，并审查新增警告。任务涉及公式、表格或版式时，从交付 PDF 渲染改动页及目录/参考文献页，检查 `??`、编号、断行、缺字、裁切和模板必填项；未实际渲染就明确写未完成视觉核验。
4. `build-record.json` 记录实际工具/模板版本、工作目录、完整命令、实际轮次、各退出码、日志、初始证据（若执行）、最终源码/PDF 哈希、复制前后 PDF 哈希和视觉检查范围。哈希绑定证据，不要求不同 TeX 环境的 PDF 字节一致。

## 5. 确定性审计（辅助而非主产物）

`scripts/latex_audit.py` 仅需 Python 3.10+ 标准库，不改源码、不联网。`$SKILL_DIR` 是已加载 Skill 目录（官方为 `/skills/weekly-skill`），优先 `python3`，不可用则 `python`。默认对最终交付工程运行一次；若此前保存了初始审计，再加入 `--baseline`：

```bash
python3 "$SKILL_DIR/scripts/latex_audit.py" \
  --main /app/output/project/main.tex --project-root /app/output/project \
  --log /app/output/evidence/main.log --output /app/output/evidence/audit-final.json
# 可选：重复 --log 添加后端日志；有初始审计时添加 --baseline /app/output/evidence/audit-initial.json
```

它检查递归源码、图、参考文献、环境配对、重复/未解析标签与引文、日志错误和 overfull。宏展开、复杂条件、科学正确性和视觉结果仍需实际验证。脚本失败时保存错误并人工完成必要检查，不让辅助工具中断主工程；诊断数量不是平台分数。

## 6. `result.json` 与完成条件

先满足原合同；未覆盖时再补充以下字段且不改变原字段类型：

- `case_id`、`status`、`main_result`；`artifacts` 只列实际存在的 `/app/output` 相对路径、类型和 SHA-256；
- `sources` 给出关键事实/数字/引文的真实输入路径与页/节/表/式或源码行；`changes` 记录原始定位、修改后定位、理由和验证结果；
- `build` 记录实际引擎、命令、轮次、退出码、日志与 PDF 证据；`uncertainty` 列出具体材料缺口、冲突、异常和未执行检查，无则空数组。

仅当指定改动、受众/文体/格式、模板必填项和配套文件均完成，交付源码全新构建通过、引用收敛、所需产物齐全且必要视觉检查完成时标记 `success`。已有可用主工程但仍有材料、编译、合同或必要核验缺口时用 `partial` 并逐项说明；没有可交付主产物时用 `failed`。一次工具失败若经已记录的回退完成全部验证，不单独迫使降级。方法边界与维护见 `references/method.md`，合成调用示例见 `references/minimal-example.md`。

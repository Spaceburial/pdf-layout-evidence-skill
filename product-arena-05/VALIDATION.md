# 本地验证记录

日期：2026-11-30。Challenge：`product-arena-05-64faa4a2`。

## 证据范围

验证仅使用明确标注的合成输入，不包含组织方固定案例、白板、预制答案或他人提交内容。题面与 Runtime contract 来自公开 Challenge API 和 Guide 页面。当前记录不声称已运行官方 DeepSeek Harness，也不声称已经取得平台分数。

## 工作副本回归

执行 `python tests/run_tests.py`，实际通过 12/12 项：

1. frontmatter 仅含 `name` 与 `description`，目录名、资源引用、UTF-8/LF、软链接和凭据扫描通过；
2. 代表性正向任务审计退出码为 0；
3. 材料缺失保持 `partial`，退出码为 0；
4. 配置—日志冲突保持 `partial`，退出码为 0；
5. 已完整披露冲突且写作目标完成时允许 `success`，审计退出码为 0；
6. 缺少原始合同字段时退出码为 1；
7. 来源文件缺失时退出码为 1；
8. 畸形结果 JSON 时退出码为 2；
9. 名为 `title` 的业务字段不会被误判为元数据并漏检；
10. 最终正文引文过期时退出码为 1；
11. 覆盖矩阵引用不存在的确认项时退出码为 1；
12. 显式字段检查不能静默遗漏其他可解析合同字段。

所有 CLI 子测试均从无关工作目录调用。附近不触发提示为“请只润色摘要语言，不核对实验事实”；frontmatter 和主指令均明确排除该场景。实际平台触发效果仍由正式 Harness 验证。

## 正式包与独立解包

正式目录采用 allowlist：`SKILL.md`、`scripts/audit.py`、`references/guide.md`、`GITHUB_URL.txt`。共 4 个 UTF-8 文本文件，总计 34,638 字节；无软链接、缓存、二进制资源、正式答案或凭据。ZIP CRC 和成员集合检查通过。

资源 ZIP：`dist/methods-evidence-writing-v1.0.zip`

ZIP SHA-256：`2f353137ad03104c34547d88eec1cf66187cdf812b7c5b00806edb6d382744e1`

从该 ZIP 解包后，正向合成案例实际输出 `AUDIT PASSED`，合同范围为顶层 6 字段；冲突负例因不存在的确认项引用按预期退出 1。该结果证明解包副本可独立执行上述检查，不等同于平台任务得分。

## v1.1 单变量候选

唯一主要变量为状态语义：区分材料完整性与写作任务完成度。目标产物完整、可用且所有残余缺口均已披露时允许 `success`；请求范围或必需产物本身未完成时使用 `partial`。工作流程、证据 schema 和其他检查不变。

v1.1 合成回归仍为 12/12；ZIP 解包后的正向测试通过，失效确认项引用仍按预期退出 1。

候选 ZIP：`dist/methods-evidence-writing-v1.1.zip`

候选 ZIP SHA-256：`aa763abfe9b1338d1627492fc942329f849615bc0aaa53d67dbb29603e61c442`

v1.0 的正式平台结果为 59.3333/100（attempt 127615，final/completed/scoreIsFinal=true）。v1.1 的正式结果为 58.6667/100（attempt 127670，相同终态条件），未超过基线，因此已回退到 v1.0 的精确运行文件。差值仅 0.6666 分，不作强因果归因。

## v2.0：主稿优先候选

唯一主要变量为减少最终辅助 schema 对主稿的竞争：默认交付目标章节与原始 `result.json`，工作区仍保留事实台账和六类覆盖；`evidence.json` 与严格审计仅在合同要求或主动选择时使用。正文流程明确为证据提纲→连续段落，并加强操作/结果顺序、Methods 内容边界和全稿术语数值一致性。

v2.0 合成回归 12/12；ZIP 解包后的正向测试通过，失效确认项引用仍按预期退出 1。审计脚本与 v1.0 完全相同。

候选 ZIP：`dist/methods-evidence-writing-v2.0.zip`

候选 ZIP SHA-256：`277c705b88b15fdb41b16fafdffde82bf6d9b8856d1ca880db0bde644c349f02`

v2.0 正式结果为 65.6667/100（attempt 127836，final/completed/scoreIsFinal=true），成为新最佳。用户目标为至少 70，因此继续单变量优化。

## v2.1：参数表交付候选

唯一主要变量是补入官方明确要求而此前未落地的参数表：名称、取值、单位、作用对象/阶段、来源五列；逐行区分对象与阶段，未知值进入确认项，每行保留来源与最终位置映射。主稿优先、证据策略、状态语义和审计脚本不变。

工作副本回归 12/12；ZIP 解包正向测试通过、负例按预期退出 1。

候选 ZIP：`dist/methods-evidence-writing-v2.1.zip`

候选 ZIP SHA-256：`f1b1ff42c4fab1a959a9908dd64ca7f50de4d473fe36a99f691c8c40475bfa90`

v2.1 正式结果为 59.6667/100（attempt 127886，final/completed/scoreIsFinal=true），低于 v2.0 的 65.6667，已回退到 v2.0 运行文件；不再强制参数表。

## v3.0：自包含精简包候选

唯一主要变量是运行资源与主指令自包含：用途、输入输出、七步工作流、状态、失败处理和最小合成示例全部进入 `SKILL.md`；正式运行包仅含该文件和 `GITHUB_URL.txt`。可选审计脚本与长参考文件保留在公开开发源码中，但不进入本候选运行包。

工作副本回归 12/12；ZIP 仅两个文件，CRC 通过。解包到合法 `methods-evidence-writing` 目录后，frontmatter、目录名、触发/非触发说明、自包含最小示例、UTF-8/LF、软链接和凭据检查通过。该检查不声称 instruction-only 主稿已经过本地 LLM 评价，正式效果由 Harness 判定。

候选 ZIP：`dist/methods-evidence-writing-v3.0.zip`

候选 ZIP SHA-256：`bed256a687a0111677d4a65beae4b551e006939ec4fda562fec484ee97f8eabf`

v3.0 正式结果为 62/100（attempt 127958，final/completed/scoreIsFinal=true），低于 v2.0 的 65.6667，已回退到完整 v2.0 运行文件。自包含精简策略不保留为最佳。

## v2.2：研究类型自适应候选

唯一主要变量是六类覆盖的跨域映射：保留六类键，但按计算/机器学习、物理/化学/工程、观测/临床研究的实际阶段和术语撰写；仪器、校准、样本、统计与伦理信息只来自材料，未知项进入确认清单。主稿优先、证据策略、状态语义和审计脚本不变。

工作副本回归 12/12；ZIP 解包正向测试通过、负例按预期退出 1。

候选 ZIP：`dist/methods-evidence-writing-v2.2.zip`

候选 ZIP SHA-256：`cf651f4a1cf3ee4ded8f420abbbd986827e7d57af4fd3c3bbf5c519a1bf4b881`

v2.2 正式结果为 66.6667/100（attempt 128000，final/completed/scoreIsFinal=true），成为新最佳；研究类型自适应保留，目标 70 尚未达到。

## v2.3：复现清单候选

唯一主要变量是把已核实复现条件落到最终清单：代码版本、环境、材料记录命令、数据获取、种子、重复和评测条件逐项映射来源；未知项进入确认清单，未执行命令不得写成已运行。主稿优先、跨域覆盖、状态语义和审计脚本不变。

工作副本回归 12/12；ZIP 解包正向测试通过、负例按预期退出 1。

候选 ZIP：`dist/methods-evidence-writing-v2.3.zip`

候选 ZIP SHA-256：`f6c9386ae1bf6e96d3bb1280e0413b5477b4c7c853336ab9602c20f85a038a85`

v2.3 正式结果为 73/100（attempt 128079，job 100458，final/completed/scoreIsFinal=true），达到至少 70 的目标，冻结为最终最佳版本。正式 bundle SHA-256 为 `fdbe751b31903bc4d70e768147ba9fb611702515fe249f3779cf16290caec370`，接收回执一致。

## 工具与限制

Playground CLI 0.1.58 使用官方固定包，包 SHA-256 为 `ac03c8ec2490eeda43d904673e552c364590a523d9a7c370d4383ce5c0694146`。因沙箱禁止 npm 派生安装脚本，直接解包并以 Node.js 运行；`--version` 与 `--help` 已实际通过。Skill 自身审计只使用 Python 3 标准库，无第三方依赖。

本地验证不能覆盖平台固定案例的实际科学内容、官方 Harness 触发与运行表现。v1.0、v1.1、v2.0、v2.1 均已完成正式终态核验，v2.0 是当前最佳回退点；后续候选仍须独立正式验证。

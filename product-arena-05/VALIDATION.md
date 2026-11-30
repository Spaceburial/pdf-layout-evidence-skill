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

## 工具与限制

Playground CLI 0.1.58 使用官方固定包，包 SHA-256 为 `ac03c8ec2490eeda43d904673e552c364590a523d9a7c370d4383ce5c0694146`。因沙箱禁止 npm 派生安装脚本，直接解包并以 Node.js 运行；`--version` 与 `--help` 已实际通过。Skill 自身审计只使用 Python 3 标准库，无第三方依赖。

本地验证不能覆盖平台固定案例的实际科学内容、官方 Harness 触发与运行表现。v1.0 与 v1.1 均已完成正式终态核验；当前公开运行文件回退到分数较高的 v1.0。

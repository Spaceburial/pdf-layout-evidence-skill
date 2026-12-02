# v1.0 本地验证与提交记录

## 范围与证据类型

本记录包含本地合成测试、独立 Agent 合成试跑、公开源码核验、CLI dry-run 和正式提交回执，不包含官方隐藏案例细节。所有合成都明确非官方；本地检查不是平台得分。

## 已执行

- `tests/test_latex_audit.py`：**23/23 通过，0 跳过**。覆盖正向递归工程、缺失输入、重复标签、未定义引用/引文、环境错配、注释与 verbatim、`graphicspath`、BibTeX/Biber 日志、XeTeX 输出、基线差异及重复次数、包含环、项目边界、输出覆盖保护、非有限阈值、无关工作目录和 UTF-8。
- 独立审查后修复了路径解析、后端日志、操作性失败、输出碰撞、基线重复计数和 BibTeX comment 伪条目；最终完整回归再次通过。
- 从资源 ZIP 解包到独立目录，在无关当前目录调用解包后的审计器，合成示例返回 `audit_status=completed`、`undefined_citation=1`、`operational_errors=0`。
- 最终 `playground trace validate`：11 个 JSONL 事件全部可用，`valid=true`。轨迹为脱敏可见对话导出，不是完整 native SciMaster session log。
- 最终 `playground submit --dry-run` 生成 ARM v1.1 bundle；正式 ARM 包含 23 个条目，CRC 无错误，敏感令牌模式扫描为 0，包含顶层 manifest、转换/原生轨迹和 5 个 Skill 输出。
- allowlist 构建：5 个 UTF-8/LF 文本文件，总源文件 51463 字节；无软链接和禁用后缀，资源规模低于官方限制。
- GitHub HTTPS API 在既有仓库新建 `product-arena-07/` 并 fast-forward 到远端 commit `67791249770bb28be62b7281f9606c43fd3d624f`；15 个公开文件均通过匿名 raw URL 的 SHA-256 核验，未覆盖其他题目。

## 独立 Agent 合成试跑

- v1.0 解包包：保留原始 `case_id`、全部合同字段和自定义 `custom_metric`，修复合成粗体命令与表格数值，最终静态审计零错误；因未真实编译而正确输出 `partial`、`pdf=null`。试跑工具最终报告异常，但实际产物完整可读。
- 该试跑暴露了保真风险：Agent 删除了无法解析的 `eq:missing` 引用句。为此在隔离目录准备 v1.1 单变量候选，仅增加“无法确定目标时保留原句与引用并标记 partial”的约束。
- v1.1 候选在相同合成输入下保留原句和引用，修复其余两项，最终仅保留预期未定义引用诊断；Agent 报告 55 项合同/字段检查通过。该候选未单独公开或提交，其保真规则已并入 v2.0。

## 冻结哈希与正式回执

- 资源 ZIP SHA-256：`e886058e5e83d50d81b45a708b812ea5033ba41ac8e544248765b4e96c69cb75`。
- 正式 ARM bundle SHA-256：`7bc7c93dec29cf0444ab279272b3f86635fd19705400ce8723b2fa615e5cb893`。
- 封存 trace SHA-256：`edb86b35b9d87088966723f1bbf3677cb14a34eef9673a117ea07ad398d7aea6`。
- 逐文件 SHA-256 见 `dist/v1.0-final/build-manifest.json`。
- 第一次正式提交：Attempt `132543`，Worker Job `104336`，创建于 `2026-12-01T08:36:18Z`；正式终态为 `final/completed`，正式分数 **58.6667**，当前为已评分最佳与精确回退点。

## 尚未验证

- 获得并通过 npm registry SHA-512 核验的 Tectonic 0.16.9 Windows 可执行文件；实际启动编译后，官方默认宏包 bundle 网络获取失败（退出 101），未生成 PDF。因此真实编译、引用多轮收敛和 PDF 视觉检查未完成，不得把工具启动写成编译通过。
- 未运行组织方三个固定案例的本地副本，第一次正式平台成绩为 **58.6667**（Attempt `132543`，`state=final`、`execStatus=completed`、`scoreIsFinal=true`）。评分日志接口对参赛者返回 HTTP 403，无案例级扣分归因。

## 第二候选 v2.0-delivery-closure

- 结构性修改：显式覆盖受众/文体/双语等要求；未定义引用目标不明时保留原句；减少无诊断价值的中间构建；真实终建后把 PDF 和后端日志复制到 `/app/output`，并核对复制前后 PDF SHA-256。
- 23/23 项完整回归再次通过。
- 独立 Agent 在相同合成错误及新增双语表题要求下完成主产物：粗体命令、1.25 数值、双语表题、原句/引用保留和合同类型均通过检查。无编译器时未生成或声称 PDF，正确保持 `partial`。
- v2.0 资源 ZIP SHA-256：`15a6cb3c13a7911e7dbcf7f2138427aa3634ae78701cf0c9544b547700fcf90e`。本地试跑不能预测正式增分。
- 第二次正式提交：Attempt `133581`、Job `105177`；bundle SHA-256 `537da4bb48f0fc7ca2a69483216031a712d982e3fb7b4362a664bcb7db7ea002`，trace SHA-256 `ae980dd77c02969523250138afa13ba447655123002c12b8c2feb8746edfed6b`。因长期 `queued`，先在同一 Attempt 幂等补传；用户随后明确要求新 Attempt，故以相同原包创建第三次 Attempt `137286`、Job `108464`。三次额度已全部使用，两个 v2.0 Attempt 均待正式终态。

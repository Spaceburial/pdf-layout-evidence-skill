# 提交账本

Challenge：`product-arena-08-3027d350`

Problem：`ARMI:2611.000030v14`

Harness：官方 DeepSeek Harness（题面合同）；平台 attempt 记录中的执行标识以实际返回为准。

模型：当前未从平台记录确认，提交 CLI 使用 `unknown`；Harness 自报为 `scimaster`，不据此推断实际执行模型。

## 尝试记录

| 时间（UTC） | Attempt | Job | 版本/Commit | ARM Bundle SHA-256 | 终态 | 正式分数 | 决策 |
|---|---|---|---|---|---|---|---|
| 2026-11-29 | null | null | v1.0 / `f2a888fba9d2a2199ff35b1a2000eda99c20ec10` | `c1cec5750c1c34527d99be21cd62081b1d31d62639f8bffdb3ef5f968a02590a` | dry_run | null | CLI 轨迹与打包验证通过；不是平台成绩 |
| 2026-11-29T10:06:21Z | 125610 | 98520 | v1.0 / `f2a888fba9d2a2199ff35b1a2000eda99c20ec10` | `c1cec5750c1c34527d99be21cd62081b1d31d62639f8bffdb3ef5f968a02590a` | final | **65.6667** | 2026-11-29T10:30:57Z 完成；当时最佳，保留回退 |
| 2026-11-29T10:44:12Z | 125723 | 98618 | v1.1 / `7a8a9a1258b97b04a5d5dcd7b3f8a286f3201f3f` | `61333e58f228545fe0ec903ee5994c73199484acc535542c49cd8287d5bc2eaf` | final | **61.6667** | 2026-11-29T11:09:38Z 完成；相对下降 4.0000，回滚到 v1.0 |
| 2026-11-29T11:26:47Z | 125988 | 98835 | v2.0 / `40f96a7eb605a90574343f9d21170399198b31b3` | `37b14b7c38acaa6195df9d2a1d2fc53c0668971f53774676f800c4b9fb6b647f` | final | **63.6667** | 2026-11-29T11:54:16Z 完成；相对最佳下降 2.0000，回滚到 v1.0 |
| 2026-11-29T12:04:48Z | 126206 | 98988 | v2.1 / `9526cec110a0c4e5cb12f9ea0043a1354cae77ef` | `09a250d3482da8a411ca51a94af60e4239ca8fee4502a4409d24cb46442e832b` | final | **65.6667** | 2026-11-29T12:31:42Z 完成；并列此前最佳 |
| 2026-11-29T12:40:27Z | 126406 | 99077 | v2.2 / `422e1bc6341697e82ddf901187f0e42c8febfb73` | `7aab4ad5f37a60680e245b84992ba4436613e6c432e99542618ef1735c94e864` | final | **66.6667** | 2026-11-29T13:11:32Z 完成；此前最佳 |
| 2026-11-29T13:16:56Z | 126595 | 99129 | v2.3 / `f23dd6bbd1087c58151af8960dabee99fb8bf67a` | `21b7f0bfc04c63c92900426a4ba24eba837a430699f051547736beae443d186b` | final | **71.6667** | 2026-11-29T13:46:48Z 完成；提高 5.0000，当前最佳，距目标 3.3333 |
| 2026-11-29T14:01:01Z | 126764 | 99281 | v3.0 / `cc0ee60e62bfc398d301fd74a0f595233c02cc01` | `bab8ffb7a561ab26213b82433a51dc7f8b23d2775cbafcf23020f9dea8fd2881` | final | **63.6667** | 2026-11-29T14:26:26Z 完成；下降 8.0000，回滚到 v2.3 |
| 2026-11-29T14:45:07Z | 126948 | 99437 | v3.1 / `e4567b5df3de04053ee1b833a2d123faaa60d139` | `26bb82452bdb44757fad10b00da084ee4fac82d6e3868f139066187348e16d21` | final | **66.3333** | 2026-11-29T15:21:19Z 完成；下降 5.3334，最终实验结束，重提 v2.3 |
| 2026-11-29T15:27:16Z | 127098 | 99563 | final-resubmit-v2.3 / `f23dd6bbd1087c58151af8960dabee99fb8bf67a` | `21b7f0bfc04c63c92900426a4ba24eba837a430699f051547736beae443d186b` | queued（停止监控） | null | 2026-11-29T15:38:30Z 按用户要求结束；最后已知 queued，不宣称正式分数 |

八次正式实验 attempt 均为 `execStatus=completed`、`scoreIsFinal=true`、`harbor_errors=0`；随后的最高分重提单列记录。平台只返回总分和通用评语，未提供案例级分数；因此不把差值归因到具体案例，也不声称已证明全部变化均由单项代码修改造成。

## v1.0（历史回退点）核验

- 已评分源码 commit：`f2a888fba9d2a2199ff35b1a2000eda99c20ec10`。
- 正式资源 ZIP：`build/v1.0-attempt-125610.zip`；SHA-256 `e618c81a8ad41852a5a424603aa998947658d694f2df0b692a88b0ec8b2da15f`；6 个文本文件，未压缩总量 65,632 字节。
- 已评分 ARM bundle：`build/v1.0-attempt-125610-arm.zip`；SHA-256 `c1cec5750c1c34527d99be21cd62081b1d31d62639f8bffdb3ef5f968a02590a`；157,389 字节。
- 轨迹：脱敏可见对话导出，不是完整 native SciMaster session log；11/11 事件通过 CLI 校验。平台 `native_trace/raw_messages.jsonl` SHA-256 为 `0fd2a91f4c39b1e6da44561fa2391d341a6ab3e65211cc123873886a8852d2e5`；规范化 `traces/trace.jsonl` SHA-256 为 `5aa14ab34f21cef17d10ff88bbba3a77794e22bb6395ce2b7226ebb6a8933e6c`；原始脱敏导出 SHA-256 为 `9aad6ea4a3e2db681e644194c37a2df23485b32805a361f71c69d959269dd7de`。
- Bundle 审计：25 个条目；`outputs/` 与 `results/` 无禁用后缀；无凭据模式命中；ZIP CRC 正常。
- 回滚后重新运行 v1.0 原始回归：6/6 通过，2.877 秒；重新构建的资源 ZIP 与 `build/v1.0-attempt-125610.zip` 的 SHA-256 完全一致，即逐字节相同。

## v1.1（未采用）核验

- 单一试验变量：仅保留首个与末个多单元格行之间的单单元格表格行，标为 `single_cell_uncertain`；未自动推断真实跨列。
- 本地依据：v1.0 在真实 Table 2 中遗漏 `Top Leaderboard Systems (Dec 10th, 2018)`、`Published`、`Ours`；v1.1 恢复了这三个候选行。合成表格 4 行精确匹配，原始回归 6/6 通过；这些不是平台分数。
- 正式资源 ZIP：`build/v1.1-attempt-125723.zip`；SHA-256 `a6c56f41acf8be1b62c995b88c45c37e7864c1f6021c5c50a509d731e66633cd`；6 个文本文件，未压缩总量 66,537 字节。
- ARM bundle：`build/v1.1-attempt-125723-arm.zip`；SHA-256 `61333e58f228545fe0ec903ee5994c73199484acc535542c49cd8287d5bc2eaf`；165,836 字节；25 个条目；无禁用输出类型、凭据模式命中或 CRC 错误。
- 轨迹：16/16 事件通过 CLI 校验。平台 native trace SHA-256 为 `4636eb1b8e6c7cc07b08fe4b61595d274d4b71ac5c067c929a401a9788cd1e50`；规范化 trace SHA-256 为 `bce6b56726bb99017b0f89c88ca23cb5884230b4998c1cd002a7081fd64e95a1`；原始脱敏导出 SHA-256 为 `05de4281e14d782c425243cccac45ce4c10d580da750f6999273f8742ae7b506`。
- 从冻结 ZIP 独立运行合成烟雾测试：6 个文件哈希全部匹配，4 行表格完整，`Group A` 保留。正式评分下降后，该版本不再作为当前提交目录内容，但所有回退材料均保留。

## v2.0（未采用）核验

- 单一试验变量：仅把 `SKILL.md` 从 107 行、7,963 字节压缩为 44 行、4,652 字节；解析器、合同工具、方法说明和示例的哈希均与 v1.0 相同。
- 本地原始回归 6/6 通过，2.697 秒；从正式 ZIP 独立运行合成烟雾测试，6 个文件哈希全部匹配，表格结果保持 v1.0 的 3 行。
- 正式资源 ZIP：`build/v2.0-attempt-125988.zip`；SHA-256 `9d162dc33ff62b7d7362f52c0b047ef26a0e785b1216b376b2319d1e0d330182`；6 个文本文件，未压缩总量 62,321 字节。
- ARM bundle：`build/v2.0-attempt-125988-arm.zip`；SHA-256 `37b14b7c38acaa6195df9d2a1d2fc53c0668971f53774676f800c4b9fb6b647f`；158,837 字节；25 个条目；无禁用输出类型、凭据模式命中或 CRC 错误。
- 轨迹：19/19 事件通过 CLI 校验；native 与原始脱敏导出 SHA-256 均为 `4ea6a11d626f6b238fb3740c6082fc6dc8c7edf57ce798854df21c4e8e0f11d6`，规范化 trace SHA-256 为 `329ee5717b0f5a670a79304914c3cc3711a6d47d486a432f3bb4f850193a959b`。
- 正式得分 63.6667，未超过当时的最佳且未达到 75 分目标。源码、两个 ZIP、独立提交目录和轨迹均保留，但当时最佳仍为 v1.0。

## v2.1（并列最佳）核验

- 单一试验变量：从 v1.0 主指令出发，仅将解析器与合同脚本改为按需调用；现有读取工具能准确完成合同时不强制运行脚本，算法与资源不变。
- 本地回归 6/6 通过，2.865 秒。正式资源 ZIP：`build/v2.1-attempt-126206.zip`，SHA-256 `a18fad709dd71331410a09c8a607b20d524ad2b494102f71b3f30a3cb2a6ff03`；6 个文本文件，未压缩总量 66,116 字节。
- ARM bundle：`build/v2.1-attempt-126206-arm.zip`；SHA-256 `09a250d3482da8a411ca51a94af60e4239ca8fee4502a4409d24cb46442e832b`；171,928 字节；25 个条目；无禁用输出类型、凭据模式命中或 CRC 错误。
- 轨迹：24/24 事件通过 CLI 校验；native 与原始脱敏导出 SHA-256 均为 `b1fb8a8fe40a42b1b54fa00b9477eb391ed0c960a7bf9f7a41c4d3c7618ebdda`，规范化 trace SHA-256 为 `0b4eec8d6963e3c5d8cb0073b713f36337e7c7002da5724c58be92413063b13e`。
- 正式得分 65.6667，与 v1.0 并列最佳。公开 `main` 已在评分前补齐到 commit `9526cec110a0c4e5cb12f9ea0043a1354cae77ef`，未登录 Raw GitHub 可读取可选调用规则。

## v2.2（此前最佳）核验

- 单一试验变量：区分自动 `document.status` 与案例完成状态；完成后移除 `unfinished_case`，`success` 必须具有非空 `sources`。真实不确定性仍可保留，解析算法不变。
- 本地回归 6/6 通过，2.953 秒；新增占位 `success` 与空来源 `success` 两个拒绝断言。真实 16 页样本的 `partial` 仅由内部提取器一致性警告触发，支持该项合同分诊。
- 正式资源 ZIP：`build/v2.2-attempt-126406.zip`，SHA-256 `ac74f190006856bcd0de8730290490f54bc0e393bedecd25feab06ea3e4e0d4a`；6 个文本文件，未压缩总量 67,218 字节。
- ARM bundle：`build/v2.2-attempt-126406-arm.zip`；SHA-256 `7aab4ad5f37a60680e245b84992ba4436613e6c432e99542618ef1735c94e864`；178,944 字节；25 个条目；无禁用输出类型、凭据模式命中或 CRC 错误。
- 轨迹：28/28 事件通过 CLI 校验；native 与原始脱敏导出 SHA-256 均为 `2bb5720c17ea66db35a782cd2675df4cd1933e5beeac1b028570e5306d5960b5`，规范化 trace SHA-256 为 `66422c45fb7027ff404e287c135d6b32d0695f7e6f02b018a678c1b1d60eff3a`。
- 正式得分 66.6667，发布后成为当时最佳，后被 v2.3 超过；公开 `main` 与 commit `422e1bc6341697e82ddf901187f0e42c8febfb73` 一致。

## v2.3（当前最佳）核验

- 单一试验变量：仅将 `SKILL.md` 与最小示例中的 6 条命令从 `python` 改为 `python3`，解析脚本与最终合同规则不变。
- 使用 `python3` 运行原始回归 6/6 通过，3.160 秒；使用同一命令完成正式构建。该观测不支持对总分增幅作案例级定量归因。
- 正式资源 ZIP：`build/v2.3-attempt-126595.zip`，SHA-256 `5fcc24bdc55a093c5894e8b93e29ca922b587ebfa1e6820de911e2d086d26f5c`；6 个文本文件，未压缩总量 67,224 字节。
- ARM bundle：`build/v2.3-attempt-126595-arm.zip`；SHA-256 `21b7f0bfc04c63c92900426a4ba24eba837a430699f051547736beae443d186b`；182,708 字节；25 个条目；无禁用输出类型、凭据模式命中或 CRC 错误。
- 轨迹：32/32 事件通过 CLI 校验；native 与原始脱敏导出 SHA-256 均为 `2f6bbe1b3520f9e99c845fc6fb17b25893bcb676769b20b95f81e6d9de56e669`，规范化 trace SHA-256 为 `d001c447df03de6b6f3035bd6e141caf9e57a411f7cb0008e28dd3ae85587190`。
- 正式得分 71.6667，为当前最佳；公开 `main` 与 commit `f23dd6bbd1087c58151af8960dabee99fb8bf67a` 一致。

## v3.0（未采用）核验

- 单一试验变量：新增哈希绑定的 300 dpi 区块/表格局部裁剪脚本及说明，既有解析规则不变。
- 本地回归 7/7 通过，3.228 秒；正式 ZIP 独立链路测试通过，7 个文件哈希全部匹配。合成表格和真实 Table 2 局部图均经人工查看，裁剪范围完整；未知区域返回非零。
- 正式资源 ZIP：`build/v3.0-attempt-126764.zip`，SHA-256 `6c340c663f8d127410c478196364519039d509cb3168b087b849f07df00f54be`；7 个文本文件，未压缩总量 76,207 字节。
- ARM bundle：`build/v3.0-attempt-126764-arm.zip`；SHA-256 `bab8ffb7a561ab26213b82433a51dc7f8b23d2775cbafcf23020f9dea8fd2881`；206,587 字节；27 个条目；无禁用输出类型、凭据模式命中或 CRC 错误。
- 轨迹：36/36 事件通过 CLI 校验；native 与原始脱敏导出 SHA-256 均为 `8ffd08c9ff4cb6ece291a75cb44f7317148053a3983ebe8b9dadf8eec9d6fb3e`，规范化 trace SHA-256 为 `4b36eedd5a0cfdb87836ea79eb262a376319f67d2ba8cca1bb135260711414c6`。
- 正式得分 63.6667，低于最佳 8.0000，未采用。运行内容已恢复为 v2.3；v3.0 的 commit、ZIP、目录、轨迹和最终记录均保留。

## v3.1（最终实验，未采用）核验

- 单一试验变量：已有前置候选后，遇到开头三个词含 `Abstract` 或前 20 字符含“摘要”的正文即停止前置元数据收集。
- 本地回归 6/6 通过，3.020 秒；新增断言确认摘要块与 L1/R1 正文不再误标。真实 BERT 首页的标题、作者和机构区块与此前结果完全一致。
- 正式 ZIP 独立测试通过，6 个文件哈希全部匹配；资源 ZIP SHA-256 `60a1d797a257662a3bcc5f203a9837c2bd08fb693cc805b9b2081de240a0a8b2`，未压缩总量 67,699 字节。
- ARM bundle：`build/v3.1-attempt-126948-arm.zip`；SHA-256 `26bb82452bdb44757fad10b00da084ee4fac82d6e3868f139066187348e16d21`；193,890 字节；25 个条目；无禁用输出类型、凭据模式命中或 CRC 错误。
- 轨迹：40/40 事件通过 CLI 校验；native 与原始脱敏导出 SHA-256 均为 `269cfab168371a6a4a35bd61b4ea820ffc518c85316f13b88dc3c0769370d151`，规范化 trace SHA-256 为 `35828f76a7cfb7c715ff48c75f7e4acde15c3d5a31bd5f315ec7fcd3234dfecf`。
- 正式得分 66.3333，低于最佳 5.3334。按用户指示停止实验，恢复并最终重提 v2.3 最高分版本。

## 公开作品与提交链接

- 独立公开仓库：`https://github.com/Spaceburial/pdf-layout-evidence-skill`。
- 本题作品目录：`https://github.com/Spaceburial/pdf-layout-evidence-skill/tree/main/pdf-layout-evidence`。
- 提交目录根部 `submission/GITHUB_URL.txt` 第一行即上述作品目录链接；未使用第二行，因为链接已经直接定位本题作品。
- 未登录 GitHub 页面已读取到作品目录和 `SKILL.md`。最终最佳恢复节点为 `3209ea2e12613d78d1792ffd82d6b678bb87dfd9`；后续最终文档提交只增加审计与交接材料，不改变 `pdf-layout-evidence` 中的最佳 v2.3 运行文件。

## 高分作品参考边界

官方公开 attempts 列表可见非管理员覆盖的 83 分 attempt `74006`、`74050`，但其公开记录没有作品链接；公开 raw-messages 与 bundle 下载均返回 404，讨论区检索也未发现作者分享的方法材料。因此本轮没有复制或声称借鉴高分作品的实现，后续修改仍以可复现缺陷为依据。

## 最终最佳重提与停止

- attempt `127098`、job `99563` 使用 v2.3 冻结包，bundle SHA-256 `21b7f0bfc04c63c92900426a4ba24eba837a430699f051547736beae443d186b`，与原最佳 attempt `126595` 完全一致；native trace SHA-256 为 `2f6bbe1b3520f9e99c845fc6fb17b25893bcb676769b20b95f81e6d9de56e669`。
- 提交前重新通过 32/32 trace 校验、bundle CRC、文件类型和凭据扫描。此次是用户明确要求的最终最佳重提，不作为相同包实验。
- 用户随后要求停止监控并结束；最后已知状态为 `queued`，`score=null`。未继续查询，未将该次写成 final、completed 或任何分数。
- GitHub 最佳恢复节点为 `3209ea2e12613d78d1792ffd82d6b678bb87dfd9`；独立公开读取确认 `parse_pdf.py` SHA-256 为 `996f0c7740aedb778e2e707d17ad5ad2b1f15f35ee72565c5e1f353c8b99b559`。后续文档提交不改变该运行文件。
- 两题合并经验见 `OPTIMIZATION_EXPERIENCE.md`，下一对话提示词见 `NEXT_SKILL_TASK_PROMPT.md`。

## 当前最佳与回退点

**当前最佳为 v2.3，attempt `126595`，正式分数 71.6667/100；75 分目标尚未达到。** v2.2 attempt `126406` 以 66.6667 保留为前一回退点。最终工作目录与公开运行内容均已恢复 v2.3，不再开发新变体；最终重提 `127098` 仅有最后已知的 `queued` 状态。各版本的源码 commit、ZIP、独立提交目录、轨迹及终态/停止记录均保留；不得把本地测试结果或未终态 attempt 写成平台成绩。

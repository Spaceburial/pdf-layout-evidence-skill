# 写作13｜LaTeX 写作与编译提交账本

## 状态

- Challenge：`product-arena-07-865de7e4`。
- 用户限制：最多 3 次正式提交，目标为尽可能高的真实平台分数。
- 账号只读 API 于 2026-12-01 查询本题初始 attempt 为 0；现已使用 **3/3**，剩余 **0/3**，不得再创建新 Attempt。
- 第一次正式提交：`v1.0-final`，Attempt `132543`，Worker Job `104336`；2026-12-01T08:36:18Z 创建，正式终态 `final/completed`，正式分数 **58.6667**。
- 正式资源 ZIP SHA-256：`e886058e5e83d50d81b45a708b812ea5033ba41ac8e544248765b4e96c69cb75`。
- v1.0 正式 ARM bundle SHA-256：`7bc7c93dec29cf0444ab279272b3f86635fd19705400ce8723b2fa615e5cb893`；trace SHA-256：`edb86b35b9d87088966723f1bbf3677cb14a34eef9673a117ea07ad398d7aea6`。
- 第二次正式提交：`v2.0-delivery-closure`，Attempt `133581`，Worker Job `105177`；2026-12-01T14:17:56Z 创建，当前 `queued`，正式分数 `null`。
- v2.0 正式 ARM bundle SHA-256：`537da4bb48f0fc7ca2a69483216031a712d982e3fb7b4362a664bcb7db7ea002`；trace SHA-256：`ae980dd77c02969523250138afa13ba447655123002c12b8c2feb8746edfed6b`。
- v2.0 公开源码 commit：`6a12ab93e9b5860028b539703f30bdbbbfa13070`；15 个公开文件匿名 SHA-256 核验通过。
- 2026-12-02T09:46:35Z 用户以“系统卡了”为由要求重新提交。使用 CLI `--attempt-id 133581 --bundle <已封存包>` 补传相同 SHA-256；平台返回原 Job `105177`，复查仍 `queued`、队列位置 `851`，未创建新 Attempt、未消耗第三次机会、未改变内容。
- 2026-12-02T14:30:37Z 用户明确要求“用新的 attempt”。因 `133581` 仍 `queued`，使用最后额度创建第三次 Attempt `137286`、新 Job `108464`。直接复用已审计的 v2.0 原包，bundle 与 trace SHA-256 均不变；当前 `queued`，正式分数 `null`。
- GitHub 远端 commit：`67791249770bb28be62b7281f9606c43fd3d624f`；tree：`a7f906171444f74207317833e588d8c0a5d1c536`；15 个公开文件匿名 SHA-256 核验通过。

## 三次提交策略

1. 第一次只提交完成公开链接、真实编译回归、解包验证和最终 dry-run 的强基线。不因本地测试数量推断平台分数。
2. 第二次依据正式终态、可见报告或日志做一个主要变量修改；若暴露结构性问题则保留精确回退点后修复。没有维度明细时不作定量归因。
3. 第三次仅提交有明确改进证据的候选；若第二次未提高，恢复实际最佳版本并逐文件核验。用户三次限制优先于赛事页面可能显示的其他额度。

只有 `scoringState.state=final`、`scoreIsFinal=true` 且执行完成时才记录正式分数；队列中的零值、查询失败和本地超时均不写成零分。

## 第二次候选假设

`v2.0-delivery-closure` 是一次结构性候选：显式覆盖受众/文体/双语等任务要求，保留无法确认目标的引用原句，减少无诊断价值的中间构建，并将真实终建 PDF 与日志复制、哈希绑定到 `/app/output`。本地 23/23 回归和独立 Agent 合成试跑通过；这些证据不预测平台增分。资源 ZIP SHA-256：`15a6cb3c13a7911e7dbcf7f2138427aa3634ae78701cf0c9544b547700fcf90e`。若正式成绩不高于 58.6667，恢复 v1.0-final 为实际最佳，不宣称 v2 的局部修复有效增分。

## 逐次记录

| 次序 | 版本 | Attempt | Job/Worker | Bundle SHA-256 | 正式状态 | 正式分数 | 处置 |
|---|---|---:|---|---|---|---|---:|---|
| 1 | v1.0-final | 132543 | 104336 | 7bc7c93dec29cf0444ab279272b3f86635fd19705400ce8723b2fa615e5cb893 | final/completed | 58.6667 | 当前最佳；评分日志 403，无案例级归因证据 |
| 2 | v2.0-delivery-closure | 133581 | 105177 | 537da4bb48f0fc7ca2a69483216031a712d982e3fb7b4362a664bcb7db7ea002 | queued | null | 结构性候选，等待终态；不覆盖 v1.0 最佳记录 |
| 3 | v2.0-delivery-closure | 137286 | 108464 | 537da4bb48f0fc7ca2a69483216031a712d982e3fb7b4362a664bcb7db7ea002 | queued | null | 用户明确要求的全新 Attempt；内容相同，仅处理队列卡住 |

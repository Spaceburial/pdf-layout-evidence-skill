# 第三题提交账本

## 状态

- Challenge：`product-arena-01-5a9928c1`。
- 目标：默认至少 75/100；用户限定最多三次正式提交。
- 已使用提交：**0/3**；剩余：**3/3**。
- 当前候选：`v1.0-bold-baseline`。
- Attempt / Job：均为 `null`，尚未创建。
- 资源 ZIP SHA-256：`aa676582b937242353d97b7069008e4072fd329418d4486b2b8734bf71b53415`。
- 正式 bundle / native trace SHA-256：均为 `null`，尚未生成。
- 源码 commit：`4269aa07b870b056b0047d2465c32b539505ea25`；远端 `main` 与该 commit 一致，四个运行文件的远端 SHA-256 均已核验。
- GitHub：<https://github.com/Spaceburial/pdf-layout-evidence-skill/tree/main/product-arena-01/literature-translation>。

## 逐次记录

| 次序 | 版本 | Attempt | Job | ZIP SHA-256 | 正式状态 | 正式分数 | 处置 |
|---|---|---:|---:|---|---|---|---:|---|
| 尚未提交 | v1.0-bold-baseline | null | null | aa676582b937242353d97b7069008e4072fd329418d4486b2b8734bf71b53415 | 本地验证与 GitHub 发布完成，提交工具/凭据注入阻塞 | null | 核验 bundle 与 trace 后作为第一次候选 |

## 三次提交策略

1. **第一次**：使用当前功能完整的基线，覆盖术语锁定与回填、跨页段清单、句级双语对照、公式/引用/数字核验、覆盖与语义复核、诚实状态。公开链接与 bundle/trace 未核验前不提交。
2. **第二次**：若第一次达到目标或已较高，只针对可见证据做一个主要变量的小改；若低分或案例执行暴露根本缺陷，则依据实际日志重构主要流程。没有维度明细时不作定量归因。
3. **第三次**：只提交有明确改进证据的候选；若第二次未提高，恢复实际最佳包并逐文件核对哈希。达到目标后冻结，不重复提交相同 bundle 赌博式试验。

只有 `state=final`、`execStatus=completed`、`scoreIsFinal=true` 同时成立才记录正式分数。队列中的零值、查询失败和本地超时均不写成正式零分。

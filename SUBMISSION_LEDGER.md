# 提交账本

Challenge：`product-arena-08-3027d350`

Problem：`ARMI:2611.000030v14`

Harness：官方 DeepSeek Harness（题面合同）；提交 CLI 自报参数以实际命令为准。

模型：当前未从平台记录确认，提交时使用 `unknown`。

| 时间（UTC） | Attempt | Job | 版本/Commit | Bundle SHA-256 | Ingress/Submission SHA-256 | 终态 | 分数 | 结论 |
|---|---|---|---|---|---|---|---|---|
| 2026-11-29 | null | null | `f2a888fba9d2a2199ff35b1a2000eda99c20ec10` | `c1cec5750c1c34527d99be21cd62081b1d31d62639f8bffdb3ef5f968a02590a` | null | dry_run | null | CLI 轨迹与打包验证通过；未创建平台 attempt，不是平台成绩 |

## 候选版本核验记录

- 正式资源 ZIP：`build/pdf-layout-evidence-submission.zip`，SHA-256 `e618c81a8ad41852a5a424603aa998947658d694f2df0b692a88b0ec8b2da15f`；6 个文本文件，65,632 字节（未压缩资源总量）。
- Playground dry-run bundle：`build/playground-arm.zip`，157,389 字节；CLI 0.1.58；`model=unknown`、`harness=scimaster`、`--no-auto-skills`。
- 轨迹：脱敏可见对话导出，不是完整 native SciMaster session log；11/11 事件通过 CLI 校验。规范化 `traces/trace.jsonl` SHA-256 为 `5aa14ab34f21cef17d10ff88bbba3a77794e22bb6395ce2b7226ebb6a8933e6c`；原始脱敏导出 SHA-256 为 `9aad6ea4a3e2db681e644194c37a2df23485b32805a361f71c69d959269dd7de`。
- Bundle 审计：25 个条目；`outputs/` 与 `results/` 无禁用后缀；无凭据模式命中；ZIP CRC 正常。
- 公开作品：`https://github.com/Spaceburial/pdf-layout-evidence-skill/tree/main/pdf-layout-evidence`；未登录 API 读取成功，远端 `SKILL.md` 与本地内容一致。
- 平台认证：阻塞前的 `playground auth status` 返回 `authenticated=false`，因此尚未正式提交。

## 版本记录

- `v1.0-candidate`：首个候选版本。包含版面解析、证据坐标、结构候选、OCR 回退与结果合同工具。尚无平台分数，不能指定平台最佳版本；源码回退点为 commit `f2a888fba9d2a2199ff35b1a2000eda99c20ec10`，正式资源 ZIP 与 dry-run bundle 均已保留。

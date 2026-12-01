# v1.0 本地验证记录

## 范围与证据类型

本记录只包含本地合成测试、公开文档检查和 CLI dry-run，不包含官方隐藏案例，不代表平台得分。

## 已执行

- `tests/test_latex_audit.py`：**23/23 通过，0 跳过**。覆盖正向递归工程、缺失输入、重复标签、未定义引用/引文、环境错配、注释与 verbatim、`graphicspath`、BibTeX/Biber 日志、XeTeX 输出记录、基线差异及重复次数、包含环、项目边界、输出覆盖保护、非有限阈值、无关工作目录和 UTF-8。
- 独立只读审查后修复了路径解析、后端日志、操作性失败、输出碰撞、基线重复计数和 BibTeX comment 伪条目；修复后全部测试重跑通过。
- 从正式资源 ZIP 解包到独立目录，在无关当前目录下调用解包后的 `scripts/latex_audit.py`，对合成示例返回 `audit_status=completed`、`undefined_citation=1`、`operational_errors=0`。
- `playground trace validate`：7 个 JSONL 事件全部可用，`valid=true`。轨迹为脱敏可见对话导出，不是完整 native SciMaster session log。
- `playground submit --dry-run`：生成 ARM v1.1 bundle，未创建 attempt、未上传、未触发评分。
- ARM bundle：20 个条目，CRC 无错误，敏感令牌模式扫描为 0；包含顶层 `arm_manifest.json`、`traces/trace.jsonl`、`native_trace/submitted-v1.0.jsonl`、`outputs/` 与 `results/` 的 Skill 文件。
- allowlist 构建：4 个 UTF-8/LF 文本文件，总源文件 51358 字节；文件数、单文件和总量均低于官方限制，无软链接和禁用后缀。

## 冻结哈希

- 资源 ZIP SHA-256：`b8cb0258336ecfd79737fe7fce159ecb4ccddadc756f90c061700ae69328a5f3`。
- 本地 dry-run ARM bundle SHA-256：`a6abfb7a58bfb2c98f279021806105b7ecfb8aa7bbd4dea60228e2f513d5a9b6`。
- 逐文件 SHA-256 见 `dist/v1.0/build-manifest.json`。

## 尚未验证

- 获得并通过 npm registry SHA-512 核验的 Tectonic 0.16.9 Windows 可执行文件；实际启动编译后，官方默认宏包 bundle 的网络获取失败（进程退出 101），未生成 PDF。因此真实编译、引用多轮收敛和 PDF 视觉检查仍未完成；不得把工具启动写成编译通过。
- 当前 v1.0 为预公开构建，尚未加入并验证 `GITHUB_URL.txt`；实际提交须重新冻结最终包。
- 未运行组织方三个固定案例，未获得任何正式分数。

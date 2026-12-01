# 公开方法检索记录

检索目的是借鉴通用 LaTeX 构建、诊断与证据绑定方法，不获取或复制其他参赛提交、固定案例答案或白板。

| 来源 | 实际阅读内容 | 许可证/依赖 | 本课题取舍 |
|---|---|---|---|
| [latexmk CTAN](https://ctan.org/tex-archive/support/latexmk?lang=en) | 版本 4.90 README；依据 `.fls/.log/.aux` 判断依赖、必要重跑及 BibTeX/Biber | GPL-2.0；Perl，TeX Live/MiKTeX 提供 | 采用依赖感知构建原则；不复制代码、不捆绑发行版 |
| [TeXLogParser](https://github.com/reitzig/texlogparser) | README 与 MIT LICENSE；`-file-line-error`、完整日志和启发式解析边界 | MIT；原工具需要 Ruby | 独立实现标准库检查器，不引入 Ruby 或复制代码 |
| [claude-academic-workflow compile-latex](https://github.com/ericluo04/claude-academic-workflow) | 搜索可见的 Skill 文档与仓库 MIT LICENSE；引擎/后端识别、构建差异 | MIT；原流程含本地特定路径与可选图形处理 | 只借鉴通用流程；不采用私人路径、同步目录假设或自动图形改写 |
| [Bohrium 官方题面](https://play.bohrium.com/challenge/product-arena-07-865de7e4/guide) | 完整评分维度、交付要求、Runtime contract | 平台合同 | 作为最高优先级事实来源；外部项目均服从该合同 |

未采用重型 TeX 日志 Ruby 依赖、自动联网安装宏包、全局 normalizer 或预制 `.tex` 答案，原因是它们增加运行依赖、掩盖根因或违反实际任务交付原则。本地 23 项测试仅证明已测合成边界，不构成相对现有工具的正式增益证据。

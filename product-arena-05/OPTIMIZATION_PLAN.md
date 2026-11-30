# 继续优化计划

## 新目标与证据范围

用户将本轮目标调整为正式分数至少 70，并明确要求持续提交与监控。前两轮 v1.0=59.3333、v1.1=58.6667 均已正常评分；v1.1 已回退，v1.0 的 ZIP 与公开源码保持可恢复。

公开参考仅用于学习通用方法，不复制他人竞赛答案、固定案例或白板：

- K-Dense 的 scientific-writing 将证据提纲、正文撰写和一致性核查分开，并要求方法与结果对应。 [K-Dense 2026](https://github.com/K-Dense-AI/scientific-agent-skills/blob/main/skills/scientific-writing/SKILL.md)
- sciwrite 要求 Methods 按逻辑或结果顺序组织，避免混入结果与解释，并检查术语和数值一致性。 [sciwrite](https://github.com/labarba/sciwrite/blob/main/skills/sciwrite/references/section-guidance.md)
- Nature-Paper-Skills 强调由提纲转为连续段落，而非把要点列表当作最终正文。 [Nature-Paper-Skills](https://github.com/Boom5426/Nature-Paper-Skills/blob/main/skills/core/scientific-writing/SKILL.md)
- Agent Skills 官方指南支持工作流、渐进式加载和先评估后扩写，反对无目的地增加上下文。 [Anthropic](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)

## v2.0：chapter-first

**唯一主要变量**：减少最终辅助 schema 对主稿的竞争。默认交付目标章节和原始 `result.json`；事实台账与六类覆盖仍须在工作区完成，但 `evidence.json` 仅在合同要求或选择严格审计时生成。

同时把既有正文要求写成可执行的两阶段过程：证据提纲→连续段落；按实际操作或结果顺序组织；清理混入 Methods 的结果与解释；跨全稿核对术语、数值、单位和阶段。上述属于同一“主稿优先”改造，不增加强制脚本、新资源或外部服务。

**判定**：正式分数大于 59.3333 才设为新最佳；达到或超过 70 冻结。低于最佳则精确恢复 v1.0。总分变化不作维度级因果宣称。

## v2.0 结果与 v2.1

v2.0 正式得分 65.6667（attempt 127836），成为新最佳。重新核对官方评分细则发现：题面明确要求生成带名称、取值、单位、作用对象和来源的参数表，而 v2.0 只要求核对“正文与参数表一致”，没有要求实际生成表格。

v2.1 的唯一主要变量是**参数表实际交付**：在合同允许时，于目标章节或指定位置生成五列表格；逐行区分对象与阶段，未知值进入确认项，每行保留来源与最终位置映射。主稿优先、证据策略、状态语义和审计脚本不变。正式分数须超过 65.6667 才替换最佳，达到 70 冻结。

## v2.1 结果与 v3.0

v2.1 正式得分 59.6667（attempt 127886），低于 v2.0，已回退。该结果不支持继续强制表格交付。

v3.0 改测**自包含精简包**：必要用途、输入输出、工作流、异常处理、依赖与最小合成示例全部保留在 `SKILL.md`；正式运行包只含该文件和 `GITHUB_URL.txt`，可选审计脚本与长参考文件仍留公开源码但退出运行包。假设是减少可读资源与决策分支能改善 900 秒预算内的主稿完成度。该假设须由正式分数验证，超过 65.6667 才保留。

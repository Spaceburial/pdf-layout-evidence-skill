# 验证记录：academic-language-polish

## 范围

本 Skill 不包含三个正式案例的预写答案，也不声称本地合成测试可以预测平台得分。运行包均由六个文件组成：`SKILL.md`、公开仓库地址、两个参考文档、术语表模板和可选确定性审计脚本。

## 可重复测试

公开测试位于 `product-arena-02/validation/test_polish_audit.py`。从公开仓库根目录运行：

```bash
python -m unittest discover -s product-arena-02/validation -v
```

脚本要求 Python 3.10 或更高版本，仅使用标准库。测试夹具均在工作区内生成独立目录，并在结束后仅删除经过路径和随机目录名检查的夹具。

v2.0 最终结果：工作副本 47/47 通过；从正式资源 ZIP 解包得到的 `submission-v2` 副本再次 47/47 通过。测试覆盖正常流程、无关工作目录、合同台账、内部与外部记录、无效 UTF-8、非法 JSON、缺失输入、原合同字段和类型、同类型字段冲突别名、逐源句合并记录、保留句、待确认状态、完整覆盖计数、术语边界与冲突、无空格数值单位、中文相邻数字、数值—单位交换、大小写敏感单位、百分号、子图、数学环境、转义美元符号、可选参数引用及记录与实际文件绑定。

## 合成端到端对照

同一合成摘要分别由冻结 v1、v2 和 v3 执行。三版均只修正 `proves → prove` 与 `suggest → suggests`，第三句保持不变；三版 `polished.md` 逐字节一致，SHA-256 均为 `c240ff53a160d204a28c62aa42eb8a847095a9890a0e1818cc0c906fa8f6647`。

v1 在 `changes` 与 `change_records` 中重复保存三条完整记录。v2/v3 仅以合同 `changes` 覆盖三个源句，2 个修改、1 个保留，无第二份完整台账；冻结审计均为 0 错误、0 警告。v3 的五项核心记录字段与理由同 v2 一致，仅证据中的版本路径变化。该对照证明此合成案例的去重和主文非回归，不证明长文收益、科学正确性或正式评分增益。

## 独立审查及修复

独立发布审查以合成反例复现了字段冲突、检查点原子性、测量配对、括号子图、覆盖字段和异常 CSV 行问题；修复后再次审查发现统一大写会混淆 `m` 与 `M`，随后保留单位大小写并加入交换反例。最终针对性审查为 GO。v2 另经独立结构审查选择“主稿优先＋唯一台账”，发布复核又发现合同 `type="needs_confirmation"` 的误推断和 inline 主文本未绑定问题；两项均已修复并转为永久反例。v3 的示例审查发现 `选取的样本` 被误写为 `examined`，已统一修正为 `selected` 并重新冻结。审查不构成正式评分保证。

## 冻结版本与正式结果

### v1.0 回退点

- 资源 ZIP SHA-256：`57ea34d65981d6036c894177283ca648e0e939c6351dbe510243b6801db8f7d2`
- ARM bundle SHA-256：`fa61985ebbb198403dcab177c3a8bf71cb493718de865216fd65121c3d309aaf`
- 公开源码 commit：`fe836b9293d009623ad84b5c9b0953cd46d0ba88`
- 首次服务错误 attempt 131667 无有效成绩；相同包重试 attempt 132030 达到 `final/completed/scoreIsFinal=true`，正式分数 **66.0/100**。

### v2.0 候选

- 资源 ZIP SHA-256：`1884449834e958f4521190329950863437ee46e8573dc8fdea371501251d7e1b`
- 运行文件数：6；未压缩总字节数：55,030
- `scripts/polish_audit.py` SHA-256：`f946020a10cddfa633bb15ab6e009168a14c67ebbd87b021f2c51821604b4872`
- 公开源码 commit：`2fe1762c1d6b16b1f1e27abae9eadab138b1c68a`；9/9 文件由匿名固定 commit 回读并匹配 SHA-256。
- ARM bundle SHA-256：`ce862cb3f5fa3ed581493ea2f6a5fa47792bd5281a4b36b50233cac643d13352`
- attempt 132418 / job 104222 达到 `final/completed/scoreIsFinal=true`，正式分数 **69.6667/100**。

### v3.0 最终候选

- 唯一变量：在必读编辑指南中增加八组通用合成最小编辑示例与反例；其他运行文件、单台账流程和脚本不变。
- 资源 ZIP SHA-256：`d7a860c06f797becffeb27bf6f3321cb802e56eaf05847907ed5c5fa418edafc`
- 运行文件数：6；未压缩总字节数：59,517
- `references/editing-guide.md` SHA-256：`1183ab031a75a1065068e50a69cdcbb94b3e1f3eb2bbc89b2a053769ca1a2a88`
- `scripts/polish_audit.py` SHA-256：`f946020a10cddfa633bb15ab6e009168a14c67ebbd87b021f2c51821604b4872`
- 正式提交状态将在实际终态后记录；未取得终态前不写分数。

构建过程检查 UTF-8/LF、frontmatter、文件数量、单文件与总大小、符号链接、ZIP CRC、成员路径、权限和解包哈希。公开文件以固定 commit 的匿名 GitHub Contents API 回读，base64 解码后逐项比较 SHA-256。

## 限制

确定性检查不能证明语义等价、主张强度完全保持、科学正确、源句覆盖无遗漏或嵌套输出记录符合任意 JSON Schema；这些仍由 Agent 按原合同复核。正则保护项不是完整的 LaTeX、Office 或所有科学单位解析器。未访问隐藏案例、评分白板或其他参赛者的提交内容，未把文本相似度当作语义正确率，未执行虚构的对照实验。

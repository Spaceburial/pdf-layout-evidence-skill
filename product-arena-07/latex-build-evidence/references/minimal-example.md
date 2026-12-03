# 最小调用示例（合成）

本例仅演示接口，所有内容与键均为合成，不是官方固定案例、白板或正式测试结果。示例目标是发现缺失引文并保留可复核定位，而不是预先给出某个科研论文的答案。

## 输入

目录 `synthetic-project/` 含两个 UTF-8 文本文件。

`main.tex`：

```tex
\documentclass{article}
\begin{document}
The relation is shown in \ref{eq:energy} and supported by \cite{missing-key}.
\begin{equation}
E=mc^2 \label{eq:energy}
\end{equation}
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
```

`refs.bib`：

```bibtex
@article{present-key,
  author = {Synthetic Author},
  title = {Synthetic Entry},
  year = {2026}
}
```

调用（`SKILL_DIR` 替换为本 Skill 的实际安装目录）：

```bash
python3 "$SKILL_DIR/scripts/latex_audit.py" \
  --main /absolute/path/synthetic-project/main.tex \
  --project-root /absolute/path/synthetic-project \
  --output /absolute/path/audit.json
```

若 `python3` 不存在而 `python` 可用，替换解释器命令；脚本不需要第三方包。

## 示意输出

终端返回审计完成及汇总，而非把发现的问题当作脚本执行失败：

```json
{
  "audit_status": "completed",
  "output": "/absolute/path/audit.json",
  "summary": {
    "source_files": 1,
    "bibliography_files": 1,
    "errors": 1
  }
}
```

`audit.json` 中应包含如下核心发现（此处省略其他字段）：

```json
{
  "schema_version": "latex-build-evidence-audit/v1",
  "audit_status": "completed",
  "summary": {
    "labels": 1,
    "references": 1,
    "citations": 1,
    "errors": 1
  },
  "findings": [
    {
      "severity": "error",
      "code": "undefined_citation",
      "file": "main.tex",
      "line": 3,
      "key": "missing-key"
    }
  ]
}
```

## 完整使用路径

实际任务中若需要前后诊断对比，先保存上述初始审计，再依据真实来源修复；例如，若材料证明应引用 `present-key`，只修改该键并记录原因。随后在指定 TeX 环境下构建，使用 `--log` 解析实际日志；有初始审计时增加 `--baseline` 生成前后诊断差异：

```bash
python3 "$SKILL_DIR/scripts/latex_audit.py" \
  --main /absolute/path/synthetic-project/main.tex \
  --project-root /absolute/path/synthetic-project \
  --log /absolute/path/build/main.log \
  --baseline /absolute/path/audit.json \
  --output /absolute/path/audit-final.json
```

若未安装或未提供 TeX 编译器，只能报告静态审计结果，案例状态保持 `partial`，不得把上述示意 JSON 当作编译成功证据。若存在真实 PDF，还需渲染改动页并记录检查范围。

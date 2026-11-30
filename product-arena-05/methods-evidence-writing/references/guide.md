# 使用、字段与合成示例

## 适用范围

本 Skill 用于有实际科研材料支撑的方法与实验章节生成、补写、修订和一致性核查。输入可包含论文 PDF、配置文件、源代码、运行日志、数据说明、已有稿件及作者确认记录。它不用于无材料问答、普通摘要或只改语言风格而不核对实验事实的请求。

运行只依赖 Agent 的文件/PDF 阅读能力；可选审计脚本使用 Python 3 标准库，无需安装第三方包。脚本路径从已加载的 Skill 目录确定，不依赖当前工作目录。平台案例的输出写入 `/app/output`，其他环境写入用户指定目录。

## 研究类型自适应

六类覆盖是检查维度，不要求所有研究都写成机器学习实验。先从实际材料判定研究类型，再使用对应阶段和术语：

- 计算/机器学习：训练、验证、测试、模型与超参数选择、数据划分及评测。
- 物理/化学/工程：材料或样本准备、仪器设置与校准、干预或测量、数据分析；只记录实际出现的型号、校准和条件。
- 观测/临床研究：研究对象、纳排标准、暴露或分组、随访/测量及统计分析；伦理和审批必须有实际来源，否则进入确认项。

跨域迁移时保留六类覆盖键，但正文使用研究对象的真实术语。不得为了形式一致而编造训练集、模型、样本量或审批。

## 工作台账与可选证据文件

事实台账和六类覆盖始终在 `/app/work` 或其他工作区维护。默认最终交付只要求目标章节和原始 `result.json`；以下 `facts`、`coverage`、`mappings` 结构用于合同明确要求的 `evidence.json`，或 Agent 主动选择严格审计时。不得为生成这些文件而推迟完整主稿。

`facts` 的每项直接事实采用以下结构：

```json
{
  "id": "p-learning-rate",
  "category": "parameters",
  "name": "learning_rate",
  "value": 0.001,
  "unit": null,
  "scope": "model training",
  "phase": "training",
  "source": {
    "path": "materials/config.json",
    "locator": "/training/learning_rate",
    "quote": "\"learning_rate\": 0.001"
  }
}
```

`category` 仅取 `steps`、`experimental_setup`、`parameters`、`data`、`controls`、`reproducibility_limitations`。`value` 可为字符串、数值、布尔值、数组或对象，但不得用 `null` 冒充已知事实。`scope` 和 `phase` 用于防止把默认配置、验证条件或另一次运行的值串入当前实验。`quote` 是支持该事实的简短原文，不是 Agent 的改写。

`coverage` 必须包含六个规定键。例如：

```json
{
  "steps": {"state": "supported", "fact_ids": ["s-1"]},
  "experimental_setup": {"state": "missing", "fact_ids": [], "uncertainty_ids": ["u-hardware"]},
  "parameters": {"state": "supported", "fact_ids": ["p-learning-rate"]},
  "data": {"state": "supported", "fact_ids": ["d-1"]},
  "controls": {"state": "not_applicable", "fact_ids": [], "note": "任务明确不要求对照实验，正文也不作任何对照结论。"},
  "reproducibility_limitations": {"state": "supported", "fact_ids": ["r-1"]}
}
```

`not_applicable` 只表示任务明确排除该要素且正文不作相应结论，不能用于掩盖缺失。推导值不伪装成直接事实：在 `changes` 中记录 `action: "derived"`、计算式、输入事实 ID 和结果。

`mappings` 将最终正文位置与直接事实连接，每项采用以下结构；同一正文句可关联多个事实，一个事实也可支持多个位置：

```json
{
  "output": {
    "path": "methods.md",
    "locator": "训练设置，第 2 段",
    "quote": "模型训练的学习率为 0.001。"
  },
  "fact_ids": ["p-learning-rate"]
}
```

`quote` 必须来自最终稿件而非草稿，所有用于 `supported` 覆盖的事实均须至少有一个输出映射。修改、对齐或删除记录须包含精确目标及 `before`/`after`；新增和推导分别保留新增内容与计算依据。

## 结构化结果

在未另有合同约束时，`result.json` 的通用部分为：

```json
{
  "case_id": "原始输入标识",
  "status": "partial",
  "artifacts": [{"path": "/app/output/methods.md", "role": "editable_chapter"}],
  "sources": [{
    "id": "p-learning-rate",
    "name": "learning_rate",
    "value": 0.001,
    "path": "materials/config.json",
    "locator": "/training/learning_rate",
    "quote": "\"learning_rate\": 0.001",
    "output": {"path": "methods.md", "locator": "训练参数段", "quote": "模型训练的学习率为 0.001。"}
  }],
  "uncertainty": [{"id": "u-hardware", "kind": "missing", "affects": "experimental_setup", "question": "请确认训练硬件及软件版本。"}],
  "changes": [{"action": "added", "target": "训练参数段", "evidence_ids": ["p-learning-rate"], "note": "按实际配置补入学习率。"}]
}
```

默认 `sources` 项同时承载原值、来源定位、短引文与最终正文定位，避免在缺少 `evidence.json` 时丢失事实—正文关系。若合同只允许路径字符串或其他类型，必须保持原类型，并将详细映射放入合同允许的字段或可选证据文件。

原始 `output_contract` 中的字段必须全部保留，以上字段不能替代合同要求的业务字段；合同使用其他字段名或限制额外字段时，以原合同为准并在审计中提供映射。`status` 取 `success`、`partial`、`failed`；`uncertainty.kind` 取 `missing`、`conflict`、`unverifiable`、`execution`。`success` 不允许仍带未处置的不确定性；非阻塞的适用边界应作为有依据的限制事实写入正文，而不是隐藏为开放问题。`partial` 的确认项须含 `id`、`kind`、`affects` 和具体 `question` 或 `detail`，已完成的可用部分由产物和变更记录明确体现。材料缺失是输入问题，无法判断是证据不足或语义不明，执行失败是工具、权限或写入异常，三者不得混写。

## 审计命令与失败处理

仅在已生成 `evidence.json` 时运行严格审计；该脚本不是默认主流程的必经步骤。

```bash
python3 /skills/weekly-skill/scripts/audit.py \
  --case /input/case.json \
  --result /app/output/result.json \
  --evidence /app/output/evidence.json \
  --input-root /input \
  --output-root /app/output
```

脚本检查 JSON 可读性、原始 `case_id`、合同顶层字段及声明类型、通用状态字段、产物路径与存在性、证据来源文件、六类覆盖、正文映射及事实/确认项引用。直接字段映射、带 `fields` 或 JSON Schema `properties` 的合同可自动识别；其他外层结构使用重复的 `--contract-field FIELD` 明确列出全部业务字段。该模式只证明所列字段已检查；脚本不对未解析的嵌套结构作全合同保证。通用信息字段名不同时使用 `--field-map generic=actual`，其中 `generic` 为 `status`、`artifacts`、`sources`、`uncertainty` 或 `changes`。退出码 0 表示所声明范围通过，1 表示审计发现问题，2 表示输入或执行错误。

审计不验证科学结论是否真实，也不替代逐条阅读原文。来源文件不可读时保留具体错误；输出字段缺失时补齐真实内容；材料本身缺失时用 `partial` 或 `failed` 和确认项表达，不能编造字段值以通过检查。

## 最小调用示例（合成，不是正式案例）

**示例输入**：用户要求“依据给定配置和日志补写模型训练方法与实验设置，保留来源，未知项不要猜测”。合成 `config.json` 为：

```json
{"training": {"learning_rate": 0.001, "epochs": 10}, "dataset": {"name": "Toy-1", "version": "1.0", "train_count": 80, "test_count": 20}}
```

合成 `run.log` 为：

```text
seed=7
baseline=ToyBaseline-0.2
command=python train.py --config config.json --seed 7
```

**调用方式**：将上述材料与任务说明交给加载本 Skill 的 Agent；平台场景则放入实际 `/input` 并按合同执行。

**示意输出（合成）**：

> 本示例使用 Toy-1 v1.0 数据集，训练集与测试集分别包含 80 和 20 个样本。模型训练 10 个 epoch，学习率为 0.001，随机种子为 7。对照为 ToyBaseline-0.2。复现命令为 `python train.py --config config.json --seed 7`。[待作者确认：硬件、软件版本、重复次数及数据划分随机方式。]

工作台账将学习率定位到 `config.json:/training/learning_rate`，将种子、基线和命令分别定位到 `run.log` 第 1—3 行；默认由 `result.sources[].output` 关联示意输出的对应句子，选择严格证据输出时再由 `mappings` 关联 `fact_ids`。结果状态为 `partial`，缺失条件进入 `uncertainty`，而不是补写常见硬件或重复次数。

## 复现清单（合成示例）

合同允许时，将已知复现条件压缩为清单，并保留来源映射；以下为合成示例而非实测记录：

- 数据：Toy-1 v1.0，训练/测试样本数为 80/20（`config.json:/dataset`）。
- 随机种子：7；对照：ToyBaseline-0.2（`run.log` 第 1—2 行）。
- 材料记录命令：`python train.py --config config.json --seed 7`（`run.log` 第 3 行）；不得称为本次已执行。
- 待确认：代码版本、运行环境、重复次数、数据获取与划分随机方式。

清单只汇总关键复现条件，不替代连续正文。未知项同时进入 `uncertainty`，清单各项通过 `sources[].output` 或可选 `evidence.mappings` 关联最终位置。

## 自查与维护

交付前重新读取稿件和 `result.json`，并在生成时重新读取 `evidence.json`；核对任务格式、六类覆盖、逐项来源、正文映射、数值、推导记录、确认项和修改差异。Office、幻灯片和可编辑图形必须同时检查真实 PDF/PNG 预览。适用边界是“只能写材料支持的事实”；材料之外的信息只能作为明确标注的待确认问题。维护修改应保持本说明、主指令与审计脚本一致，并用新的合成正向、缺失、冲突和不触发用例复测。

# CrossBorderBench（CBBench）

> 状态：**seed release（dev）**。`tasks/dev/` 已有 8 道从公开数据集改编的种子题（5 道 HSCodeComp、3 道 EcomBench），均标记 `verified=false`；`tasks/test/` 仍为空，等审核与冻结。
>
> 默认按**跨境电商 / 出海运营 agent 任务**设计（商品 listing、定价、物流、合规、广告、客服等）。如果你的“跨境”指别的方向，任务格式和 grader 不用改，只换 `instruction.md`、fixtures 和验证逻辑。

## 先读这些

- [`ARCHITECTURE.md`](ARCHITECTURE.md)：整体架构、与 SWE-bench 的逐项对应关系、评分语义、质量门槛。
- [`RUNBOOK.md`](RUNBOOK.md)：安装、跑 smoke、创建第一道题、gate、用 agent 跑、看结果。
- [`docs/task-review-checklist.md`](docs/task-review-checklist.md)：把题放进 `test` split 前的审核清单。
- [`SOURCES.md`](SOURCES.md)：8 道种子题的来源、改编方式、上游版本和许可证。

## 仓库结构

```text
crossborder-bench/
├── benchmark.toml                  # benchmark 名称、版本、split、指标、分类
├── README.md / ARCHITECTURE.md / RUNBOOK.md / SOURCES.md
├── docs/task-review-checklist.md
├── third_party/                    # HSCodeComp / EcomBench 的许可证与 NOTICE
├── cbbench/                        # 只用标准库的开发者 CLI
├── tasks/
│   ├── _template/                  # Harbor 格式的任务模板
│   ├── dev/                        # 8 道种子题（待审核）
│   └── test/                       # 冻结的评测题（最后才填）
├── examples/smoke__write-output-0001/   # 可运行的 smoke 示例，不属于 benchmark
├── tests/test_cbbench.py
└── runs/                           # gate 与评测输出（已在 .gitignore 中）
```

每道题是一个标准的 [Harbor task](https://docs.harborframework.com/tasks/overview)：`instruction.md` + `task.toml` + `environment/` + `tests/` + `solution/`。

## 快速开始

在本目录执行：

```bash
# 1. 查看已有的 8 道 dev 种子题
python3 -m cbbench list

# 2. 创建一个真实任务（示例占位 ID）
python3 -m cbbench new-task product-listing__amazon-title-0001 \
  --split dev --category product-listing --difficulty medium \
  --title "修复 Amazon US 标题违规词"

# 3. 改完 instruction / fixtures / verify.py / solve.sh 后做静态校验
python3 -m cbbench validate

# 4. 跑契约门禁：oracle（gold）必须 1，nop（什么都不做）必须 0
#    需要先安装 Harbor，见 RUNBOOK.md
python3 -m cbbench gate tasks/dev/product-listing__amazon-title-0001

# 5. 用真实 agent 跑一遍
harbor run -p tasks/dev -a <agent> -m <model> -n 4 -o runs/dev --job-name dev-baseline
python3 -m cbbench report runs/dev/dev-baseline
```

## 已跑通的 smoke 证据

`examples/smoke__write-output-0001/` 已用 Harbor 0.32.0 跑通：

- `oracle` reward = **1.0**，F2P **3/3**，P2P **1/1**
- `nop` reward = **0.0**，F2P **0/3**，P2P **1/1**
- 产物：`runs/gate/smoke__write-output-0001/gate.json`

它只验证 harness 和评分契约，不是一道真实跨境题。正式 benchmark 只认 `tasks/dev` 与 `tasks/test`。

## 当前 dev 种子题

| task_id | 来源 | 类型 |
|---|---|---|
| `hs-classification__dragon-pendant-0001` | HSCodeComp #0 | 美国 HTS 10 位税号归类 |
| `hs-classification__switch-charger-0002` | HSCodeComp #24 | 美国 HTS 10 位税号归类 |
| `hs-classification__sippy-cup-0003` | HSCodeComp #323 | 美国 HTS 10 位税号归类 |
| `hs-classification__plush-bears-0004` | HSCodeComp #71 | 美国 HTS 10 位税号归类 |
| `hs-classification__car-mirror-0005` | HSCodeComp #590 | 美国 HTS 10 位税号归类 |
| `ecom-metrics__bsr-ranking-0001` | EcomBench #17 | 单选题：BSR 公式估算排名 |
| `ecom-fees__malaysia-transaction-fee-0002` | EcomBench #25 | 单选题：马来西亚订单交易费 |
| `ecom-ads__amc-search-attribution-0003` | EcomBench #51 | 单选题：AMC 搜索词归因 |

所有种子题都还只是 **dev / unverified**。按架构约定，它们需要先做人工复核、重复 gate，并决定是否冻结到 `test`；上游给的是参考答案，并不等于本仓库已独立验证其正确性。

## 当前 gate 结果（2026-12-29）

8 道 dev 种子题都通过了 `python3 -m cbbench gate`：

- 每道题 `oracle` reward = **1.0**，`nop` reward = **0.0**
- 5 道 HSCode 题：每道 F2P **6/6**（nop 时 0/6）、P2P **1/1**
- 3 道 EcomBench 题：每道 F2P **3/3**（nop 时 0/3）、P2P **1/1**
- 汇总：[reports/seed-gate-summary.json](reports/seed-gate-summary.json)
- 每道题的完整机器证据：本地 `runs/gate/<task_id>/gate.json`（`runs/` 被 gitignore；重跑 `cbbench gate` 可复现）

这只说明评分契约正确；`verified` 仍为 `false`，不等于题目已经人工复核。

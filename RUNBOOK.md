# RUNBOOK：从空仓库到第一道可运行题目

本文所有命令都在 `projects/crossborder-bench/` 目录下执行。

## 0. 环境准备

需要：

- Python 3.11+（本 scaffold 用标准库 `tomllib`）；
- Docker（能 `docker info`，Harbor 默认用 Docker sandbox）；
- [Harbor CLI](https://docs.harborframework.com/)：`harbor run` 是执行层。

```bash
uv tool install harbor      # 或 pip install harbor
harbor --version
docker info
```

本仓库的 smoke 是用 Harbor **0.32.0**、Python 3.12 验证的。若最新版有破坏性变化，可先固定：

```bash
uv tool install harbor==0.32.0
```

提示：第一次 Harbor 运行会拉取/构建 Docker 镜像；确认磁盘、Docker 资源足够。运行日志在 `runs/` 下。

## 1. 先跑通 smoke（验证你的环境）

`examples/smoke__write-output-0001/` 是一个与跨境领域无关的小题，只用于证明 harness 正常。

```bash
python3 -m cbbench validate --path examples/smoke__write-output-0001
python3 -m cbbench gate examples/smoke__write-output-0001
```

预期：

- `validate`：0 error；
- `gate`：`GATE PASS`；
- `oracle` reward=1、F2P 3/3、P2P 1/1；
- `nop` reward=0、F2P 0/3、P2P 1/1；
- 报告写在 `runs/gate/smoke__write-output-0001/gate.json`。

如果失败：先看 `runs/gate/.../oracle/<trial>/verifier/test-stdout.txt`、`trial.log` 和命令输出。常见原因：Docker 没启动、Harbor 不在 PATH、镜像构建失败。

`harbor run -p ... -a oracle` 中 `oracle` 会执行 `solution/solve.sh`；`nop` 什么都不做。`-m dummy` 只是占位，oracle/nop 不调用模型。

## 2. 创建第一道题

### 2.1 选题

先选一个**结果可状态验证**的真实工作流，而不是“写一段文案”这种主观任务。好的首题例子：

- 根据给定商品信息与平台规则，生成一个字段/字符数/禁用词都确定的 listing JSON；
- 根据成本表、运费表、税率表算出到岸成本并写入指定格式；
- 根据库存和补货规则输出采购建议；
- 将订单/工单按照明确规则分类并落到对应队列 JSON。

为第一题选定 `category`（见 `benchmark.toml` 的 `[taxonomy]`）和难度（`easy|medium|hard`）。

### 2.2 脚手架

```bash
python3 -m cbbench new-task \
  product-listing__amazon-title-0001 \
  --split dev --category product-listing --difficulty medium \
  --title "修复 Amazon US 标题违规词" \
  --author "你的名字"
```

会从 `tasks/_template/` 复制到 `tasks/dev/product-listing__amazon-title-0001/`。**先放 dev**；冻结评测集之后再考虑复制到 test（或重新建 test 版本）。

### 2.3 填 4 个文件 + fixtures

#### A. `instruction.md`

必须自包含。明确写出：

- 输入文件在哪里（例如 `/app/data/catalog.json`）、什么格式；
- 要交付到哪个路径、JSON/CSV 的精确 schema 和排序/四舍五入规则；
- 哪些边界情况要处理（空值、缺字段、多语言等）；
- 时间预算/不能修改输入/不能联网等约束。

不要写“请做得专业一点”这类无法判定的目标；所有评分点都要能从 instruction 推出。

#### B. `environment/`

把冻结输入放进 `environment/data/` 并让 Dockerfile 复制到 `/app/data/`：

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY data/ /app/data/
RUN mkdir -p /app/out
```

`environment/` 不能放答案、期望输出和测试。不要连接真实平台；用本地快照/本地 mock。

#### C. `tests/verify.py`（evaluator）

用 `gradelib.Grader` 写检查，至少一个 `f2p`，建议至少一个 `p2p`：

```python
from pathlib import Path
from gradelib import Grader

g = Grader("product-listing__amazon-title-0001")

@g.check("title_under_limit", "f2p", "标题字符数不超过规则上限")
def _():
    import json
    data = json.loads(Path("/app/out/listing.json").read_text(encoding="utf-8"))
    assert 0 < len(data["title"]) <= 200
    return True, f"len={len(data['title'])}"

@g.check("inputs_untouched", "p2p", "输入快照未被修改")
def _():
    actual = Path("/app/data/catalog.json").read_bytes()
    expected = Path("/tests/fixtures/catalog.json").read_bytes()
    assert actual == expected
    return True, "ok"

if __name__ == "__main__":
    raise SystemExit(g.finalize())
```

把原始输入的副本放一份到 `tests/fixtures/` 供 verifier 比对。**verifier 能看到的是 task.toml 里 `artifacts` 列出的路径**；默认是 `/app/out` 和 `/app/data`。如果题目还要写 `/app/db/...` 或 mock service 状态，就把它加入 `artifacts`。

分类规则：

| kind | 含义 | baseline(nop) | oracle |
|---|---|---|---|
| `f2p` | 目标检查 | 失败 | 通过 |
| `p2p` | 回归检查（输入未动、旧功能不坏） | 通过 | 通过 |
| `policy` | 硬性安全/合规（可选） | 通过 | 通过 |

不要用 LLM 打分做官方 `resolved`；只做确定性断言。不要把 fixture 答案放进 agent 可见目录。

#### D. `solution/solve.sh`（gold）

在题目环境里运行，必须能让上面所有 check 通过。优先用 Python/标准库，只使用 `/app/data` 中题目给出的信息，不要读 `/tests` 或 `/solution`。

#### E. `task.toml`

至少确认：

```toml
schema_version = "1.4"
artifacts = ["/app/out", "/app/data"]   # 按题目增删；verifier 需要的一切都在这

[verifier]
timeout_sec = 300.0
environment_mode = "separate"

[agent]
timeout_sec = 1800.0

[environment]
network_mode = "no-network"             # 或 allowlist + 审核
```

以及 `[metadata] task_id / split / category / difficulty / source / data_snapshot / verified`。`verified` 未审核前保持 `false`。

### 2.4 校验 + gate

```bash
python3 -m cbbench validate
python3 -m cbbench gate tasks/dev/product-listing__amazon-title-0001
```

`gate` 依次跑 `oracle` 与 `nop`。通过条件：

- oracle：reward=1，所有 check 通过；
- nop：reward=0，所有 f2p 失败，所有 p2p/policy 通过；
- 两边 check id 一致。

若 gate 失败，看它输出的 `runs/gate/<task_id>/...` 里的 `details.json`、`test-stdout.txt`、`trial.log`。常见原因：

- `verify.py` 依赖 `/app/data/...`，但 `artifacts` 没声明该路径 → separate verifier 看不到；
- nop 下某个 f2p 已经通过 → 这个 check 不是真正的 F2P；
- p2p 在 nop 下失败 → 初始状态没准备好或测试依赖输出文件；
- gold 只过了 F2P，但破坏了一个 p2p。

冻结进 `test` 前：再用另一份/独立实现的 gold 验证一次，并按 checklist 人工 review。

## 3. 用 agent 跑 benchmark

先用 `dev`：

```bash
harbor run -p tasks/dev -a codex -m <model> -n 4 \
  -o runs/dev --job-name dev-baseline
```

或单题：

```bash
harbor run -p tasks/dev/product-listing__amazon-title-0001 \
  -a claude-code -m <model> -o runs/dev --job-name debug-single
```

`-a` 支持 Harbor 内置的 agent 名；`-m` 是 LiteLLM 格式的 model 名，具体以 `harbor run --help` / `harbor agent list` 为准。运行需要相应 provider API key。

查看：

```bash
harbor view runs/dev            # 本地浏览器 UI：Job / Trial / trajectory / verifier
python3 -m cbbench report runs/dev/dev-baseline
```

`cbbench report` 会打印逐 trial 的 reward、F2P/P2P、error，并在 job 目录写 `cbbench_summary.json`。默认 `harbor run` 生成的 job 目录是 `-o` 下的 `<job-name>/`。

## 4. 冻结 test split 与报榜

1. 只在 dev 上调试；当题目与 grader 稳定后，复制或新建到 `tasks/test/`；
2. 做一次完整 `validate` + 至少 3 次 `gate`（oracle/nop 都要稳定）；
3. 做 2 人 review（`docs/task-review-checklist.md`），把 `metadata.verified` 设为 `true`；
4. 更新 `benchmark.toml` 的 `version`（例如 `0.1.0`），并记录本次冻结的 task 列表；
5. 用固定 agent/model/预算跑完整 test，报告：

```bash
harbor run -p tasks/test -a <agent> -m <model> -n 1 \
  -o runs/test --job-name test-v0.1
python3 -m cbbench report runs/test/test-v0.1
```

6. 报榜至少包含 `resolved_rate`、`n_trials`、`errors`、`f2p/p2p pass rate`、agent/model、Harbor 版本、数据版本和日期。不要只报“最好一次”，不要把 error 从分母悄悄抹掉。

## 5. 填题检查清单（速版）

- [ ] `cbbench validate` 0 error
- [ ] `cbbench gate <task>` GATE PASS
- [ ] 重复运行 3 次一致
- [ ] instruction 自包含、无隐藏 rubric
- [ ] 输入快照冻结、无凭证、无真实客户 PII
- [ ] gold 只用题面信息也能过（不是硬编码读取 `/tests`）
- [ ] 至少一个 F2P 和一个 P2P（P2P 少也要说明）
- [ ] `verified=true` 只在 review 后设置

完整版看 [`docs/task-review-checklist.md`](docs/task-review-checklist.md)。

# CrossBorderBench 架构

## 1. 目标：复制 SWE-bench 的“标准”，不是复制它的领域

SWE-bench 的可信度来自五件事：

1. **每个任务自包含**：题面、仓库快照、环境、测试脚本；
2. **分数来自可执行验证**：不是模型自评，不是 preferences；
3. **`resolved` 是二元的**：指定的 F2P/P2P 测试都通过才算解决；
4. **gold / baseline 都可复现**：gold 必过、空操作必不过；
5. **公开、冻结、可复验**：数据版本、环境、评分脚本固定，其他人能重跑。

CrossBorderBench 把这套标准迁移到跨境业务 agent 任务。一个任务不再是“改一个 Python bug”，而可能是“根据商品资料生成合规 listing”“计算到岸成本并写报告”“把异常订单分派到正确队列”。但**判分契约不变**：在冻结环境里执行，产出可检查状态，用隐藏的确定性 verifier 得出 `resolved`。

## 2. 分层架构

```text
                    ┌──────────────────────────────┐
  tasks/dev,        │  Dataset layer               │
  tasks/test  ────► │  benchmark.toml + task dirs  │
                    └──────────────┬───────────────┘
                                   │ -p / -d
                                   ▼
┌────────────────────────────────────────────────────────────────┐
│  Execution layer: Harbor                                       │
│  harbor run -p tasks/dev -a <agent> -m <model> -n <k>          │
│  Job = one agent/model on many tasks → many Trials              │
│  Docker sandbox, agent adapter, trajectory, artifact capture   │
└───────────────┬───────────────────────────┬────────────────────┘
                │ instruction.md            │ artifacts  (/app/out, /app/data, ...)
                ▼                           ▼
       ┌─────────────────┐       ┌───────────────────────────────┐
       │ Agent           │       │ Verifier (separate container  │
       │ (Claude Code,   │       │  built from tests/Dockerfile) │
       │  Codex, ...)    │       │  tests/test.sh → verify.py    │
       └─────────────────┘       │  → reward.txt + details.json  │
                                 └───────────────┬───────────────┘
                                                 │ trial result.json
                                                 ▼
                              ┌──────────────────────────────────┐
                              │ Reporting: cbbench report        │
                              │ resolved_rate, F2P/P2P, errors   │
                              └──────────────────────────────────┘
```

执行层直接复用了 [Harbor](https://docs.harborframework.com/core-concepts/index)：它已经是现成的 benchmark runner（job/trial、sandbox、agent 适配、trajectory、artifact），不必再造。**自研的部分只有：任务数据规范、评分契约、质量门禁和汇总脚本。**

## 3. 一次 trial 的生命周期

1. `harbor run -p tasks/dev -a codex -m <model> -n 4` 创建一个 job，为 `task × agent × model × sample` 生成 trials。
2. Harbor 用 `environment/Dockerfile` 构建题目环境；`environment/data/` 被复制到 `/app/data`（输入快照）。
3. agent 在 sandbox 中收到 `instruction.md`。默认 `network_mode = "no-network"`；它只能操作环境内文件与模拟服务。
4. agent 结束后，Harbor 按 `task.toml` 的 `artifacts` 收集产物（本模板收集 `/app/out` 和 `/app/data`）。
5. Harbor 另起一个 **separate verifier** 容器（由 `tests/Dockerfile` 构建）。该容器里只有 verifier 镜像和刚收集的 artifacts，没有 agent 的整个可写层。
6. `tests/test.sh` 调 `tests/verify.py`；`verify.py` 手工/自动跑 F2P、P2P、policy 检查，写出：
   - `/logs/verifier/reward.txt`：`1` 或 `0`，Harbor 的 reward；
   - `/logs/verifier/details.json`：每个 check 的结果、证据、计数。
7. Harbor 在 `jobs/<job>/<trial>/result.json` 记录 reward 和轨迹；`cbbench report <job_dir>` 汇总成 `cbbench_summary.json`。

**为什么用 separate verifier**：agent 看不到 `tests/`，也不能通过改运行环境/日志骗分。代价是 verifier 只能看到显式声明的 artifacts，所以 `task.toml` 必须列全。

## 4. 与 SWE-bench 的字段对应

| SWE-bench | CrossBorderBench |
|---|---|
| `instance_id` | `metadata.task_id`，格式 `<domain>__<slug>-<4位序号>`，例如 `product-listing__amazon-title-0001` |
| `problem_statement` | `instruction.md`（自包含、给出交付路径与精确 schema） |
| `base_commit` + repo | `environment/Dockerfile` + `environment/data/` 快照（冻结版本，理想情况下 base image 也 pin digest） |
| gold `patch` | `solution/solve.sh`（`oracle` agent 执行它） |
| `test_patch` + tests | `tests/verify.py` + `tests/fixtures/`（agent 不可见，由 separate verifier 执行） |
| `FAIL_TO_PASS` | 声明为 `kind: "f2p"` 的 check：**baseline（nop）失败，gold（oracle）通过** |
| `PASS_TO_PASS` | 声明为 `kind: "p2p"` 的 check：**baseline 通过，gold 仍通过**（防回归/防破坏输入） |
| `eval_script` | `tests/test.sh` + `tests/verify.py` |
| `resolved` | `details.resolved`：至少一个 F2P，且所有 F2P / P2P / policy check 全部通过 |
| `swebench.harness.run_evaluation` | `harbor run ...` + separate verifier + `cbbench report` |
| `--instance_ids` | Harbor 的 task 路径 / 任务过滤参数 |
| dev/test split | `tasks/dev/`（可迭代）/ `tasks/test/`（冻结后只用于最终报告） |

**F2P 是评测声明的集合，不是“所有测试”。** 只有列在 verifier 中 `kind: "f2p"` 的断言才算目标；其它未列出的失败不影响 resolved。反过来，不能为了让 gold 过就悄悄删 F2P。

## 5. 任务目录规范

```text
tasks/<split>/<task_id>/
├── instruction.md            # agent 看到的唯一题面
├── task.toml                 # Harbor 配置 + 我们的 metadata
├── environment/
│   ├── Dockerfile
│   └── data/                 # 冻结的输入快照；不要放答案/测试/凭证
├── tests/
│   ├── Dockerfile            # separate verifier 镜像
│   ├── test.sh               # 入口；调用 verify.py，保证 reward.txt 存在
│   ├── verify.py             # 本题的 F2P/P2P/policy 断言
│   ├── gradelib.py           # Grader 小工具，模板自带
│   └── fixtures/             # verifier 用的原始/期望值副本，agent 不可见
└── solution/
    └── solve.sh              # gold solution（oracle 用）
```

`task.toml` 的关键字段：

- `artifacts = ["/app/out", "/app/data"]`：separate verifier 能看到的路径；按题目增删。**所有判分需要的状态都必须在 artifacts 中**。
- `[verifier] environment_mode = "separate"`、`timeout_sec`
- `[agent] timeout_sec`：单次尝试时间预算
- `[environment] network_mode = "no-network"`（或 `allowlist`）：默认离线；要联网的题必须显式 allowlist 并在审核中说明原因。
- `[metadata] task_id / split / category / difficulty / tags / verified / source / created_at / data_snapshot`

`yaml` 的模板占位符由 `python3 -m cbbench new-task` 自动替换；不要手工留下 `{{...}}`。

### 5.1 检查结果契约

`verify.py` 使用 `gradelib.Grader`：

```python
from gradelib import Grader
g = Grader("<task_id>")

@g.check("output_exists", "f2p", "交付物存在")
def _():
    ...
    return True, "ok"

@g.check("inputs_untouched", "p2p", "输入快照未被修改")
def _():
    ...
```

`kind` 只能是 `f2p`、`p2p`、`policy`。`gradelib` 负责：

- 每个 check 有 `id / kind / description / passed / evidence`；
- `details.json` 含每个 check 的结果和计数；
- `reward.txt` 写 `1` 或 `0`；
- `resolved = bool(f2p) and all(f2p pass) and all(p2p pass) and all(policy pass)`。

退出码/异常不会悄悄变成“通过”：`gradelib` 把异常记为失败；`test.sh` 在崩溃时兜底写 `0`。

### 5.2 针对跨境任务的补充约定

- 不连接真实业务系统。用 `environment/data/` 中的冻结快照，或在本题目环境内起 mock service（Docker Compose sidecar），把所有依赖固定。
- 不把“联系真实客户/供应商/平台”作为交付物；可以写邮件草稿、工单 JSON、listing CSV 等可验证产物。
- 涉及价格、汇率、关税、平台政策的题，`metadata.data_snapshot` 写清数据截止日；规则需要在 instruction 中写明，或作为 `/app/data/` 的规则文件提供。
- 含 PII 的数据先脱敏；不要放入 API key / 真实账号 / 真实订单号。
- 对开放式文案题，**官方 resolved 仍应基于可判定的业务约束**（字符数、禁用词、必含字段、数值一致等），不要用 LLM 打分当主判据；自由文本质量可作为单独的可选标签（v1 不推荐）。

## 6. 评分语义与报告

- **主指标：`resolved_rate`**。对每个 task，一次 trial 的 reward 是 `1.0`（resolved）或 `0.0`；job 的均值就是 resolved rate。
- **辅助诊断：F2P pass rate、P2P pass rate**。它们用于定位模型强项/弱项，不改变主指标的二元语义。
- **错误不静默丢弃**：`exception` / 无 `verifier_result` 的 trial 单列 `errors`，报告里同时给出。正式榜单应预注册“基础设施错误如何处理”；最简单且保守的做法是记 0 留在分母。
- **n samples**：`--n-samples k` 时，按 trial 取平均；不要只报最好的一次。若另报 pass@k，必须注明定义与 k。
- 建议同时报 `n`、任务数、`errors` 和 bootstrap/Wilson 置信区间；样本少时不要只报一个百分数。
- `cbbench report` 的输出是 `cbbench_summary.json`，包含逐 trial 结果、resolved_rate、F2P/P2P pass rate、errors。

## 7. 质量门禁（放进 test split 之前）

`cbbench validate`（静态）+ `cbbench gate`（动态）只是自动化部分，最终还需要人工审核。

**Gate 的硬条件**：

1. `harbor run -p <task> -a oracle -m dummy`：reward 必须是 `1.0`，全部 check pass。
2. `harbor run -p <task> -a nop -m dummy`：reward 必须是 `0.0`；**每个 F2P 都失败**；**每个 P2P 和 policy 都通过**。
3. oracle 与 nop 跑的是同一套 check id（防止 verifier 自己变化）。
4. 重复跑至少 3 次结果一致（当前 `gate` 跑 1 次；冻结前人工重复）。

**人工审核**（见 checklist）：

- instruction 是否自包含？输入路径、交付路径、JSON schema、边界条件是否没有“猜”的部分？
- 题面是否把评分规则都说明了？不能在 `verify.py` 里加 instruction 未提到的隐藏要求。
- 是否使用了真实内部数据/凭证？是否脱敏、是否有权使用？
- 是否可从公开资料搜到答案？题面是否带 canary 并避免泄露 `tests/` / `solution/`？
- 另一个没看过 gold 的人能否写出满足 instruction 的解法并通过 verifier？
- 一个只做一部分的解法会不会意外拿到 `resolved`？（避免太宽的 pass 条件）
- `metadata.verified` 只有在两名 reviewer 复核后才能设为 `true`。

**生命周期**：`draft` → `validate pass` → `gate pass` → 2 人 review → `verified=true` → 才能进入冻结的 `tasks/test/`。

## 8. 防作弊 / 防污染

- `tests/` 与 `solution/` 不进 agent 的 sandbox（separate verifier；oracle 除外）。
- 默认离线；需要接入的域名必须写 `allowlist` 并审核。
- 每道题 `instruction.md`（以及 `task.toml`）带 canary GUID；Harbor 会自动移除 instruction 顶部注释，教程见 [Harbor instruction 文档](https://docs.harborframework.com/tasks/instruction.md)。
- 不在 `environment/` 中放答案、期望值、测试 fixture；fixture 只放 `tests/fixtures/`。
- 不要把 benchmark 的 `test` 题用于 prompt 调试或模型选择；用 `dev`。
- 对可能被“读文件/搜索缓存拿答案”的题，考虑题目随机变体和多版本 fixture。
- 公开前确认数据授权和隐私。

## 9. 当前 scaffold 的边界

已实现：任务模板、smoke 示例、`validate`、`gate`（Harbor oracle/nop）、`report`、中文指南。

还没实现：真实任务、公开 leaderboard、多样本置信区间、镜像 digest pin、人工审核系统、mock service 脚手架（可用 Harbor Docker Compose 扩展）。这些不阻塞先填题；按 `tasks/dev` 开始即可。

# 任务审核清单（进入 test split 前）

任务：________________　审核人：________________　日期：____________

## A. 题目与目标

- [ ] 这是一道真实的跨境业务流程题，还是明确标注的合成题？
- [ ] `instruction.md` 自包含：输入位置、输出位置、schema、边界条件、时间预算都能从题面推出。
- [ ] 题面没有隐含要求（只写在 `verify.py` 里但题面没说的条件必须删除或补进题面）。
- [ ] 目标是结果，不是“用某种特定工具/步骤”。
- [ ] 任务没有歧义地描述了成功标准。
- [ ] 题目来源有记录（`source`）；没有侵犯版权/隐私/数据授权。

## B. 环境与数据

- [ ] `environment/data/` 只包含输入快照，不含答案/期望值/测试。
- [ ] 没有真实 API key、账号、订单号、客户 PII；需要脱敏的已脱敏。
- [ ] 默认 `network_mode = "no-network"`；如需 allowlist，已写明理由与域名。
- [ ] `data_snapshot` 已填写（价格/规则/政策截止日）。
- [ ] 依赖固定在镜像/文件内；基础镜像最好 pin digest。
- [ ] 可重复构建，没有依赖环境里“刚好存在”的软件。

## C. Evaluator（`tests/verify.py`）

- [ ] 使用 `gradelib.Grader`，有明确 `f2p` / `p2p` / `policy` kind。
- [ ] 至少一个 `f2p`；建议至少一个 `p2p`（如没有，原因已写明）。
- [ ] 所有 `f2p` 在 nop baseline 下失败，在 gold 下通过。
- [ ] 所有 `p2p` 在 baseline 和 gold 下都通过。
- [ ] 没有隐藏要求；没有用 LLM judge 作为官方 `resolved`。
- [ ] 检查不依赖时间、网络、随机数、本地路径等不稳定因素（若有 seed/固定时钟）。
- [ ] verifier 只依赖 `artifacts` 中声明的产物；缺失 `artifacts` 已补齐。
- [ ] fixture 的原始副本在 `tests/fixtures/`，不在 agent 可见的 `/app`。
- [ ] 一个只完成部分目标的解法不会意外拿到 `resolved`。

## D. Gold 与 gate

- [ ] `solution/solve.sh` 可在题目环境内运行；只使用题面提供的信息。
- [ ] `cbbench validate` 0 error。
- [ ] `cbbench gate <task>` 为 `GATE PASS`。
- [ ] 至少重复 `gate` 3 次结果一致（oracle=1，nop=0）。
- [ ] 另一份（或独立实现的）gold 也能通过（推荐）。
- [ ] 无 cheat 路径：gold 不读取 `/tests`、不读取 `solution`、不访问外部答案。

## E. 元数据与冻结

- [ ] `metadata.task_id` / `split` / `category` / `difficulty` 正确。
- [ ] `metadata.verified` 由两名 reviewer 复核后才设为 `true`。
- [ ] 进入 `tasks/test/` 后，记录在 benchmark 版本中；之后不再边测边改。
- [ ] 题目与 evaluator 已做 canary 标记，不会被误当作训练数据。
- [ ] 简历/隐私/法律风险已确认（尤其跨境数据、第三方平台规则）。

## F. 结论

- [ ] 通过，可进入 test split
- [ ] 修改后再审：________________________________________

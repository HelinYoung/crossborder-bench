"""Developer CLI for CrossBorderBench.

Uses only the Python standard library so it can run before any project
dependencies are installed. Harbor is only needed for the `gate` command and
for actually running agents against tasks.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tomllib
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


def find_project_root() -> Path:
    here = Path.cwd().resolve()
    for candidate in (here, *here.parents):
        if (candidate / "benchmark.toml").is_file():
            return candidate
    raise SystemExit("找不到 benchmark.toml；请在 crossborder-bench 项目目录内运行。")


def load_manifest(root: Path) -> dict[str, Any]:
    return tomllib.loads((root / "benchmark.toml").read_text(encoding="utf-8"))


def _issue(level: str, message: str, path: Path | None = None) -> dict[str, str]:
    return {"level": level, "message": message, "path": str(path) if path else ""}


def validate_task(
    task_dir: Path, manifest: dict[str, Any], expected_split: str | None = None
) -> list[dict[str, str]]:
    task_dir = Path(task_dir).resolve()
    issues: list[dict[str, str]] = []

    def add(level: str, message: str) -> None:
        issues.append(_issue(level, message, task_dir))

    required = (
        "task.toml",
        "instruction.md",
        "tests/test.sh",
        "tests/Dockerfile",
        "tests/verify.py",
        "solution/solve.sh",
    )
    for rel in required:
        if not (task_dir / rel).is_file():
            add("error", f"缺少必需文件 {rel}")

    task_toml = task_dir / "task.toml"
    if not task_toml.is_file():
        return issues

    try:
        cfg = tomllib.loads(task_toml.read_text(encoding="utf-8"))
    except Exception as exc:  # malformed TOML
        add("error", f"task.toml 无法解析: {exc}")
        return issues

    name = task_dir.name
    pattern = manifest.get("task_id_pattern")
    if pattern and not re.fullmatch(pattern, name):
        add("error", f"目录名 {name!r} 不符合 benchmark.toml 中的 task_id_pattern")

    meta = cfg.get("metadata") if isinstance(cfg.get("metadata"), dict) else {}
    if cfg.get("schema_version") is None:
        add("error", "task.toml 缺少 schema_version")
    if not cfg.get("task", {}).get("name"):
        add("error", "task.toml 缺 [task].name")
    if meta.get("benchmark") != manifest.get("name"):
        add("error", f"[metadata].benchmark 应为 {manifest.get('name')!r}")
    if meta.get("task_id") != name:
        add("error", f"[metadata].task_id 应等于目录名 {name!r}")
    if expected_split is not None and meta.get("split") != expected_split:
        add("error", f"[metadata].split 应为 {expected_split!r}")
    if not meta.get("category"):
        add("error", "[metadata].category 不能为空")
    elif (
        expected_split is not None
        and meta.get("category") not in manifest.get("taxonomy", {}).get("categories", [])
    ):
        add("warning", f"[metadata].category={meta.get('category')!r} 不在推荐分类中")
    if meta.get("difficulty") not in manifest.get("taxonomy", {}).get("difficulties", []):
        add("warning", f"[metadata].difficulty={meta.get('difficulty')!r} 不在推荐难度中")
    if expected_split == "test" and not meta.get("data_snapshot"):
        add("warning", "[metadata].data_snapshot 建议填写，记录价格/规则/政策的数据截止日")
    if meta.get("verified") is not True and expected_split == "test":
        add("warning", "[metadata].verified 尚未为 true（冻结 test split 前需人工复核）")

    for rel in ("task.toml", "instruction.md", "tests/verify.py", "solution/solve.sh"):
        p = task_dir / rel
        if p.is_file():
            text = p.read_text(encoding="utf-8", errors="replace")
            if "{{" in text:
                add("error", f"{rel} 中仍有未替换的模板占位符")
            if rel == "instruction.md" and "TODO" in text:
                add("warning", "instruction.md 仍包含 TODO")

    instruction = task_dir / "instruction.md"
    if instruction.is_file():
        text = instruction.read_text(encoding="utf-8", errors="replace")
        if not text.split("-->", 1)[-1].strip():
            add("error", "instruction.md 正文为空")
        if manifest.get("canary_guid") and manifest["canary_guid"] not in text:
            add("error", "instruction.md 缺少 benchmark canary GUID")

    verifier = cfg.get("verifier", {})
    if verifier.get("environment_mode") != "separate":
        add("error", "[verifier].environment_mode 必须为 \"separate\"")
    if not cfg.get("artifacts"):
        add("error", "artifacts 不能为空：separate verifier 只能看到显式声明的产物")
    elif not isinstance(cfg.get("artifacts"), list):
        add("error", "artifacts 必须是列表")

    environment = cfg.get("environment", {})
    if environment.get("network_mode") not in {"no-network", "allowlist"}:
        add("error", "environment.network_mode 必须是 no-network 或 allowlist")
    if not environment.get("docker_image"):
        env_dir = task_dir / "environment"
        has_env_spec = any(
            (env_dir / name).is_file()
            for name in ("Dockerfile", "docker-compose.yaml", "docker-compose.yml")
        )
        if not has_env_spec:
            add("error", "缺少 environment/Dockerfile（或 docker-compose 文件）")

    for rel in ("tests/test.sh", "solution/solve.sh"):
        p = task_dir / rel
        if p.is_file() and not os.access(p, os.X_OK):
            add("warning", f"{rel} 没有可执行权限（chmod +x）")

    return issues


def _print_issues(issues: list[dict[str, str]], task_dir: Path) -> tuple[int, int]:
    errors = [i for i in issues if i["level"] == "error"]
    warnings = [i for i in issues if i["level"] == "warning"]
    tag = "OK  " if not errors else "FAIL"
    print(f"[{tag}] {task_dir}")
    for item in errors + warnings:
        prefix = "  ERROR  " if item["level"] == "error" else "  WARN   "
        print(prefix + item["message"])
    return len(errors), len(warnings)


def _task_dirs_for_manifest(root: Path, manifest: dict[str, Any]) -> list[tuple[str, Path]]:
    found: list[tuple[str, Path]] = []
    for split, rel in manifest.get("splits", {}).items():
        base = root / rel
        if not base.is_dir():
            continue
        for task_toml in sorted(base.glob("*/task.toml")):
            found.append((split, task_toml.parent))
    return found


def cmd_validate(args: argparse.Namespace) -> int:
    root = find_project_root()
    manifest = load_manifest(root)

    if args.path:
        path = Path(args.path).resolve()
        if path.is_file() and path.name == "task.toml":
            path = path.parent
        task_dirs = [(None, path)]
    else:
        task_dirs = _task_dirs_for_manifest(root, manifest)

    if not task_dirs:
        print("没有找到任务。将任务放进 tasks/dev/<task_id>/ 或 tasks/test/<task_id>/。")
        print("示例任务：python3 -m cbbench validate --path examples/smoke__write-output-0001")
        return 0

    total_errors = total_warnings = 0
    for split, task_dir in task_dirs:
        issues = validate_task(task_dir, manifest, expected_split=split)
        errors, warnings = _print_issues(issues, task_dir)
        total_errors += errors
        total_warnings += warnings

    print(
        f"\nChecked {len(task_dirs)} task(s): {total_errors} error(s), {total_warnings} warning(s)."
    )
    return 1 if total_errors else 0


def cmd_list(args: argparse.Namespace) -> int:
    root = find_project_root()
    manifest = load_manifest(root)
    for split, task_dir in _task_dirs_for_manifest(root, manifest):
        try:
            cfg = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
            meta = cfg.get("metadata", {})
        except Exception:
            meta = {}
        print(
            f"{task_dir.name:48} {split:5} "
            f"{meta.get('category', '?'):20} {meta.get('difficulty', '?'):8} "
            f"verified={meta.get('verified', False)}"
        )
    return 0


def cmd_new_task(args: argparse.Namespace) -> int:
    root = find_project_root()
    manifest = load_manifest(root)
    pattern = manifest.get("task_id_pattern")
    if pattern and not re.fullmatch(pattern, args.task_id):
        print(
            f"task_id {args.task_id!r} 不符合 manifest 的命名规则: {pattern}",
            file=sys.stderr,
        )
        return 2
    if args.split not in manifest.get("splits", {}):
        print(f"未知 split {args.split!r}，可选: {list(manifest.get('splits', {}))}", file=sys.stderr)
        return 2

    template = root / "tasks" / "_template"
    target = root / manifest["splits"][args.split] / args.task_id
    if target.exists():
        print(f"目标目录已存在: {target}", file=sys.stderr)
        return 2

    shutil.copytree(template, target)
    replacements = {
        "CANARY": str(manifest.get("canary_guid", "")),
        "TASK_ID": args.task_id,
        "SPLIT": args.split,
        "CATEGORY": args.category,
        "DIFFICULTY": args.difficulty,
        "DATE": date.today().isoformat(),
        "AUTHOR": args.author,
        "TITLE": args.title or args.task_id,
    }
    for path in target.rglob("*"):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for key, value in replacements.items():
            text = text.replace("{{" + key + "}}", value)
        path.write_text(text, encoding="utf-8")
    for path in target.rglob("*.sh"):
        path.chmod(path.stat().st_mode | 0o111)

    print(f"已创建任务: {target}")
    print("下一步：")
    print("  1. 编辑 instruction.md（写清楚输入、交付物路径与精确格式）")
    print("  2. 编辑 environment/data/ 和 environment/Dockerfile（放入只读输入快照）")
    print("  3. 编辑 tests/fixtures/、tests/verify.py（F2P/P2P 断言）")
    print("  4. 编辑 solution/solve.sh（gold solution）")
    print("  5. 运行: python3 -m cbbench validate")
    print(f"  6. 运行: python3 -m cbbench gate {target}")
    return 0


def _load_trial_results(run_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    found: list[tuple[Path, dict[str, Any]]] = []
    for path in sorted(run_dir.rglob("result.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, dict) and "verifier_result" in data:
            found.append((path, data))
    return found


def _trial_agent(result: dict[str, Any]) -> tuple[str, str]:
    agent = result.get("config", {}).get("agent", {})
    return str(agent.get("name", "?")), str(agent.get("model_name", "?"))


def _trial_reward(result: dict[str, Any]) -> float | None:
    rewards = result.get("verifier_result")
    if not isinstance(rewards, dict):
        return None
    values = rewards.get("rewards")
    if not isinstance(values, dict) or not values:
        return None
    try:
        return float(values.get("reward", next(iter(values.values()))))
    except Exception:
        return None


def _read_details(trial_result_path: Path) -> dict[str, Any] | None:
    path = trial_result_path.parent / "verifier" / "details.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def cmd_report(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).resolve()
    trials = _load_trial_results(run_dir)
    if not trials:
        print(f"在 {run_dir} 下没有找到包含 verifier_result 的 trial result.json", file=sys.stderr)
        return 1

    rows = []
    n_resolved = n_errors = 0
    total_f2p_pass = total_f2p = total_p2p_pass = total_p2p = 0
    for path, result in trials:
        reward = _trial_reward(result)
        is_error = bool(result.get("exception_info")) or reward is None
        resolved = (reward is not None and reward >= 1.0 and not is_error)
        n_resolved += int(resolved)
        n_errors += int(is_error)
        details = _read_details(path) or {}
        counts = details.get("counts", {})
        f2p_passed = counts.get("f2p_passed")
        f2p_total = counts.get("f2p_total")
        p2p_passed = counts.get("p2p_passed")
        p2p_total = counts.get("p2p_total")
        if f2p_total is not None:
            total_f2p_pass += int(f2p_passed or 0)
            total_f2p += int(f2p_total)
            total_p2p_pass += int(p2p_passed or 0)
            total_p2p += int(p2p_total or 0)
        agent, model = _trial_agent(result)
        task_id = details.get("task_id") or result.get("task_name") or path.parent.name
        rows.append(
            {
                "task_id": task_id,
                "agent": agent,
                "model": model,
                "reward": reward,
                "resolved": resolved,
                "error": is_error,
                "f2p": f"{f2p_passed}/{f2p_total}" if f2p_total is not None else "-",
                "p2p": f"{p2p_passed}/{p2p_total}" if p2p_total is not None else "-",
            }
        )

    print(f"{'task_id':44} {'agent':16} {'reward':>7} {'f2p':>8} {'p2p':>8} {'error':>5}")
    for row in rows:
        print(
            f"{row['task_id']:44} {row['agent']:16} {str(row['reward']):>7} "
            f"{row['f2p']:>8} {row['p2p']:>8} {str(row['error']):>5}"
        )

    n = len(rows)
    rate = (n_resolved / n) if n else 0.0
    r = total_f2p_pass / total_f2p if total_f2p else None
    p = total_p2p_pass / total_p2p if total_p2p else None
    summary = {
        "run_dir": str(run_dir),
        "n_trials": n,
        "n_resolved": n_resolved,
        "resolved_rate": rate,
        "n_errors": n_errors,
        "f2p_pass_rate": r,
        "p2p_pass_rate": p,
        "trial_results": rows,
    }
    (run_dir / "cbbench_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"\nSummary: n={n} resolved={n_resolved} resolved_rate={rate:.3f} "
        f"errors={n_errors} f2p_pass_rate={r} p2p_pass_rate={p}"
    )
    print(f"Wrote {run_dir / 'cbbench_summary.json'}")
    return 0


def _run_harbor(
    harbor_bin: str,
    task_dir: Path,
    agent: str,
    out_dir: Path,
    verbose: bool = False,
) -> None:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    cmd = [
        harbor_bin,
        "run",
        "-p",
        str(task_dir),
        "-a",
        agent,
        "-m",
        "dummy",
        "-o",
        str(out_dir),
        "--job-name",
        agent,
        "--n-concurrent",
        "1",
        "--yes",
    ]
    print("$ " + " ".join(shlex.quote(c) for c in cmd), flush=True)
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if verbose or proc.returncode != 0:
        if proc.stdout:
            print(proc.stdout[-4000:])
        if proc.stderr:
            print(proc.stderr[-4000:], file=sys.stderr)
    if proc.returncode != 0:
        raise RuntimeError(f"harbor run failed with exit code {proc.returncode}")


def _gate_trial(out_dir: Path) -> dict[str, Any]:
    trials = _load_trial_results(out_dir)
    if len(trials) != 1:
        raise RuntimeError(f"expected exactly 1 trial under {out_dir}, found {len(trials)}")
    path, data = trials[0]
    return {
        "result_path": str(path),
        "reward": _trial_reward(data),
        "error": data.get("exception_info"),
        "details": _read_details(path),
    }


def _check_gate(task_id: str, oracle: dict[str, Any], nop: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for label, trial in (("oracle", oracle), ("nop", nop)):
        if trial.get("error"):
            errors.append(f"{label} trial had an exception")
        if trial.get("details") is None:
            errors.append(f"{label} is missing verifier/details.json")

    if oracle.get("reward") != 1.0:
        errors.append(f"oracle reward must be 1.0, got {oracle.get('reward')}")
    if nop.get("reward") != 0.0:
        errors.append(f"nop reward must be 0.0, got {nop.get('reward')}")
    if oracle.get("details") and oracle["details"].get("resolved") is not True:
        errors.append("oracle details.resolved must be true")
    if nop.get("details") and nop["details"].get("resolved") is not False:
        errors.append("nop details.resolved must be false")

    if not errors:
        oc = oracle["details"]["checks"]
        nc = nop["details"]["checks"]
        ok = [(c["id"], c["kind"]) for c in oc]
        nk = [(c["id"], c["kind"]) for c in nc]
        if ok != nk:
            errors.append("oracle and nop check lists differ")
        f2p = [c for c in nc if c["kind"] == "f2p"]
        p2p = [c for c in nc if c["kind"] == "p2p"]
        policy = [c for c in nc if c["kind"] == "policy"]
        if not f2p:
            errors.append("no f2p checks found")
        if not all(not c["passed"] for c in f2p):
            errors.append("every f2p check must FAIL on the untouched baseline (nop)")
        if not all(c["passed"] for c in p2p):
            errors.append("every p2p check must PASS on the untouched baseline (nop)")
        if not all(c["passed"] for c in policy):
            errors.append("every policy check must PASS on the untouched baseline (nop)")
        if not all(c["passed"] for c in oc):
            errors.append("every check must PASS with the oracle solution")

    return errors


def cmd_gate(args: argparse.Namespace) -> int:
    root = find_project_root()
    manifest = load_manifest(root)
    task_dir = Path(args.task_dir).resolve()
    if task_dir.is_file() and task_dir.name == "task.toml":
        task_dir = task_dir.parent
    if not task_dir.is_dir():
        print(f"任务目录不存在: {task_dir}", file=sys.stderr)
        return 2

    issues = validate_task(task_dir, manifest)
    errors, warnings = _print_issues(issues, task_dir)
    if errors:
        print("先修复校验错误，再跑 gate。", file=sys.stderr)
        return 1

    task_id = task_dir.name
    gate_root = root / "runs" / "gate" / task_id
    harbor_bin = args.harbor_bin or os.environ.get("HARBOR_BIN", "harbor")
    records: dict[str, Any] = {}

    for agent in ("oracle", "nop"):
        print(f"\n[{agent}] starting Harbor trial ...", flush=True)
        try:
            _run_harbor(harbor_bin, task_dir, agent, gate_root / agent, args.verbose)
            records[agent] = _gate_trial(gate_root / agent)
        except Exception as exc:
            print(f"GATE FAIL: {exc}", file=sys.stderr)
            return 1
        details = records[agent].get("details") or {}
        print(f"[{agent}] reward={records[agent].get('reward')} resolved={details.get('resolved')}")

    gate_errors = _check_gate(task_id, records["oracle"], records["nop"])
    report = {
        "task_id": task_id,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "passed": not gate_errors,
        "errors": gate_errors,
        "oracle": {
            "reward": records["oracle"].get("reward"),
            "details": records["oracle"].get("details"),
        },
        "nop": {
            "reward": records["nop"].get("reward"),
            "details": records["nop"].get("details"),
        },
    }
    gate_file = gate_root / "gate.json"
    gate_file.parent.mkdir(parents=True, exist_ok=True)
    gate_file.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if gate_errors:
        print("GATE FAIL")
        for e in gate_errors:
            print(" -", e)
        print(f"Report: {gate_file}")
        return 1
    print(f"GATE PASS: {task_id}  (oracle=1, nop=0, all F2P fail at baseline, all P2P pass at baseline)")
    print(f"Report: {gate_file}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cbbench")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate", help="静态校验 task 目录")
    p.add_argument("--path", help="只校验指定 task 目录（默认校验 tasks/dev 和 tasks/test）")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("list", help="列出 tasks/dev 和 tasks/test 中的任务")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("new-task", help="从 tasks/_template 复制出一个新任务")
    p.add_argument("task_id")
    p.add_argument("--split", choices=("dev", "test"), default="dev")
    p.add_argument("--category", default="general")
    p.add_argument("--difficulty", choices=("easy", "medium", "hard"), default="medium")
    p.add_argument("--title", default="")
    p.add_argument("--author", default=os.environ.get("USER", "TODO"))
    p.set_defaults(func=cmd_new_task)

    p = sub.add_parser("gate", help="用 Harbor 跑 oracle 和 nop，验证 F2P/P2P 契约")
    p.add_argument("task_dir")
    p.add_argument("--harbor-bin", default="")
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(func=cmd_gate)

    p = sub.add_parser("report", help="汇总一个 Harbor job 目录下的 trial 结果")
    p.add_argument("run_dir")
    p.set_defaults(func=cmd_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))

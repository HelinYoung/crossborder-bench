"""Tiny stdlib-only grading helper shared by every task.

Contract:
  * Each check has id, kind, description and passed.
  * kind is one of: f2p, p2p, policy.
  * resolved = at least one f2p check, and every check passed.
  * details.json is diagnostic evidence; reward.txt is the Harbor reward (1 or 0).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable


def verifier_dir() -> Path:
    return Path(os.environ.get("CBB_VERIFIER_DIR", "/logs/verifier"))


class Grader:
    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        self.checks: list[dict] = []

    def check(self, check_id: str, kind: str, description: str) -> Callable:
        """Decorator that runs one check now and records its outcome."""
        if kind not in {"f2p", "p2p", "policy"}:
            raise ValueError(f"unknown check kind: {kind}")

        def decorator(fn: Callable):
            try:
                value = fn()
                if isinstance(value, tuple):
                    passed, evidence = value
                else:
                    passed, evidence = value, ""
                passed = bool(passed)
            except AssertionError as exc:
                passed = False
                evidence = str(exc) or "assertion failed"
            except Exception as exc:  # a crashing check is a failed check
                passed = False
                evidence = f"{type(exc).__name__}: {exc}"
            self.checks.append(
                {
                    "id": check_id,
                    "kind": kind,
                    "description": description,
                    "passed": passed,
                    "evidence": str(evidence),
                }
            )
            return fn

        return decorator

    def finalize(self) -> int:
        out = verifier_dir()
        out.mkdir(parents=True, exist_ok=True)
        f2p = [c for c in self.checks if c["kind"] == "f2p"]
        p2p = [c for c in self.checks if c["kind"] == "p2p"]
        policy = [c for c in self.checks if c["kind"] == "policy"]
        resolved = (
            bool(f2p)
            and all(c["passed"] for c in f2p)
            and all(c["passed"] for c in p2p)
            and all(c["passed"] for c in policy)
        )
        details = {
            "schema_version": 1,
            "task_id": self.task_id,
            "resolved": resolved,
            "counts": {
                "f2p_passed": sum(c["passed"] for c in f2p),
                "f2p_total": len(f2p),
                "p2p_passed": sum(c["passed"] for c in p2p),
                "p2p_total": len(p2p),
                "policy_passed": sum(c["passed"] for c in policy),
                "policy_total": len(policy),
            },
            "checks": self.checks,
        }
        (out / "details.json").write_text(
            json.dumps(details, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (out / "reward.txt").write_text("1\n" if resolved else "0\n", encoding="utf-8")
        print(
            f"{self.task_id}: resolved={resolved} "
            f"f2p={details['counts']['f2p_passed']}/{details['counts']['f2p_total']} "
            f"p2p={details['counts']['p2p_passed']}/{details['counts']['p2p_total']} "
            f"policy={details['counts']['policy_passed']}/{details['counts']['policy_total']}"
        )
        for check in self.checks:
            if not check["passed"]:
                print(f"  FAILED {check['id']}: {check['evidence']}")
        return 0 if resolved else 1

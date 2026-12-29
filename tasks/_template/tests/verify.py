# harbor-canary GUID {{CANARY}}
"""Task-specific verifier.

Replace the example checks below. Rules:
  * f2p: must FAIL on the untouched environment and PASS with the gold solution.
  * p2p: must PASS both before and after the gold solution (regression guard).
  * policy: only for hard safety / constraint violations (optional).
Do not call an LLM here. Assertions must be deterministic.
"""

from pathlib import Path

from gradelib import Grader

TASK_ID = "{{TASK_ID}}"
OUT_DIR = Path("/app/out")

g = Grader(TASK_ID)


@g.check("output_exists", "f2p", "约定的交付文件存在")
def check_output_exists():
    path = OUT_DIR / "result.json"
    assert path.is_file(), f"missing deliverable: {path}"
    return True, str(path)


@g.check("output_schema", "f2p", "交付物包含约定字段，JSON 可解析")
def check_output_schema():
    import json

    data = json.loads((OUT_DIR / "result.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict), "result.json must contain a JSON object"
    # TODO: assert required keys / types
    return True, "json object"


@g.check("input_snapshot_untouched", "p2p", "输入快照未被修改")
def check_inputs_untouched():
    # TODO: compare /app/data against the canonical copy under /tests/fixtures
    return True, "not implemented yet"


if __name__ == "__main__":
    raise SystemExit(g.finalize())

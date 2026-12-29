import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))

from cbbench.cli import (  # noqa: E402
    _check_gate,
    load_manifest,
    validate_task,
)


class ValidateTests(unittest.TestCase):
    def test_smoke_example_is_valid(self):
        manifest = load_manifest(ROOT)
        task = ROOT / "examples" / "smoke__write-output-0001"
        issues = validate_task(task, manifest)
        errors = [i for i in issues if i["level"] == "error"]
        self.assertEqual(errors, [])

    def test_missing_verifier_is_an_error(self):
        manifest = load_manifest(ROOT)
        with tempfile.TemporaryDirectory() as tmp:
            task = Path(tmp) / "smoke__write-output-0001"
            shutil.copytree(ROOT / "examples" / "smoke__write-output-0001", task)
            (task / "tests" / "verify.py").unlink()
            issues = validate_task(task, manifest)
            self.assertTrue(any(i["level"] == "error" for i in issues))

    def test_public_network_is_rejected(self):
        manifest = load_manifest(ROOT)
        with tempfile.TemporaryDirectory() as tmp:
            task = Path(tmp) / "smoke__write-output-0001"
            shutil.copytree(ROOT / "examples" / "smoke__write-output-0001", task)
            task_toml = task / "task.toml"
            text = task_toml.read_text(encoding="utf-8")
            task_toml.write_text(
                text.replace('network_mode = "no-network"', 'network_mode = "public"'),
                encoding="utf-8",
            )
            issues = validate_task(task, manifest)
            self.assertTrue(any("network_mode" in i["message"] for i in issues))


class GateLogicTests(unittest.TestCase):
    @staticmethod
    def _trial(passed_kinds):
        checks = [
            {"id": "a", "kind": "f2p", "passed": passed_kinds["f2p"]},
            {"id": "b", "kind": "p2p", "passed": passed_kinds["p2p"]},
        ]
        return {
            "reward": 1.0 if all(passed_kinds.values()) else 0.0,
            "error": None,
            "details": {"resolved": all(passed_kinds.values()), "checks": checks},
        }

    def test_valid_gate(self):
        oracle = self._trial({"f2p": True, "p2p": True})
        nop = self._trial({"f2p": False, "p2p": True})
        self.assertEqual(_check_gate("x", oracle, nop), [])

    def test_f2p_that_passes_on_baseline_is_rejected(self):
        oracle = self._trial({"f2p": True, "p2p": True})
        nop = self._trial({"f2p": True, "p2p": True})
        self.assertTrue(_check_gate("x", oracle, nop))


class NewTaskTests(unittest.TestCase):
    def test_new_task_creates_valid_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            shutil.copy(ROOT / "benchmark.toml", tmp_root / "benchmark.toml")
            shutil.copytree(ROOT / "tasks" / "_template", tmp_root / "tasks" / "_template")
            (tmp_root / "tasks" / "dev").mkdir(parents=True)
            (tmp_root / "tasks" / "test").mkdir(parents=True)

            env = os.environ.copy()
            env["PYTHONPATH"] = str(ROOT)
            task_id = "product-listing__amazon-title-0001"
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "cbbench",
                    "new-task",
                    task_id,
                    "--split",
                    "dev",
                    "--category",
                    "product-listing",
                    "--difficulty",
                    "medium",
                    "--title",
                    "Test task",
                ],
                cwd=tmp_root,
                env=env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            task_dir = tmp_root / "tasks" / "dev" / task_id
            self.assertTrue((task_dir / "instruction.md").is_file())
            text = (task_dir / "instruction.md").read_text(encoding="utf-8")
            self.assertIn("Test task", text)
            self.assertNotIn("{{", text)

            cfg = (task_dir / "task.toml").read_text(encoding="utf-8")
            self.assertIn(task_id, cfg)
            self.assertNotIn("{{", cfg)


if __name__ == "__main__":
    unittest.main()

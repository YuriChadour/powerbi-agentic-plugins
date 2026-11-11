"""CLI behavior of read-only planning and explicit plan persistence."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_target_contract import valid

SCRIPT = Path(__file__).parents[1] / "scripts" / "target_plan.py"


class TargetPlanTests(unittest.TestCase):
    def test_read_only_modes_and_explicit_redacted_save(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = valid()
            contract["deployment"]["identity_reference"] = "sensitive-reference-marker"
            contract["target"]["workspace_name"] = "sensitive-workspace-marker"
            source = root / "contract.json"
            source.write_text(json.dumps(contract), encoding="utf-8")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            for mode in ("plan", "status"):
                result = subprocess.run([sys.executable, str(SCRIPT), mode, str(source)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("sensitive-", result.stdout)
                self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
            output = root / "plan.json"
            args = [sys.executable, str(SCRIPT), "save-plan", str(source), "--output", str(output)]
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("sensitive-", output.read_text(encoding="utf-8"))
            self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)

    def test_invalid_contract_does_not_create_output_or_echo_secret(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = valid()
            contract["deployment"]["client_secret"] = "secret-value-marker"
            source, output = root / "contract.json", root / "plan.json"
            source.write_text(json.dumps(contract), encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "save-plan", str(source), "--output", str(output)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())
            self.assertNotIn("secret-value-marker", result.stdout + result.stderr)

    def test_duplicate_keys_fail_before_saving_a_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "contract.json", root / "plan.json"
            source.write_text('{"target": {}, "target": {}}', encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "save-plan", str(source), "--output", str(output)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())
            self.assertNotIn("Traceback", result.stderr)

    def test_plan_does_not_create_python_cache_or_write_beside_scripts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            scripts = root / "scripts"
            scripts.mkdir()
            for name in ("target_plan.py", "validate_target_contract.py", "strict_json.py"):
                shutil.copyfile(SCRIPT.parent / name, scripts / name)
            source = root / "contract.json"
            source.write_text(json.dumps(valid()), encoding="utf-8")
            before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
            for mode in ("plan", "status"):
                result = subprocess.run([sys.executable, str(scripts / "target_plan.py"), mode, str(source)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(before, sorted(str(p.relative_to(root)) for p in root.rglob("*")))


if __name__ == "__main__":
    unittest.main()

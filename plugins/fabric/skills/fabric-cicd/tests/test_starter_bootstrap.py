import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_managed_items import valid_contract


SKILL = Path(__file__).parents[1]
SCRIPT = SKILL / "scripts" / "starter_bootstrap.py"


class StarterTests(unittest.TestCase):
    def test_review_apply_validate_and_repeat_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "unrelated.txt").write_text("keep", encoding="utf-8")
            review = Path(tmp) / "review.json"
            contract = Path(tmp) / "mapping.json"
            contract.write_text(json.dumps(valid_contract()), encoding="utf-8")
            env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP") if key in os.environ}
            env["PYTHONNOUSERSITE"] = "1"

            def run(*args):
                return subprocess.run([sys.executable, str(SCRIPT), *args, "--input-contract", str(contract)], capture_output=True, text=True, env=env)

            incomplete = valid_contract()
            incomplete["workspaces"]["test"]["id"] = ""
            contract.write_text(json.dumps(incomplete), encoding="utf-8")
            rejected = run("plan", "--repo", str(root))
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("workspaces.test.id", rejected.stderr)
            integrated_rejection = subprocess.run([sys.executable, str(SKILL / "scripts" / "lifecycle.py"), "starter-plan", "--repo", str(root), "--starter-contract", str(contract)], capture_output=True, text=True, env=env)
            self.assertNotEqual(integrated_rejection.returncode, 0)
            self.assertIn("workspaces.test.id", integrated_rejection.stderr)
            self.assertFalse((root / "cicd").exists())
            contract.write_text(json.dumps(valid_contract()), encoding="utf-8")
            result = run("plan", "--repo", str(root))
            self.assertEqual(result.returncode, 0, result.stderr)
            integrated = subprocess.run([sys.executable, str(SKILL / "scripts" / "lifecycle.py"), "starter-plan", "--repo", str(root), "--starter-contract", str(contract)], capture_output=True, text=True, env=env)
            self.assertEqual(integrated.returncode, 0, integrated.stderr)
            self.assertEqual(json.loads(result.stdout), json.loads(integrated.stdout))
            self.assertFalse((root / "cicd").exists())
            self.assertEqual(run("save-plan", "--repo", str(root), "--output", str(review)).returncode, 0)
            applied = subprocess.run([sys.executable, str(SKILL / "scripts" / "lifecycle.py"), "starter-apply", "--repo", str(root), "--starter-contract", str(contract), "--reviewed", str(review)], capture_output=True, text=True, env=env)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            manifest = root / "cicd" / "managed-items.yml"
            validation = subprocess.run([sys.executable, str(SKILL / "scripts" / "lifecycle.py"), "validate", "--repo", str(root), "--managed-contract", str(manifest)], capture_output=True, text=True, env=env)
            self.assertEqual(validation.returncode, 1)
            self.assertEqual(json.loads(manifest.read_text(encoding="utf-8")), valid_contract())
            self.assertTrue(all(c["action"] == "unchanged" for c in json.loads(run("plan", "--repo", str(root)).stdout)["changes"]))
            self.assertEqual((root / "unrelated.txt").read_text(), "keep")

    def test_changed_files_make_review_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            review = Path(tmp) / "review.json"
            contract = Path(tmp) / "mapping.json"
            contract.write_text(json.dumps(valid_contract()), encoding="utf-8")
            common = [sys.executable, str(SCRIPT)]
            args = ["--input-contract", str(contract)]
            saved = subprocess.run(common + ["save-plan", "--repo", str(root), "--output", str(review), *args], capture_output=True)
            self.assertEqual(saved.returncode, 0)
            contract.write_text(json.dumps(valid_contract()) + "\n", encoding="utf-8")
            changed_mapping = subprocess.run(common + ["apply", "--repo", str(root), "--reviewed", str(review), *args], capture_output=True)
            self.assertNotEqual(changed_mapping.returncode, 0)
            self.assertFalse((root / "cicd").exists())
            contract.write_text(json.dumps(valid_contract()), encoding="utf-8")
            (root / "cicd").mkdir()
            (root / "cicd" / "SETUP.md").write_text("existing", encoding="utf-8")
            applied = subprocess.run(common + ["apply", "--repo", str(root), "--reviewed", str(review), *args], capture_output=True)
            self.assertNotEqual(applied.returncode, 0)
            self.assertFalse((root / "cicd" / "managed-items.yml").exists())
            self.assertEqual((root / "cicd" / "SETUP.md").read_text(), "existing")

    def test_review_is_bound_to_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = Path(tmp) / "first", Path(tmp) / "second"
            first.mkdir()
            second.mkdir()
            review = Path(tmp) / "review.json"
            contract = Path(tmp) / "mapping.json"
            contract.write_text(json.dumps(valid_contract()), encoding="utf-8")
            common = [sys.executable, str(SCRIPT)]
            args = ["--input-contract", str(contract)]
            saved = subprocess.run(common + ["save-plan", "--repo", str(first), "--output", str(review), *args], capture_output=True)
            self.assertEqual(saved.returncode, 0)
            applied = subprocess.run(common + ["apply", "--repo", str(second), "--reviewed", str(review), *args], capture_output=True)
            self.assertNotEqual(applied.returncode, 0)
            self.assertFalse((second / "cicd").exists())


if __name__ == "__main__":
    unittest.main()

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_managed_items import valid_contract

SKILL = Path(__file__).parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
try:
    spec = importlib.util.spec_from_file_location("validation_bootstrap", SKILL / "scripts" / "validation_bootstrap.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
finally:
    sys.path.remove(str(SKILL / "scripts"))


class ValidationBootstrapTests(unittest.TestCase):
    def test_generated_validation_is_self_contained_and_secretless(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review_path = root / "starter-review.json"
            starter = SKILL / "scripts" / "starter_bootstrap.py"
            contract = valid_contract()
            contract["managed_items"][0]["path"] = "Example.Lakehouse"
            contract["managed_items"][1]["path"] = "Example.Notebook"
            contract["managed_items"][1]["dependencies"] = ["Example.Lakehouse"]
            mapping = root / "supplied-mapping.json"
            mapping.write_text(json.dumps(contract), encoding="utf-8")
            for mode, option in (("save-plan", "--output"), ("apply", "--reviewed")):
                started = subprocess.run([sys.executable, str(starter), mode, "--repo", str(root), "--input-contract", str(mapping), option, str(review_path)], capture_output=True, text=True)
                self.assertEqual(started.returncode, 0, started.stderr)
            manifest = root / "cicd" / "managed-items.yml"
            original = manifest.read_bytes()
            lakehouse = root / "fabric" / "Example.Lakehouse"
            notebook = root / "fabric" / "Example.Notebook"
            lakehouse.mkdir(parents=True)
            notebook.mkdir()
            (lakehouse / "lakehouse.metadata.json").write_text("{}", encoding="utf-8")
            for folder, item in zip((lakehouse, notebook), contract["managed_items"]):
                (folder / ".platform").write_text(json.dumps({"metadata": {"type": item["type"], "displayName": folder.stem}, "config": {"logicalId": item["logical_id"]}}), encoding="utf-8")
            (notebook / "notebook-content.py").write_text("x = 1", encoding="utf-8")
            desired = module.desired_files(SKILL, contract, "ubuntu-22.04", "3.11.4")
            before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
            review = module.plan(root, desired)
            self.assertEqual(before, sorted(str(p.relative_to(root)) for p in root.rglob("*")))
            module.apply(root, desired, review, set())
            self.assertEqual(manifest.read_bytes(), original)
            policy = (root / "cicd" / "validation-policy.md").read_text(encoding="utf-8")
            self.assertIn("/fabric/*;/cicd/managed-items.yml", policy)
            self.assertIn("/cicd/validate_source_tree.py", policy)
            self.assertNotIn("/cicd/*", policy)
            environment = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP") if key in os.environ}
            environment["PYTHONNOUSERSITE"] = "1"
            result = subprocess.run([sys.executable, str(root / "cicd" / "validate_source_tree.py"), "--repo", str(root), "--manifest", str(manifest)], capture_output=True, text=True, env=environment)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(json.loads(result.stdout)["status"], "valid")
            lifecycle = subprocess.run([sys.executable, str(SKILL / "scripts" / "lifecycle.py"), "validate", "--repo", str(root), "--managed-contract", str(manifest)], capture_output=True, text=True, env=environment)
            self.assertEqual(lifecycle.returncode, 0, lifecycle.stderr + lifecycle.stdout)
            self.assertEqual(json.loads(lifecycle.stdout), json.loads(result.stdout))
            (lakehouse / "lakehouse.metadata.json").write_text('{"properties":{},"properties":{}}', encoding="utf-8")
            ambiguous = subprocess.run([sys.executable, str(root / "cicd" / "validate_source_tree.py"), "--repo", str(root), "--manifest", str(manifest)], capture_output=True, text=True, env=environment)
            self.assertNotEqual(ambiguous.returncode, 0)
            self.assertEqual(json.loads(ambiguous.stdout)["status"], "invalid")
            (lakehouse / "lakehouse.metadata.json").write_text("{}", encoding="utf-8")
            (notebook / "notebook-content.py").write_text("def broken(:", encoding="utf-8")
            invalid = subprocess.run([sys.executable, str(SKILL / "scripts" / "lifecycle.py"), "validate", "--repo", str(root), "--managed-contract", str(manifest)], capture_output=True, text=True, env=environment)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertEqual(json.loads(invalid.stdout)["status"], "invalid")
            self.assertTrue(all(change["action"] == "unchanged" for change in module.plan(root, desired)))
            yaml_text = (root / "cicd" / "fabric-validation.yml").read_text(encoding="utf-8") + (root / "cicd" / "validation-steps.yml").read_text(encoding="utf-8")
            self.assertNotIn("serviceConnection", yaml_text)
            self.assertNotIn("variableGroup", yaml_text)
            self.assertNotIn("FABRIC_APP_SECRET", yaml_text)

    def test_invalid_inputs_fail_before_rendering(self):
        contract = valid_contract()
        for image, version in (("", "3.11.4"), ("agent'; inject", "3.11.4"), ("ubuntu-22.04", "3.11")):
            with self.subTest(image=image, version=version), self.assertRaises(ValueError):
                module.desired_files(SKILL, contract, image, version)
        contract["source_root"] = "fabric;!/pbi/*"
        contract["dev_git"]["directory"] = contract["source_root"]
        with self.assertRaises(ValueError):
            module.desired_files(SKILL, contract, "ubuntu-22.04", "3.11.4")
        contract["source_root"] = "pbi"
        contract["dev_git"]["directory"] = "pbi"
        with self.assertRaises(ValueError):
            module.desired_files(SKILL, contract, "ubuntu-22.04", "3.11.4")

    def test_missing_contract_fields_identify_inputs_without_echoing_values(self):
        contract = valid_contract()
        contract["workspaces"]["test"]["id"] = ""
        contract["dev_git"]["branch"] = ""
        with self.assertRaises(ValueError) as error:
            module.desired_files(SKILL, contract, "ubuntu-22.04", "3.11.4")
        self.assertIn("workspaces.test.id", str(error.exception))
        self.assertIn("dev_git.branch", str(error.exception))

    def test_saved_plan_binds_manifest_and_applies_only_when_current(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "repo"
            (root / "cicd").mkdir(parents=True)
            manifest = root / "cicd" / "managed-items.yml"
            original = json.dumps(valid_contract())
            manifest.write_text(original, encoding="utf-8")
            review = base / "review.json"
            script = SKILL / "scripts" / "validation_bootstrap.py"
            common = ["--repo", str(root), "--agent-image", "ubuntu-22.04", "--python-version", "3.11.4"]
            saved = subprocess.run([sys.executable, str(script), "save-plan", *common, "--output", str(review)], capture_output=True, text=True)
            self.assertEqual(saved.returncode, 0, saved.stderr)
            manifest.write_text(original + "\n", encoding="utf-8")
            applied = subprocess.run([sys.executable, str(script), "apply", *common, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertNotEqual(applied.returncode, 0)
            self.assertFalse((root / "cicd" / "fabric-validation.yml").exists())
            manifest.write_text(original, encoding="utf-8")
            applied = subprocess.run([sys.executable, str(script), "apply", *common, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(json.loads(applied.stdout)["scope"], "validation-only")


if __name__ == "__main__":
    unittest.main()

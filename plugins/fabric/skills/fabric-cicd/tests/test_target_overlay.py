import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_target_contract import valid

SCRIPT = Path(__file__).parents[1] / "scripts" / "target_overlay.py"


class TargetOverlayTests(unittest.TestCase):
    def test_binding_parameters_are_isolated_and_derive_from_approved_targets(self):
        import importlib.util
        scripts = Path(__file__).parents[1] / "scripts"
        sys.path.insert(0, str(scripts))
        try:
            spec = importlib.util.spec_from_file_location("target_overlay_bindings", SCRIPT)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
        finally:
            sys.path.remove(str(scripts))
        contract = valid()
        contract["target"].pop("workspace_name")
        contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000003"
        contract["binding_mappings"] = [{"kind": "workspace", "item_type": "Notebook", "item_path": "example.Notebook", "source_id": "00000000-0000-4000-8000-000000000010", "target_id": contract["target"]["workspace_id"]}]
        files = module.desired_files(contract, "first")
        parameters = json.loads(files["cicd/targets/first/binding-parameters.yml"])
        self.assertEqual(parameters["find_replace"][0]["replace_value"], {"REHEARSAL": contract["target"]["workspace_id"]})
        self.assertEqual(parameters["find_replace"][0]["file_path"], "example.Notebook/notebook-content.py")
        self.assertNotIn("TEST", parameters["find_replace"][0]["replace_value"])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            changes = module.plan(root, files)
            module.apply(root, files, changes, set())
            self.assertTrue(all(change["action"] == "unchanged" for change in module.plan(root, files)))
            without_mappings = dict(contract)
            without_mappings.pop("binding_mappings")
            with self.assertRaises(ValueError):
                module.check_stale_bindings(root, without_mappings, "first")
            self.assertTrue((root / "cicd" / "targets" / "first" / "binding-parameters.yml").is_file())
            empty = dict(contract, binding_mappings=[])
            empty_files = module.desired_files(empty, "first")
            empty_plan = module.plan(root, empty_files)
            self.assertEqual(json.loads(empty_files["cicd/targets/first/binding-parameters.yml"]), {"find_replace": []})
            self.assertTrue(any(change["action"] == "replace" for change in empty_plan))
        contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000004"
        contract["binding_mappings"][0]["target_id"] = contract["target"]["workspace_id"]
        second = module.desired_files(contract, "second")
        self.assertNotEqual(files["cicd/targets/first/binding-parameters.yml"], second["cicd/targets/second/binding-parameters.yml"])
        contract["binding_mappings"][0]["target_id"] = "00000000-0000-4000-8000-000000000099"
        with self.assertRaises(ValueError):
            module.desired_files(contract, "second")

    def test_review_apply_isolation_and_staleness(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            repo.mkdir()
            unrelated = repo / "unrelated.txt"
            unrelated.write_text("keep", encoding="utf-8")
            contract = root / "target.json"
            contract.write_text(json.dumps(valid()), encoding="utf-8")
            def run(mode, key, *extra):
                return subprocess.run([sys.executable, str(SCRIPT), mode, "--repo", str(repo), "--contract", str(contract), "--target-key", key, *map(str, extra)], capture_output=True, text=True)
            review = root / "review.json"
            self.assertEqual(run("save-plan", "first", "--output", review).returncode, 0)
            self.assertEqual(sorted(p.name for p in repo.iterdir()), ["unrelated.txt"])
            other_repo = root / "other-repo"
            other_repo.mkdir()
            wrong_target = subprocess.run([sys.executable, str(SCRIPT), "apply", "--repo", str(other_repo), "--contract", str(contract), "--target-key", "first", "--reviewed", str(review)], capture_output=True)
            self.assertNotEqual(wrong_target.returncode, 0)
            self.assertFalse((other_repo / "cicd").exists())
            self.assertEqual(run("apply", "first", "--reviewed", review).returncode, 0)
            target = repo / "cicd" / "targets" / "first" / "target.json"
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), valid())
            checklist = target.parent / "manual-verification.md"
            self.assertIn("Status: PENDING", checklist.read_text(encoding="utf-8"))
            template = json.loads((target.parent / "manual-evidence-template.json").read_text(encoding="utf-8"))
            self.assertEqual(set(template["results"].values()), {"pending"})
            self.assertEqual(template["artifact_sha256"], "")
            tasklist = json.loads((target.parent / "manual-tasklist.json").read_text(encoding="utf-8"))
            self.assertEqual(tasklist["status"], "pending")
            self.assertFalse(tasklist["verification_authenticated"])
            self.assertEqual({check["id"] for check in tasklist["checks"]}, set(template["results"]))
            setup = (target.parent / "SETUP.md").read_text(encoding="utf-8")
            self.assertIn("protected deployment and rollback runner are still", setup)
            self.assertIn("validation-plan", setup)
            normalized_setup = " ".join(setup.split())
            for required in ("Prerequisites and inputs", "starter-plan", "starter-contract", "validation-apply", "save-plan", "--output", "Azure DevOps", "write guards", "manual checklist", "evidence location", "retention", "Resume", "rollback", "Delta data recovery", "unavailable"):
                with self.subTest(required=required):
                    self.assertIn(required, normalized_setup)
            result = run("plan", "first")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(all(x["action"] == "unchanged" for x in json.loads(result.stdout)["changes"]))
            self.assertEqual(run("apply", "second", "--reviewed", review).returncode, 1)
            other = root / "second.json"
            self.assertEqual(run("save-plan", "second", "--output", other).returncode, 0)
            contract.write_text(json.dumps(valid()) + "\n", encoding="utf-8")
            self.assertEqual(run("apply", "second", "--reviewed", other).returncode, 1)
            self.assertFalse((repo / "cicd" / "targets" / "second").exists())
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")

    def test_existing_target_requires_explicit_replacement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            target = repo / "cicd" / "targets" / "test"
            target.mkdir(parents=True)
            (target / "target.json").write_text("existing", encoding="utf-8")
            contract = root / "contract.json"
            contract.write_text(json.dumps(valid()), encoding="utf-8")
            review = root / "review.json"
            base = [sys.executable, str(SCRIPT), "--repo", str(repo), "--contract", str(contract), "--target-key", "test"]
            result = subprocess.run([base[0], base[1], "save-plan", *base[2:], "--output", str(review)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            command = [base[0], base[1], "apply", *base[2:], "--reviewed", str(review)]
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual((target / "target.json").read_text(encoding="utf-8"), "existing")
            self.assertEqual(subprocess.run([*command, "--replace", "cicd/targets/test/target.json"], capture_output=True).returncode, 0)

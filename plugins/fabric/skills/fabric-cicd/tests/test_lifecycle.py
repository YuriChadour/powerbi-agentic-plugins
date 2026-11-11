import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_target_contract import valid
from test_managed_items import valid_contract

SCRIPTS = Path(__file__).parents[1] / "scripts"


def matching_managed():
    value = valid_contract()
    notebook = dict(value["managed_items"][1], path="example.Notebook", dependencies=[])
    value["managed_items"] = [notebook]
    return value


class LifecycleTests(unittest.TestCase):
    def test_rehearsal_overlay_binds_explicit_workspace_without_changing_original(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            repo.mkdir()
            source, managed, review = root / "target.json", root / "managed.json", root / "review.json"
            original = json.dumps(valid())
            source.write_text(original, encoding="utf-8")
            managed.write_text(json.dumps(matching_managed()), encoding="utf-8")
            workspace = "00000000-0000-4000-8000-000000000099"
            common = ["--repo", str(repo), "--contract", str(source), "--managed-contract", str(managed), "--target-key", "trial", "--resolved-workspace-id", workspace]
            script = [sys.executable, str(SCRIPTS / "lifecycle.py")]
            saved = subprocess.run([*script, "overlay-save-plan", *common, "--output", str(review)], capture_output=True, text=True)
            self.assertEqual(saved.returncode, 0, saved.stderr)
            self.assertEqual(json.loads(review.read_text(encoding="utf-8"))["workspace_binding"]["resolution"], "caller-supplied-unverified")
            changed = [*common[:-1], "00000000-0000-4000-8000-000000000098"]
            self.assertNotEqual(subprocess.run([*script, "overlay-apply", *changed, "--reviewed", str(review)], capture_output=True).returncode, 0)
            applied = subprocess.run([*script, "overlay-apply", *common, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            derived = json.loads((repo / "cicd" / "targets" / "trial" / "target.json").read_text(encoding="utf-8"))
            self.assertEqual(derived["target"]["workspace_id"], workspace)
            self.assertNotIn("workspace_name", derived["target"])
            self.assertEqual(source.read_text(encoding="utf-8"), original)
            alias = [*common[:-1], matching_managed()["workspaces"]["dev"]["id"]]
            self.assertNotEqual(subprocess.run([*script, "overlay-plan", *alias], capture_output=True).returncode, 0)

    def test_permission_apply_requires_explicit_confirmation_before_file_reads(self):
        args = [sys.executable, str(SCRIPTS / "lifecycle.py"), "permission-apply", "--repo", ".", "--contract", "missing-target.json", "--managed-contract", "missing-managed.json", "--permission-requirement", "missing-permission.json", "--reviewed", "missing-review.json"]
        result = subprocess.run(args, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--confirm-external-write", result.stderr)

    def test_validation_modes_generate_secretless_bundle_from_reviewed_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            (repo / "cicd").mkdir(parents=True)
            target = root / "target.json"
            target.write_text(json.dumps(valid()), encoding="utf-8")
            managed = repo / "cicd" / "managed-items.yml"
            managed.write_text(json.dumps(matching_managed()), encoding="utf-8")
            review = root / "review.json"
            script = str(SCRIPTS / "lifecycle.py")
            args = ["--repo", str(repo), "--contract", str(target), "--managed-contract", str(managed), "--agent-image", "ubuntu-22.04", "--python-version", "3.11.4"]
            result = subprocess.run([sys.executable, script, "validation-save-plan", *args, "--output", str(review)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(sorted(p.name for p in (repo / "cicd").iterdir()), ["managed-items.yml"])
            result = subprocess.run([sys.executable, script, "validation-apply", *args, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["scope"], "validation-only")
            self.assertTrue((repo / "cicd" / "validate_item_files.py").is_file())
            self.assertNotIn("/cicd/*", (repo / "cicd" / "validation-policy.md").read_text(encoding="utf-8"))

    def test_overlay_modes_share_entry_point_and_preserve_review(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            repo.mkdir()
            target = root / "target.json"
            target.write_text(json.dumps(valid()), encoding="utf-8")
            common = ["--repo", str(repo), "--contract", str(target), "--target-key", "rehearsal"]
            script = str(SCRIPTS / "lifecycle.py")
            plan = subprocess.run([sys.executable, script, "overlay-plan", *common], capture_output=True, text=True)
            self.assertEqual(plan.returncode, 0, plan.stderr)
            self.assertEqual(list(repo.iterdir()), [])
            review = root / "review.json"
            saved = subprocess.run([sys.executable, script, "overlay-save-plan", *common, "--output", str(review)], capture_output=True, text=True)
            self.assertEqual(saved.returncode, 0, saved.stderr)
            applied = subprocess.run([sys.executable, script, "overlay-apply", *common, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertEqual(json.loads(applied.stdout)["verification"], "pending")
            self.assertTrue((repo / "cicd" / "targets" / "rehearsal" / "manual-verification.md").exists())

    def test_overlay_review_binds_managed_mapping(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            repo.mkdir()
            target, managed, review = root / "target.json", root / "managed.json", root / "review.json"
            target.write_text(json.dumps(valid()), encoding="utf-8")
            managed.write_text(json.dumps(matching_managed()), encoding="utf-8")
            base = [sys.executable, str(SCRIPTS / "lifecycle.py"), "overlay-save-plan", "--repo", str(repo), "--contract", str(target), "--managed-contract", str(managed), "--target-key", "rehearsal", "--output", str(review)]
            self.assertEqual(subprocess.run(base, capture_output=True).returncode, 0)
            managed.write_text(managed.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            apply_args = [sys.executable, str(SCRIPTS / "lifecycle.py"), "overlay-apply", "--repo", str(repo), "--contract", str(target), "--managed-contract", str(managed), "--target-key", "rehearsal", "--reviewed", str(review)]
            self.assertNotEqual(subprocess.run(apply_args, capture_output=True).returncode, 0)
            self.assertEqual(list(repo.iterdir()), [])

    def test_plan_status_and_explicit_persistence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            scripts = root / "scripts"
            scripts.mkdir()
            for name in ("lifecycle.py", "strict_json.py", "discover.py", "target_plan.py", "validate_target_contract.py", "target_guard.py", "validate_managed_items.py", "workspace_resolution.py"):
                shutil.copyfile(SCRIPTS / name, scripts / name)
            (root / "fabric").mkdir()
            (root / "cicd").mkdir()
            (root / "cicd" / "existing.yml").write_text("existing", encoding="utf-8")
            contract = valid()
            contract["deployment"]["identity_reference"] = "sensitive-reference-marker"
            source = root / "contract.json"
            source.write_text(json.dumps(contract), encoding="utf-8")
            before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
            common = ["--repo", str(root), "--contract", str(source)]
            for mode in ("plan", "status"):
                result = subprocess.run([sys.executable, str(scripts / "lifecycle.py"), mode, *common], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["scope_candidates"], "fabric-only")
                self.assertEqual(json.loads(result.stdout)["source_repository_linkage"]["status"], "not-inspected")
                self.assertEqual(json.loads(result.stdout)["source_revision_validation"]["status"], "not-inspected")
                self.assertEqual(json.loads(result.stdout)["existing_cicd_files"], ["cicd/existing.yml"])
                self.assertNotIn("sensitive-reference-marker", result.stdout + result.stderr)
                self.assertEqual(before, sorted(str(p.relative_to(root)) for p in root.rglob("*")))
            output = root / "plan.json"
            args = [sys.executable, str(scripts / "lifecycle.py"), "save-plan", *common, "--output", str(output)]
            self.assertEqual(subprocess.run(args, capture_output=True).returncode, 0)
            self.assertNotIn("sensitive-reference-marker", output.read_text(encoding="utf-8"))
            self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)

    def test_configured_environment_alias_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = valid()
            del contract["target"]["workspace_name"]
            contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000003"
            target = root / "target.json"
            managed = root / "managed.json"
            target.write_text(json.dumps(contract), encoding="utf-8")
            managed.write_text(json.dumps(matching_managed()), encoding="utf-8")
            original_mapping = managed.read_bytes()
            args = [sys.executable, str(SCRIPTS / "lifecycle.py"), "plan", "--repo", str(root), "--contract", str(target), "--managed-contract", str(managed)]
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["status"], "blocked")
            self.assertEqual(managed.read_bytes(), original_mapping)
            del contract["target"]["workspace_id"]
            contract["target"]["workspace_name"] = "new-rehearsal"
            target.write_text(json.dumps(contract), encoding="utf-8")
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["target_alias_check"], "unverified")
            self.assertEqual(managed.read_bytes(), original_mapping)


if __name__ == "__main__":
    unittest.main()

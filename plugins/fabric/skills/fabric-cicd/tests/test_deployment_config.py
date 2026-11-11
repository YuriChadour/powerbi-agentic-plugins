import copy
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from deployment_config import render
import deployment_config
from release_artifact import RESERVED, extract_verified, package
from snapshot_fixture import make_snapshot
from target_overlay import desired_files
from test_target_contract import valid


class DeploymentConfigTests(unittest.TestCase):
    def test_config_is_derived_from_exact_extraction_and_target(self):
        revision = "a" * 40
        with zipfile.ZipFile(io.BytesIO(make_snapshot(revision))) as archive:
            files = {name: archive.read(name) for name in archive.namelist() if name not in RESERVED}
        source_id = "00000000-0000-4000-8000-000000000010"
        files["fabric/Example.Notebook/notebook-content.py"] = ("# " + source_id + "\nx = 1\n").encode()
        data = package(files, revision)
        digest = hashlib.sha256(data).hexdigest()
        contract = valid()
        contract["target"].pop("workspace_name")
        contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000099"
        contract["managed_items"] = [{"path": "Example.Lakehouse", "type": "Lakehouse", "dependencies": []}, {"path": "Example.Notebook", "type": "Notebook", "dependencies": ["Example.Lakehouse"]}]
        contract["binding_mappings"] = [{"kind": "workspace", "item_type": "Notebook", "item_path": "Example.Notebook", "source_id": source_id, "target_id": contract["target"]["workspace_id"]}]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "extracted"
            extract_verified(data, digest, root)
            params = base / "parameters.yml"
            params.write_bytes(desired_files(contract, "rehearsal")["cicd/targets/rehearsal/binding-parameters.yml"])
            result = render(data, digest, contract, root, params)
            self.assertEqual(result["status"], "rendered-unverified")
            self.assertEqual(render(data, digest, contract, root, params), result)
            self.assertFalse(result["deployment_authorized"])
            self.assertEqual(result["configuration"]["core"]["workspace_id"], {"REHEARSAL": contract["target"]["workspace_id"]})
            self.assertTrue(result["configuration"]["unpublish"]["skip"])
            self.assertEqual(Path(result["configuration"]["core"]["repository_directory"]), (root / "fabric").resolve())
            original_check = deployment_config._is_link_or_reparse
            with patch.object(deployment_config, "_is_link_or_reparse", side_effect=lambda path: path.name == "fabric" or original_check(path)):
                self.assertEqual(render(data, digest, contract, root, params)["status"], "blocked")
            other = copy.deepcopy(contract)
            other["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000098"
            other["binding_mappings"][0]["target_id"] = other["target"]["workspace_id"]
            other_params = base / "other-parameters.yml"
            other_params.write_bytes(desired_files(other, "other")["cicd/targets/other/binding-parameters.yml"])
            second = render(data, digest, other, root, other_params)
            self.assertEqual(second["status"], "rendered-unverified")
            self.assertNotEqual(second["configuration"]["core"]["workspace_id"], result["configuration"]["core"]["workspace_id"])
            no_bindings = copy.deepcopy(contract)
            no_bindings["binding_mappings"] = []
            empty_params = base / "empty-parameters.yml"
            empty_params.write_bytes(desired_files(no_bindings, "empty")["cicd/targets/empty/binding-parameters.yml"])
            empty_result = render(data, digest, no_bindings, root, empty_params)
            self.assertEqual(empty_result["status"], "rendered-unverified")
            self.assertFalse(empty_result["deployment_authorized"])
            artifact = base / "snapshot.zip"
            artifact.write_bytes(data)
            contract_file = base / "target.json"
            contract_file.write_text(json.dumps(contract), encoding="utf-8")
            script = Path(__file__).parents[1] / "scripts" / "lifecycle.py"
            command = [sys.executable, str(script), "render-config", "--repo", str(base), "--contract", str(contract_file), "--artifact", str(artifact), "--digest", digest, "--extracted", str(root), "--parameters", str(params)]
            generated = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(generated.returncode, 0, generated.stderr)
            self.assertEqual(json.loads(generated.stdout), result)
            config_dir = base / "config-output"
            config_dir.mkdir()
            (config_dir / "unrelated.txt").write_text("keep", encoding="utf-8")
            common = [sys.executable, str(script)]
            args = ["--repo", str(base), "--contract", str(contract_file), "--artifact", str(artifact), "--digest", digest, "--extracted", str(root), "--parameters", str(params), "--config-dir", str(config_dir)]
            review = base / "config-review.json"
            inside_snapshot = subprocess.run(common + ["config-save-plan", *args, "--output", str(root / "review.json")], capture_output=True)
            self.assertNotEqual(inside_snapshot.returncode, 0)
            self.assertFalse((root / "review.json").exists())
            plan_result = subprocess.run(common + ["config-plan", *args], capture_output=True, text=True)
            self.assertEqual(plan_result.returncode, 0, plan_result.stderr)
            self.assertEqual(json.loads(plan_result.stdout)["changes"][0]["action"], "create")
            self.assertIn("workspace_id", json.loads(plan_result.stdout)["changes"][0]["diff"])
            self.assertFalse((config_dir / "config.yml").exists())
            saved = subprocess.run(common + ["config-save-plan", *args, "--output", str(review)], capture_output=True, text=True)
            self.assertEqual(saved.returncode, 0, saved.stderr)
            original_parameters = params.read_bytes()
            params.write_text("{}", encoding="utf-8")
            stale = subprocess.run(common + ["config-apply", *args, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertNotEqual(stale.returncode, 0)
            self.assertFalse((config_dir / "config.yml").exists())
            params.write_bytes(original_parameters)
            applied = subprocess.run(common + ["config-apply", *args, "--reviewed", str(review)], capture_output=True, text=True)
            self.assertEqual(applied.returncode, 0, applied.stderr)
            self.assertFalse(json.loads(applied.stdout)["deployment_authorized"])
            self.assertEqual((config_dir / "unrelated.txt").read_text(), "keep")
            repeat = subprocess.run(common + ["config-plan", *args], capture_output=True, text=True)
            self.assertEqual(repeat.returncode, 0, repeat.stderr)
            self.assertEqual(json.loads(repeat.stdout)["changes"][0]["action"], "unchanged")
            (config_dir / "config.yml").write_text("{}", encoding="utf-8")
            replacement_review = base / "replacement-review.json"
            saved = subprocess.run(common + ["config-save-plan", *args, "--output", str(replacement_review)], capture_output=True, text=True)
            self.assertEqual(saved.returncode, 0, saved.stderr)
            without_approval = subprocess.run(common + ["config-apply", *args, "--reviewed", str(replacement_review)], capture_output=True)
            self.assertNotEqual(without_approval.returncode, 0)
            with_approval = subprocess.run(common + ["config-apply", *args, "--reviewed", str(replacement_review), "--replace", "config.yml"], capture_output=True, text=True)
            self.assertEqual(with_approval.returncode, 0, with_approval.stderr)
            notebook = root / "fabric" / "Example.Notebook" / "notebook-content.py"
            original = notebook.read_bytes()
            notebook.write_bytes(b"x" * len(original))
            self.assertEqual(render(data, digest, contract, root, params)["status"], "blocked")
            notebook.write_bytes(original)
            (root / "unselected.txt").write_text("bad", encoding="utf-8")
            self.assertEqual(render(data, digest, contract, root, params)["status"], "blocked")
            (root / "unselected.txt").unlink()
            params.write_text("{}", encoding="utf-8")
            self.assertEqual(render(data, digest, contract, root, params)["status"], "blocked")
            params.write_bytes(desired_files(contract, "rehearsal")["cicd/targets/rehearsal/binding-parameters.yml"])
            wrong = copy.deepcopy(contract)
            wrong["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000001"
            wrong["binding_mappings"][0]["target_id"] = wrong["target"]["workspace_id"]
            self.assertEqual(render(data, digest, wrong, root, params)["status"], "blocked")

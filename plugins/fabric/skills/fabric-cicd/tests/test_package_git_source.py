import importlib.util
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from test_managed_items import valid_contract
from test_target_contract import valid as valid_target

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    spec = importlib.util.spec_from_file_location("snapshot", SCRIPTS / "package_git_source.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from promotion_gate import check as check_promotion
    from deployment_config import render as render_config
    from release_artifact import extract_verified
    from target_overlay import desired_files as target_files
finally:
    sys.path.remove(str(SCRIPTS))


class GitSnapshotTests(unittest.TestCase):
    def test_duplicate_manifest_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "_git", return_value=b"a" * 40), patch.object(module, "_commit_file", return_value=b'{"version":1,"version":1}'):
            with self.assertRaises(ValueError):
                module.source_snapshot(Path(temp), "a" * 40)

    def test_absolute_item_selection_is_rejected(self):
        contract = json.dumps(valid_contract()).encode()
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "_git", return_value=b"a" * 40), patch.object(module, "_commit_file", return_value=contract):
            with self.assertRaisesRegex(ValueError, "repository-relative"):
                module.source_snapshot(Path(temp), "a" * 40, ["/Lakehouse"])

    def test_cli_requires_new_output_and_never_authorizes_release(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "snapshot.zip"
            args = ["snapshot", "--repo", temp, "--revision", "a" * 40, "--output", str(output)]
            with patch.object(sys, "argv", args), patch.object(module, "source_snapshot", return_value=b"example"), patch("sys.stdout", new_callable=io.StringIO) as stdout:
                self.assertEqual(module.main(), 0)
                self.assertFalse(json.loads(stdout.getvalue())["release_authorized"])
                self.assertEqual(output.read_bytes(), b"example")
            with patch.object(sys, "argv", args), patch.object(module, "source_snapshot", return_value=b"new"), patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(SystemExit):
                module.main()
            self.assertEqual(output.read_bytes(), b"example")
            output.unlink()
            with patch.object(sys, "argv", args), patch.object(module, "source_snapshot", side_effect=ValueError("Selected managed scope must include all declared dependencies")), patch("sys.stderr", new_callable=io.StringIO) as stderr, self.assertRaises(SystemExit):
                module.main()
            self.assertIn("include all declared dependencies", stderr.getvalue())
            self.assertFalse(output.exists())

    def test_uses_selected_commit_and_rejects_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-b", "DEV")
            (root / "initial.txt").write_text("initial", encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "initial")
            baseline = git("rev-parse", "HEAD")
            (root / "cicd").mkdir()
            (root / "fabric" / "Example.Lakehouse").mkdir(parents=True)
            (root / "fabric" / "Example.Notebook").mkdir()
            (root / "fabric" / "Other.DataPipeline").mkdir()
            (root / "fabric" / "Example.Lakehouse" / "lakehouse.metadata.json").write_text("{}", encoding="utf-8")
            notebook = root / "fabric" / "Example.Notebook" / "notebook-content.py"
            source_id = "00000000-0000-4000-8000-000000000010"
            notebook.write_text("# " + source_id + "\nprint('committed')", encoding="utf-8")
            contract = valid_contract()
            contract["managed_items"][0]["path"] = "Example.Lakehouse"
            contract["managed_items"][1]["path"] = "Example.Notebook"
            contract["managed_items"][1]["dependencies"] = ["Example.Lakehouse"]
            contract["managed_items"].append({"path": "Other.DataPipeline", "type": "DataPipeline", "logical_id": "00000000-0000-4000-8000-000000000010", "dependencies": []})
            contract["dev_git"]["initial_sync"]["source_revision"] = baseline
            for folder, item in zip((root / "fabric" / "Example.Lakehouse", root / "fabric" / "Example.Notebook", root / "fabric" / "Other.DataPipeline"), contract["managed_items"]):
                (folder / ".platform").write_text(json.dumps({"metadata": {"type": item["type"], "displayName": folder.stem}, "config": {"logicalId": item["logical_id"]}}), encoding="utf-8")
            (root / "fabric" / "Other.DataPipeline" / "pipeline-content.json").write_text('{"properties":{"activities":[]}}', encoding="utf-8")
            (root / "cicd" / "managed-items.yml").write_text(json.dumps(contract), encoding="utf-8")
            (root / "cicd" / "requirements-fabric-cicd.lock").write_text("example==1.0\n", encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "sources")
            revision = git("rev-parse", "HEAD")
            notebook.write_text("print('working-tree')", encoding="utf-8")
            result = module.source_snapshot(root, revision)
            with zipfile.ZipFile(io.BytesIO(result)) as archive:
                self.assertEqual(archive.read("fabric/Example.Notebook/notebook-content.py"), ("# " + source_id + "\nprint('committed')").encode())
            subset = module.source_snapshot(root, revision, ["Example.Lakehouse"])
            with zipfile.ZipFile(io.BytesIO(subset)) as archive:
                self.assertNotIn("fabric/Example.Notebook/notebook-content.py", archive.namelist())
                self.assertEqual(len(json.loads(archive.read("cicd/managed-items.yml"))["managed_items"]), 1)
                self.assertEqual(len(json.loads(archive.read("cicd/source-managed-items.yml"))["managed_items"]), 3)
            target_subset = module.source_snapshot(root, revision, ["Example.Lakehouse", "Example.Notebook"])
            with tempfile.TemporaryDirectory() as output:
                base = Path(output)
                extracted = base / "snapshot"
                subset_digest = hashlib.sha256(target_subset).hexdigest()
                extract_verified(target_subset, subset_digest, extracted)
                target = valid_target()
                target["source"]["revision"] = revision
                target["target"].pop("workspace_name")
                target["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000099"
                target["managed_items"] = [{"path": "Example.Lakehouse", "type": "Lakehouse", "dependencies": []}, {"path": "Example.Notebook", "type": "Notebook", "dependencies": ["Example.Lakehouse"]}]
                target["binding_mappings"] = [{"kind": "workspace", "item_type": "Notebook", "item_path": "Example.Notebook", "source_id": source_id, "target_id": target["target"]["workspace_id"]}]
                parameters = base / "parameters.yml"
                parameters.write_bytes(target_files(target, "subset")["cicd/targets/subset/binding-parameters.yml"])
                self.assertEqual(render_config(target_subset, subset_digest, target, extracted, parameters)["status"], "rendered-unverified")
            for selection in (["Example.Notebook"], ["missing.Notebook"], ["/Example.Lakehouse"], ["Example.Lakehouse", "Example.Lakehouse"]):
                with self.subTest(selection=selection), self.assertRaises(ValueError):
                    module.source_snapshot(root, revision, selection)
            digest = hashlib.sha256(result).hexdigest()
            build = {"digest": digest, "revision": revision, "producer": "trusted-builder", "run_id": "build-1", "expires_at": "2030-01-01T00:00:00Z"}
            test = {"digest": digest, "producer": "trusted-builder", "build_run_id": "build-1", "run_id": "test-1", "target": "test-target", "status": "succeeded"}
            approval = {"digest": digest, "producer": "trusted-builder", "build_run_id": "build-1", "run_id": "approval-1", "test_run_id": "test-1", "status": "approved"}
            context = {"expected_producer": "trusted-builder", "expected_build_run": "build-1", "expected_revision": revision, "expected_test_target": "test-target", "now": datetime(2029, 1, 1, tzinfo=timezone.utc)}
            self.assertEqual(check_promotion(result, digest, build, test, approval, **context)["status"], "consistent-unverified")
            self.assertEqual(check_promotion(result, digest, build, dict(test, status="failed"), approval, **context)["status"], "blocked")
            self.assertEqual(check_promotion(result, "0" * 64, build, test, approval, **context)["status"], "blocked")
            (root / "cicd" / "requirements-fabric-cicd.lock").write_text("example>=1\n", encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "unsafe dependency")
            with self.assertRaises(ValueError):
                module.source_snapshot(root, git("rev-parse", "HEAD"))
            (root / "cicd" / "requirements-fabric-cicd.lock").write_text("example==1.0\n", encoding="utf-8")
            data = root / "fabric" / "Example.Lakehouse" / "Files"
            data.mkdir()
            (data / "row.json").write_text("{}", encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "unsafe data")
            with self.assertRaises(ValueError):
                module.source_snapshot(root, git("rev-parse", "HEAD"))
            git("rm", "fabric/Example.Lakehouse/Files/row.json")
            operational = root / "fabric" / "Example.Lakehouse" / "schedules"
            operational.write_text("{}", encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "unsafe operational file")
            with self.assertRaisesRegex(ValueError, "operational-state"):
                module.source_snapshot(root, git("rev-parse", "HEAD"))
            git("rm", "fabric/Example.Lakehouse/schedules")
            notebook.write_text("# CELL ********************\n%%sql\nSELECT 1\n", encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "unverified SQL")
            with self.assertRaises(ValueError):
                module.source_snapshot(root, git("rev-parse", "HEAD"))
            notebook.write_text('config = {"client_secret":"synthetic-secret-value"}', encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "unsafe secret")
            with self.assertRaises(ValueError):
                module.source_snapshot(root, git("rev-parse", "HEAD"))
            notebook.write_text("print('safe')", encoding="utf-8")
            unsupported = root / "fabric" / "Example.UnknownType"
            unsupported.mkdir()
            (unsupported / "definition.json").write_text("{}", encoding="utf-8")
            contract["managed_items"].append({"path": "Example.UnknownType", "type": "UnknownType", "logical_id": "00000000-0000-4000-8000-000000000099", "dependencies": []})
            (root / "cicd" / "managed-items.yml").write_text(json.dumps(contract), encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "unsupported item")
            with self.assertRaisesRegex(ValueError, "not supported"):
                module.source_snapshot(root, git("rev-parse", "HEAD"))


if __name__ == "__main__":
    unittest.main()

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_managed_items import valid_contract

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import snapshot_bootstrap as module


class SnapshotBootstrapTests(unittest.TestCase):
    def test_reviewed_render_is_idempotent_and_preserves_unrelated_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "cicd").mkdir()
            (root / "cicd" / "managed-items.yml").write_text(json.dumps(valid_contract()), encoding="utf-8")
            unrelated = root / "untouched.txt"
            unrelated.write_text("keep", encoding="utf-8")
            review = root / "review.json"
            kwargs = (root, "ubuntu-latest", "3.11.4")
            before = {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}
            self.assertEqual(module.execute("plan", *kwargs, None, None, [])["scope"], "source-snapshot-only")
            cli = subprocess.run([sys.executable, str(Path(__file__).parents[1] / "scripts" / "lifecycle.py"), "snapshot-plan", "--repo", str(root), "--agent-image", "ubuntu-latest", "--python-version", "3.11.4"], capture_output=True, text=True)
            self.assertEqual(cli.returncode, 0, cli.stderr)
            self.assertEqual(json.loads(cli.stdout)["scope"], "source-snapshot-only")
            self.assertEqual(before, {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()})
            module.execute("save-plan", *kwargs, review, None, [])
            result = module.execute("apply", *kwargs, None, review, [])
            self.assertFalse(result["release_authorized"])
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")
            for name in module.SCRIPTS:
                self.assertTrue((root / "cicd" / name).is_file())
            imported = subprocess.run([sys.executable, "-B", "-c", "import pipeline_source_snapshot, validate_snapshot"], cwd=root / "cicd", capture_output=True, text=True)
            self.assertEqual(imported.returncode, 0, imported.stderr)
            yaml = (root / "cicd" / "fabric-source-snapshot.yml").read_text(encoding="utf-8")
            self.assertIn("trigger: none", yaml)
            self.assertIn("pipeline_source_snapshot.py", yaml)
            self.assertNotIn("serviceConnection", yaml)
            new_review = root / "second.json"
            module.execute("save-plan", *kwargs, new_review, None, [])
            self.assertEqual(module.execute("apply", *kwargs, None, new_review, [])["changed_files"], 0)
            with self.assertRaisesRegex(ValueError, "stale"):
                module.execute("apply", *kwargs, None, review, [])

    def test_invalid_inputs_are_rejected_before_rendering(self):
        root = Path(__file__).parents[1]
        for image, version in (("", "3.11.4"), ("linux'; echo bad", "3.11.4"), ("linux", "3.11")):
            with self.subTest(image=image, version=version), self.assertRaises(ValueError):
                module.desired_files(root, valid_contract(), image, version)

    def test_key_vault_example_is_explicit_and_separate_from_source_pipeline(self):
        root = Path(__file__).parents[1]
        base = module.desired_files(root, valid_contract(), "ubuntu-latest", "3.11.4")
        selected = module.desired_files(root, valid_contract(), "ubuntu-latest", "3.11.4", include_key_vault_example=True)
        path = "cicd/key-vault-preflight.example.yml"
        self.assertNotIn(path, base)
        self.assertIn(path, selected)
        self.assertNotIn(b"AzureKeyVault@2", selected["cicd/fabric-source-snapshot.yml"])
        self.assertNotIn(b"FABRIC_APP_SECRET", selected[path])

    def test_explicit_lock_is_reviewed_and_changes_invalidate_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base / "repo"
            (root / "cicd").mkdir(parents=True)
            (root / "cicd" / "managed-items.yml").write_text(json.dumps(valid_contract()), encoding="utf-8")
            source = base / "chosen.lock"
            source.write_text("example==1.0\n", encoding="utf-8")
            review = base / "review.json"
            args = (root, "ubuntu-latest", "3.11.4")
            cli = subprocess.run([sys.executable, str(Path(__file__).parents[1] / "scripts" / "lifecycle.py"), "snapshot-plan", "--repo", str(root), "--agent-image", "ubuntu-latest", "--python-version", "3.11.4", "--lock-source", str(source)], capture_output=True, text=True)
            self.assertEqual(cli.returncode, 0, cli.stderr)
            self.assertIn("cicd/requirements-fabric-cicd.lock", [entry["path"] for entry in json.loads(cli.stdout)["changes"]])
            module.execute("save-plan", *args, review, None, [], source)
            source.write_text("example==2.0\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "stale"):
                module.execute("apply", *args, None, review, [], source)
            self.assertFalse((root / "cicd" / "requirements-fabric-cicd.lock").exists())
            source.write_text("example==1.0\n", encoding="utf-8")
            module.execute("apply", *args, None, review, [], source)
            self.assertEqual((root / "cicd" / "requirements-fabric-cicd.lock").read_text(), "example==1.0\n")
            source.write_text("example>=1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                module.execute("plan", *args, None, None, [], source)

    def test_key_vault_selection_is_bound_to_review(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "cicd").mkdir()
            (root / "cicd" / "managed-items.yml").write_text(json.dumps(valid_contract()), encoding="utf-8")
            review = root / "review.json"
            args = (root, "ubuntu-latest", "3.11.4")
            module.execute("save-plan", *args, review, None, [], None, True)
            with self.assertRaisesRegex(ValueError, "stale"):
                module.execute("apply", *args, None, review, [], None, False)
            module.execute("apply", *args, None, review, [], None, True)
            self.assertTrue((root / "cicd" / "key-vault-preflight.example.yml").is_file())


if __name__ == "__main__":
    unittest.main()

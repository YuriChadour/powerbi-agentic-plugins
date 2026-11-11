import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from test_target_contract import valid

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from managed_item_link import build, inspect
from snapshot_fixture import make_snapshot


class ManagedItemLinkTests(unittest.TestCase):
    def inputs(self):
        artifact = make_snapshot("a" * 40)
        digest = hashlib.sha256(artifact).hexdigest()
        with zipfile.ZipFile(io.BytesIO(artifact)) as archive:
            managed = json.loads(archive.read("cicd/managed-items.yml"))
        target = valid()
        target["target"].pop("workspace_name")
        target["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000099"
        target["managed_items"] = [{key: item[key] for key in ("path", "type", "dependencies")} for item in managed["managed_items"]]
        return artifact, digest, target, managed

    def test_link_is_derived_from_snapshot_and_does_not_authorize(self):
        artifact, digest, target, managed = self.inputs()
        item_id = "00000000-0000-4000-8000-000000000098"
        link = build(artifact, digest, target, managed, "Example.Notebook", item_id)
        self.assertEqual(link["display_name"], "Example")
        self.assertEqual(link["item_id"], item_id)
        result = inspect(artifact, digest, target, managed, link)
        self.assertEqual(result["status"], "consistent-unverified")
        self.assertFalse(result["link_provenance_verified"])
        self.assertFalse(result["deployment_authorized"])
        with self.assertRaises(ValueError):
            build(artifact, "b" * 64, target, managed, "Example.Notebook", item_id)
        with self.assertRaises(ValueError):
            build(artifact, digest, target, managed, "not-selected", item_id)

    def test_cli_plan_is_read_only_and_save_does_not_overwrite(self):
        artifact, digest, target, managed = self.inputs()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_path, managed_path, source, output = root / "target.json", root / "managed.json", root / "artifact.zip", root / "link.json"
            target_path.write_text(json.dumps(target), encoding="utf-8")
            managed_path.write_text(json.dumps(managed), encoding="utf-8")
            source.write_bytes(artifact)
            command = [sys.executable, str(Path(__file__).parents[1] / "scripts" / "managed_item_link.py")]
            args = ["--contract", str(target_path), "--managed-contract", str(managed_path), "--artifact", str(source), "--digest", digest, "--item-path", "Example.Notebook", "--item-id", "00000000-0000-4000-8000-000000000098"]
            result = subprocess.run([*command, "plan", *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(output.exists())
            self.assertEqual(json.loads(result.stdout)["status"], "planned-unverified")
            result = subprocess.run([*command, "save-plan", *args, "--output", str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            before = output.read_bytes()
            self.assertNotEqual(subprocess.run([*command, "save-plan", *args, "--output", str(output)], capture_output=True).returncode, 0)
            self.assertEqual(output.read_bytes(), before)
            lifecycle = [sys.executable, str(Path(__file__).parents[1] / "scripts" / "lifecycle.py")]
            result = subprocess.run([*lifecycle, "item-link-plan", "--repo", str(root), *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["link"], json.loads(before))


if __name__ == "__main__":
    unittest.main()

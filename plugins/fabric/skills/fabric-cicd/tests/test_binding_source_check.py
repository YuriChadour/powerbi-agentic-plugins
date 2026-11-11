import hashlib
import io
import json
import copy
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from binding_source_check import inspect
from release_artifact import RESERVED, package
from snapshot_fixture import make_snapshot
from test_target_contract import valid


class BindingSourceTests(unittest.TestCase):
    def test_exact_occurrence_missing_and_ambiguity(self):
        revision = "a" * 40
        original = make_snapshot(revision)
        with zipfile.ZipFile(io.BytesIO(original)) as archive:
            files = {name: archive.read(name) for name in archive.namelist() if name not in RESERVED}
        source = "00000000-0000-4000-8000-000000000010"
        target = "00000000-0000-4000-8000-000000000003"
        contract = valid()
        contract["target"].pop("workspace_name")
        contract["target"]["workspace_id"] = target
        contract["managed_items"][0]["path"] = "Example.Notebook"
        contract["managed_items"][0]["dependencies"] = ["Example.Lakehouse"]
        contract["managed_items"].insert(0, {"path": "Example.Lakehouse", "type": "Lakehouse", "dependencies": []})
        contract["binding_mappings"] = [{"kind": "workspace", "item_type": "Notebook", "item_path": "Example.Notebook", "source_id": source, "target_id": target}]
        name = "fabric/Example.Notebook/notebook-content.py"
        def run(text):
            files[name] = text.encode()
            data = package(files, revision)
            return data, inspect(data, hashlib.sha256(data).hexdigest(), contract)
        data, once = run("# " + source + "\nx = 1\n")
        self.assertEqual(once["status"], "matched-unverified")
        self.assertFalse(once["complete_binding_coverage_verified"])
        self.assertFalse(once["deployment_authorized"])
        self.assertEqual(run("x = 1\n")[1]["status"], "missing")
        self.assertEqual(run("# " + source + " " + source + "\n")[1]["status"], "review-required")
        self.assertEqual(run("# x" + source + "\n")[1]["status"], "review-required")
        excessive = run("# " + (source + " ") * 1002 + "\n")[1]
        self.assertEqual(excessive["status"], "review-required")
        self.assertTrue(excessive["mappings"][0]["occurrences_truncated"])
        contract["binding_mappings"][0]["expected_occurrences"] = 2
        self.assertEqual(run("# " + source + " " + source + "\n")[1]["status"], "matched-unverified")
        contract["binding_mappings"][0].pop("expected_occurrences")
        self.assertEqual(inspect(data, "0" * 64, contract)["status"], "blocked")
        wrong_revision = copy.deepcopy(contract)
        wrong_revision["source"]["revision"] = "b" * 40
        self.assertEqual(inspect(data, hashlib.sha256(data).hexdigest(), wrong_revision)["status"], "blocked")
        missing_mappings = copy.deepcopy(contract)
        missing_mappings.pop("binding_mappings")
        self.assertEqual(inspect(data, hashlib.sha256(data).hexdigest(), missing_mappings)["status"], "unknown")
        explicitly_empty = copy.deepcopy(contract)
        explicitly_empty["binding_mappings"] = []
        no_mappings = inspect(data, hashlib.sha256(data).hexdigest(), explicitly_empty)
        self.assertEqual(no_mappings["status"], "no-mappings-declared")
        self.assertFalse(no_mappings["complete_binding_coverage_verified"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "contract.json").write_text(json.dumps(contract), encoding="utf-8")
            (root / "snapshot.zip").write_bytes(data)
            script = Path(__file__).parents[1] / "scripts" / "lifecycle.py"
            result = subprocess.run([sys.executable, str(script), "inspect-bindings", "--repo", str(root), "--contract", str(root / "contract.json"), "--artifact", str(root / "snapshot.zip"), "--digest", hashlib.sha256(data).hexdigest()], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "matched-unverified")

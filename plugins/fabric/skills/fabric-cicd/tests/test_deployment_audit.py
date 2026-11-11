import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_target_contract import valid
from test_managed_items import valid_contract

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from deployment_audit import assemble


class DeploymentAuditTests(unittest.TestCase):
    def inputs(self):
        contract = valid()
        contract["target"].pop("workspace_name")
        contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000099"
        checks = {key: "passed" for key in ("lakehouse", "endpoint", "identities", "connections", "policy", "schedules")}
        items = {item["path"]: {key: "passed" for key in ("definition", "dependencies", "bindings")} for item in contract["managed_items"]}
        managed = valid_contract()
        managed["managed_items"] = [dict(managed["managed_items"][1], path="example.Notebook", dependencies=[])]
        return contract, managed, checks, items

    def test_item_level_outcomes_never_authenticate_themselves(self):
        contract, managed, checks, items = self.inputs()
        args = (contract, managed, contract["target"]["workspace_id"], "a" * 64, "123", "2030-01-01T00:00:00Z", checks, items)
        report = assemble(*args, "not-selected")
        self.assertEqual(report["status"], "passed-unverified")
        self.assertFalse(report["observations_authenticated"])
        self.assertFalse(report["deployment_authorized"])
        next(iter(items.values()))["bindings"] = "failed"
        self.assertEqual(assemble(*args, "not-selected")["status"], "failed")
        next(iter(items.values()))["bindings"] = "unknown"
        self.assertEqual(assemble(*args, "not-selected")["status"], "pending")

    def test_runtime_selection_target_and_exact_coverage_are_required(self):
        contract, managed, checks, items = self.inputs()
        args = (contract, managed, contract["target"]["workspace_id"], "a" * 64, "123", "2030-01-01T00:00:00Z", checks, items)
        self.assertEqual(assemble(*args, "passed")["status"], "invalid")
        contract["verification"]["runtime_selected"] = True
        self.assertEqual(assemble(*args, "pending")["status"], "pending")
        self.assertEqual(assemble(*args, "passed")["status"], "passed-unverified")
        items.clear()
        self.assertEqual(assemble(*args, "passed")["status"], "invalid")
        self.assertEqual(assemble(contract, managed, "00000000-0000-4000-8000-000000000001", "a" * 64, "123", "2030-01-01T00:00:00Z", checks, items, "passed")["status"], "invalid")

    def test_mismatched_source_branch_or_root_is_rejected(self):
        contract, managed, checks, items = self.inputs()
        args = (contract, managed, contract["target"]["workspace_id"], "a" * 64, "123", "2030-01-01T00:00:00Z", checks, items, "not-selected")
        contract["source"]["branch"] = "different"
        self.assertEqual(assemble(*args)["status"], "invalid")
        contract["source"]["branch"] = managed["dev_git"]["branch"]
        contract["source"]["source_root"] = "other"
        self.assertEqual(assemble(*args)["status"], "invalid")

    def test_secret_like_item_path_is_not_emitted(self):
        contract, managed, checks, items = self.inputs()
        secret_path = "ghp_" + "a" * 24
        contract["managed_items"][0]["path"] = secret_path
        managed["managed_items"][0]["path"] = secret_path
        items = {secret_path: {key: "passed" for key in ("definition", "dependencies", "bindings")}}
        report = assemble(contract, managed, contract["target"]["workspace_id"], "a" * 64, "123", "2030-01-01T00:00:00Z", checks, items, "not-selected")
        self.assertEqual(report["status"], "invalid")
        self.assertNotIn(secret_path, str(report))

    def test_cli_returns_unverified_report_without_writing_files(self):
        contract, managed, checks, items = self.inputs()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, value in (("target.json", contract), ("managed.json", managed), ("results.json", {"checks": checks, "items": items, "runtime": "not-selected"})):
                (root / name).write_text(json.dumps(value), encoding="utf-8")
            before = {path.name: path.read_bytes() for path in root.iterdir()}
            script = Path(__file__).parents[1] / "scripts" / "deployment_audit.py"
            command = [sys.executable, str(script), "--contract", str(root / "target.json"), "--managed-contract", str(root / "managed.json"), "--results", str(root / "results.json"), "--workspace-id", contract["target"]["workspace_id"], "--digest", "a" * 64, "--run-id", "123", "--recorded-at", "2030-01-01T00:00:00Z"]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "passed-unverified")
            self.assertEqual(before, {path.name: path.read_bytes() for path in root.iterdir()})


if __name__ == "__main__":
    unittest.main()

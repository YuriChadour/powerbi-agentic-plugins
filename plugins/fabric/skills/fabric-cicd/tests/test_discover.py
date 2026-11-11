"""Behavioral checks for read-only scope discovery."""
import importlib.util
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("discover", Path(__file__).parents[1] / "scripts" / "discover.py")
module = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
try:
    spec.loader.exec_module(module)
finally:
    sys.path.remove(str(Path(__file__).parents[1] / "scripts"))


class DiscoverTests(unittest.TestCase):
    def test_scope_and_no_implicit_approval(self):
        for roots, expected in [((), "unconfigured"), (("fabric",), "fabric-only"), (("pbi",), "power-bi-only"), (("fabric", "pbi"), "mixed")]:
            with self.subTest(roots=roots), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                for name in roots:
                    (root / name).mkdir()
                before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
                result = module.discover(root)
                after = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
                self.assertEqual(result["scope_candidates"], expected)
                self.assertFalse(result["scope_approved"])
                self.assertEqual(result["fabric_git_connection"]["status"], "unknown")
                self.assertEqual(before, after)

    def test_existing_assets_are_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "cicd").mkdir()
            (root / "cicd" / "existing.yml").write_text("example", encoding="utf-8")
            self.assertEqual(module.discover(root)["existing_cicd_files"], ["cicd/existing.yml"])

    def test_supplied_evidence_is_unverified_and_rejects_unknown_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            evidence = {"target_branches": {"dev": "DEV", "test": "TEST", "prod": "PROD"},
                        "fabric_git_connection": {"workspace_id": "00000000-0000-4000-8000-000000000001", "branch": "DEV", "directory": "fabric"},
                        "initial_sync_evidence": {"direction": "git-to-workspace", "result": "succeeded", "source_revision": "abc"}}
            report = module.discover(root, evidence)
            self.assertEqual(report["fabric_git_connection"]["status"], "provided-unverified")
            self.assertFalse(report["scope_approved"])
            with self.assertRaises(ValueError):
                module.discover(root, {"token": "secret"})
            with self.assertRaises(ValueError):
                module.discover(root, {"target_branches": {"test": "TEST"}})

    def test_explicit_workspace_connection_read_is_redacted(self):
        import json
        workspace = "00000000-0000-4000-8000-000000000001"
        data = {"gitConnectionState": "ConnectedAndInitialized", "gitProviderDetails": {"branchName": "DEV", "directoryName": "fabric", "repositoryName": "repo", "token": "secret-marker"}, "gitSyncDetails": {"head": "a" * 40}, "token": "secret-marker"}
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "_read_fabric", return_value=data) as run:
            result = module.get_fabric_git_connection(workspace)
            self.assertEqual(result["connection_state"], "ConnectedAndInitialized")
            self.assertNotIn("secret-marker", json.dumps(result))
            self.assertIn("git/connection", run.call_args.args[0])

    def test_unknown_fabric_state_and_failed_read_fail_closed(self):
        workspace = "00000000-0000-4000-8000-000000000001"
        with patch.object(module, "_read_fabric") as run:
            run.return_value = {"gitConnectionState": "new-state"}
            self.assertEqual(module.get_fabric_git_connection(workspace)["status"], "unknown")
            run.side_effect = ValueError("secret-marker")
            self.assertEqual(module.get_fabric_git_connection(workspace)["status"], "unknown")
        with self.assertRaises(ValueError):
            module.get_fabric_git_connection("not-a-uuid")

    def test_workspace_evidence_is_compared_to_live_mapping(self):
        workspace = "00000000-0000-4000-8000-000000000001"
        evidence = {"fabric_git_connection": {"workspace_id": workspace, "branch": "DEV", "directory": "fabric"}}
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "get_fabric_git_connection") as read:
            read.return_value = {"status": "observed", "workspace_id": workspace, "provider": {"branchName": "DEV", "directoryName": "fabric"}}
            self.assertEqual(module.discover(Path(temp), evidence, workspace)["fabric_git_connection"]["comparison"], "matches")
            read.return_value["provider"]["branchName"] = "other"
            self.assertEqual(module.discover(Path(temp), evidence, workspace)["fabric_git_connection"]["comparison"], "mismatch")
            read.return_value = {"status": "unknown"}
            self.assertEqual(module.discover(Path(temp), evidence, workspace)["fabric_git_connection"]["comparison"], "unknown")


if __name__ == "__main__":
    unittest.main()

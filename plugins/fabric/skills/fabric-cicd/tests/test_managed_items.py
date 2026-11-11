"""Contract tests for managed scope and the recorded DEV Git baseline."""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("managed", Path(__file__).parents[1] / "scripts" / "validate_managed_items.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def valid_contract():
    return {
        "version": 1, "source_root": "fabric",
        "workspaces": {name: {"id": f"00000000-0000-4000-8000-00000000000{idx}"} for idx, name in enumerate(("dev", "test", "prod"), 1)},
        "dev_git": {"workspace_id": "00000000-0000-4000-8000-000000000001", "branch": "DEV", "directory": "fabric", "repository": {"provider": "GitHub", "repository": "repo", "owner": "owner"}, "initial_sync": {"direction": "git-to-workspace", "result": "succeeded", "source_revision": "a" * 40}},
        "protected_resources": {name: {"environment": name, "identity_reference": name + "-connection", "write_guard": f"ALLOW_FABRIC_{name.upper()}_WRITE"} for name in ("test", "prod")},
        "managed_items": [
            {"path": "Lakehouse", "type": "Lakehouse", "logical_id": "00000000-0000-4000-8000-000000000011", "dependencies": []},
            {"path": "Notebook", "type": "Notebook", "logical_id": "00000000-0000-4000-8000-000000000012", "dependencies": ["Lakehouse"]},
        ],
        "exclusions": sorted(module.EXCLUSIONS),
    }


class ManagedItemsTests(unittest.TestCase):
    def test_valid_and_missing_exclusions(self):
        value = valid_contract()
        self.assertEqual(module.validate(value), [])
        value["exclusions"].remove("data_rows")
        self.assertTrue(module.validate(value))

    def test_workspace_and_baseline_mismatch(self):
        for mutate in (
            lambda c: c["workspaces"].update(test=c["workspaces"]["dev"]),
            lambda c: c["dev_git"].update(workspace_id=c["workspaces"]["prod"]["id"]),
            lambda c: c["dev_git"].update(directory="other"),
            lambda c: c["dev_git"]["initial_sync"].update(result="unknown"),
            lambda c: c["dev_git"]["initial_sync"].update(source_revision="short"),
        ):
            with self.subTest(mutation=mutate):
                value = valid_contract()
                mutate(value)
                self.assertTrue(module.validate(value))

    def test_dependency_cycles_missing_items_and_paths(self):
        value = valid_contract()
        value["managed_items"][0]["dependencies"] = ["Notebook"]
        self.assertTrue(any("cycle" in x for x in module.validate(value)))
        value = valid_contract()
        value["managed_items"][1]["dependencies"] = ["missing"]
        self.assertTrue(any("unresolved" in x for x in module.validate(value)))
        value = valid_contract()
        value["managed_items"][0]["path"] = "../outside"
        self.assertTrue(module.validate(value))

    def test_no_secret_fields_or_target_guard_confusion(self):
        value = valid_contract()
        value["protected_resources"]["test"]["secret"] = "not-allowed"
        self.assertTrue(module.validate(value))
        value = valid_contract()
        value["protected_resources"]["test"]["write_guard"] = "ALLOW_FABRIC_PROD_WRITE"
        self.assertTrue(module.validate(value))
        value = valid_contract()
        value["managed_items"][1]["type"] = "SemanticModel"
        self.assertTrue(module.validate(value))

    def test_git_baseline_must_be_ancestor_of_local_branch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-b", "DEV")
            (root / "file.txt").write_text("test", encoding="utf-8")
            git("add", "file.txt")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "initial")
            value = valid_contract()
            value["dev_git"]["initial_sync"]["source_revision"] = git("rev-parse", "HEAD")
            self.assertEqual(module.validate_git_baseline(value, root), [])
            observed = {"status": "observed", "connection_state": "ConnectedAndInitialized", "workspace_id": value["dev_git"]["workspace_id"], "provider": {"gitProviderType": "GitHub", "repositoryName": "repo", "ownerName": "owner", "branchName": "DEV", "directoryName": "fabric"}, "sync": {"head": git("rev-parse", "HEAD")}}
            self.assertEqual(module.validate_live_baseline(value, observed, root), [])
            observed["connection_state"] = "Connected"
            self.assertTrue(module.validate_live_baseline(value, observed, root))
            observed["connection_state"] = "ConnectedAndInitialized"
            observed["provider"]["repositoryName"] = "wrong"
            self.assertTrue(module.validate_live_baseline(value, observed, root))
            observed["provider"]["repositoryName"] = "repo"
            observed["sync"]["head"] = "f" * 40
            self.assertTrue(module.validate_live_baseline(value, observed, root))
            value["dev_git"]["branch"] = "missing"
            self.assertTrue(module.validate_git_baseline(value, root))


if __name__ == "__main__":
    unittest.main()

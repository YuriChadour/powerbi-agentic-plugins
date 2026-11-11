import sys
import unittest
from pathlib import Path

from test_managed_items import valid_contract
from test_target_contract import valid

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from write_guard import inspect


class WriteGuardTests(unittest.TestCase):
    def test_rehearsal_requires_distinct_workspace_and_its_own_guard(self):
        managed, contract = valid_contract(), valid()
        contract["target"].pop("workspace_name")
        contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000099"
        target_id = contract["target"]["workspace_id"]
        self.assertEqual(inspect(contract, managed, target_id, environment={"ALLOW_FABRIC_UAT_WRITE": "true"})["status"], "guard-present-unverified")
        self.assertEqual(inspect(contract, managed, target_id, environment={"ALLOW_FABRIC_TEST_WRITE": "true"})["status"], "blocked")
        contract["target"]["workspace_id"] = managed["workspaces"]["test"]["id"]
        self.assertEqual(inspect(contract, managed, contract["target"]["workspace_id"], environment={"ALLOW_FABRIC_UAT_WRITE": "true"})["status"], "blocked")

    def test_guard_and_protected_target_must_match(self):
        managed = valid_contract()
        contract = valid()
        target_id = managed["workspaces"]["test"]["id"]
        contract["target"].pop("workspace_name")
        contract["target"].update({"class": "test", "workspace_id": target_id})
        contract["deployment"].update(managed["protected_resources"]["test"])
        result = inspect(contract, managed, target_id, environment={"ALLOW_FABRIC_TEST_WRITE": "true"})
        self.assertEqual(result["status"], "guard-present-unverified")
        self.assertFalse(result["deployment_authorized"])
        for env in ({}, {"ALLOW_FABRIC_PROD_WRITE": "true"}, {"ALLOW_FABRIC_TEST_WRITE": "TRUE"}):
            self.assertEqual(inspect(contract, managed, target_id, environment=env)["status"], "blocked")
        self.assertEqual(inspect(contract, managed, managed["workspaces"]["dev"]["id"], environment={"ALLOW_FABRIC_TEST_WRITE": "true"})["status"], "blocked")
        contract["deployment"]["identity_reference"] = "different-identity"
        self.assertEqual(inspect(contract, managed, target_id, environment={"ALLOW_FABRIC_TEST_WRITE": "true"})["status"], "blocked")
        target_id = managed["workspaces"]["prod"]["id"]
        contract["target"].update({"class": "prod", "workspace_id": target_id})
        contract["deployment"].update(managed["protected_resources"]["prod"])
        self.assertEqual(inspect(contract, managed, target_id, environment={"ALLOW_FABRIC_TEST_WRITE": "true"})["status"], "blocked")
        self.assertEqual(inspect(contract, managed, target_id, environment={"ALLOW_FABRIC_PROD_WRITE": "true"})["status"], "guard-present-unverified")


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

from test_managed_items import valid_contract
from test_target_contract import valid

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from azure_devops_permission_targets import inspect


class PermissionTargetTests(unittest.TestCase):
    def inputs(self):
        contract, managed = valid(), valid_contract()
        contract["target"].pop("workspace_name")
        contract["target"].update({"class": "test", "workspace_id": managed["workspaces"]["test"]["id"]})
        contract["deployment"].update(managed["protected_resources"]["test"])
        contract["deployment"].update({"tenant_id": "00000000-0000-4000-8000-000000000010", "client_id": "00000000-0000-4000-8000-000000000011"})
        requirements = [{"resource_type": "environment", "resource_id": "12", "pipeline_id": 7}, {"resource_type": "endpoint", "resource_id": "00000000-0000-4000-8000-000000000013", "pipeline_id": 7}]
        pipeline = {"status": "matched-unverified", "pipeline_id": 7}
        return contract, managed, requirements, pipeline

    def test_exact_target_environment_and_identity_are_checked(self):
        contract, managed, requirements, pipeline = self.inputs()
        env = lambda *args: {"environments": [{"status": "observed", "environment_id": 12}]}
        resource = lambda *args: {"resources": [{"status": "observed", "resource_id": requirements[1]["resource_id"], "identity_status": "matched-unverified", "service_connection_ready": True}]}
        result = inspect(contract, managed, requirements, pipeline, environment_reader=env, resource_reader=resource)
        self.assertEqual(result["status"], "matched-unverified")
        self.assertEqual(result["resources"], [{"resource_type": "environment", "status": "matched"}, {"resource_type": "endpoint", "status": "matched"}])
        self.assertFalse(result["deployment_authorized"])
        other = lambda *args: {"environments": [{"status": "observed", "environment_id": 13}]}
        mismatch = inspect(contract, managed, requirements, pipeline, environment_reader=other, resource_reader=resource)
        self.assertEqual(mismatch["status"], "mismatch")
        self.assertEqual(mismatch["resources"][0]["status"], "mismatch")
        requirements[1]["pipeline_id"] = 8
        self.assertEqual(inspect(contract, managed, requirements, pipeline, environment_reader=env, resource_reader=resource)["status"], "unknown")

    def test_unapproved_or_unknown_resources_never_match(self):
        contract, managed, requirements, pipeline = self.inputs()
        contract["deployment"]["identity_reference"] = "different"
        self.assertEqual(inspect(contract, managed, requirements, pipeline)["status"], "unknown")
        contract["deployment"]["identity_reference"] = managed["protected_resources"]["test"]["identity_reference"]
        self.assertEqual(inspect(contract, managed, [{"resource_type": "queue", "resource_id": "1", "pipeline_id": 7}], pipeline)["status"], "unknown")


if __name__ == "__main__":
    unittest.main()

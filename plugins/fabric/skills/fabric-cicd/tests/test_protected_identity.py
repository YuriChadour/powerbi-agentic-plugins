import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from protected_identity import inspect
from test_managed_items import valid_contract
from test_target_contract import valid


class ProtectedIdentityTests(unittest.TestCase):
    def inputs(self):
        managed, contract = valid_contract(), valid()
        workspace = managed["workspaces"]["test"]["id"]
        contract["target"].pop("workspace_name")
        contract["target"]["workspace_id"] = workspace
        contract["target"]["class"] = "test"
        contract["deployment"].update(managed["protected_resources"]["test"])
        contract["deployment"]["tenant_id"] = "00000000-0000-4000-8000-000000000021"
        contract["deployment"]["client_id"] = "00000000-0000-4000-8000-000000000022"
        env = {"FABRIC_TENANT_ID": contract["deployment"]["tenant_id"], "FABRIC_APP_ID": contract["deployment"]["client_id"], "FABRIC_APP_SECRET": "private-marker"}
        return contract, managed, workspace, env

    def test_designated_identity_and_target_are_checked_without_printing_secrets(self):
        contract, managed, workspace, env = self.inputs()
        credential = Mock()
        credential.get_token.return_value = SimpleNamespace(token="private-token-marker")
        factory = Mock(return_value=credential)
        reader = Mock(return_value={"id": workspace, "type": "Workspace", "name": "private-name"})
        result = inspect(contract, managed, workspace, environment=env, credential_factory=factory, read_workspace=reader)
        self.assertEqual(result["status"], "authenticated-read-unverified")
        self.assertFalse(result["target_write_authorized"])
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(credential.get_token.call_args.args[0], "https://api.fabric.microsoft.com/.default")
        credential.close.assert_called_once()

    def test_missing_wrong_or_developer_credentials_stop_before_network(self):
        contract, managed, workspace, env = self.inputs()
        factory, reader = Mock(), Mock()
        for values in ({"AZURE_CLIENT_ID": env["FABRIC_APP_ID"], "AZURE_CLIENT_SECRET": "private"}, dict(env, FABRIC_APP_ID="00000000-0000-4000-8000-000000000023")):
            self.assertEqual(inspect(contract, managed, workspace, environment=values, credential_factory=factory, read_workspace=reader)["status"], "blocked")
        self.assertEqual(inspect(contract, managed, managed["workspaces"]["dev"]["id"], environment=env, credential_factory=factory, read_workspace=reader)["status"], "blocked")
        factory.assert_not_called()
        reader.assert_not_called()

    def test_exception_details_are_never_emitted(self):
        contract, managed, workspace, env = self.inputs()
        def fail(**kwargs):
            raise RuntimeError("private-marker")
        result = inspect(contract, managed, workspace, environment=env, credential_factory=fail)
        self.assertEqual(result["status"], "blocked")
        self.assertNotIn("private-marker", json.dumps(result))

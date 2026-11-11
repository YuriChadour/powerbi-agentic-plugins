import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import azure_devops_resources as module


class AzureDevOpsResourcesTests(unittest.TestCase):
    def test_variable_group_vault_secret_and_endpoint_are_compared_without_values(self):
        endpoint = "00000000-0000-4000-8000-000000000003"
        requirements = [{"kind": "variable_group", "name": "fabric-vars", "vault_name": "example-vault", "secret_name": "example-secret", "service_endpoint_id": endpoint}]
        group = {"id": 3, "name": "fabric-vars", "type": "AzureKeyVault", "providerData": {"vault": "example-vault", "serviceEndpointId": endpoint}, "variables": {"example-secret": {"isSecret": True, "enabled": True, "value": "private-marker"}}}
        def inspect():
            return module.inspect("example", "project", requirements, token_provider=lambda: "token", read_page=lambda *_: ({"value": [group]}, None))
        result = inspect()
        self.assertEqual(result["resources"][0]["key_vault_binding_status"], "matched-unverified")
        self.assertNotIn("private-marker", json.dumps(result))
        group["variables"]["example-secret"]["enabled"] = False
        self.assertEqual(inspect()["resources"][0]["key_vault_binding_status"], "mismatch")
        group.pop("variables")
        self.assertEqual(inspect()["resources"][0]["key_vault_binding_status"], "unknown")
        invalid = [dict(requirements[0], service_endpoint_id="not-a-guid")]
        self.assertEqual(module.inspect("example", "project", invalid)["status"], "invalid")

    def test_selected_service_connection_identity_is_compared_without_secrets(self):
        tenant = "00000000-0000-4000-8000-000000000001"
        client = "00000000-0000-4000-8000-000000000002"
        requirements = [{"kind": "service_connection", "name": "fabric", "tenant_id": tenant, "client_id": client}]
        endpoint = {"id": "00000000-0000-4000-8000-000000000003", "name": "fabric", "isReady": True, "authorization": {"scheme": "ServicePrincipal", "parameters": {"tenantid": tenant, "serviceprincipalid": client, "serviceprincipalkey": "private-marker"}}}
        def inspect():
            return module.inspect("example", "project", requirements, token_provider=lambda: "token", read_page=lambda *_: ({"value": [endpoint]}, None))
        result = inspect()
        self.assertEqual(result["resources"][0]["identity_status"], "matched-unverified")
        self.assertNotIn("private-marker", json.dumps(result))
        endpoint["authorization"]["parameters"]["serviceprincipalid"] = tenant
        self.assertEqual(inspect()["resources"][0]["identity_status"], "mismatch")
        endpoint["authorization"]["parameters"].pop("serviceprincipalid")
        self.assertEqual(inspect()["resources"][0]["identity_status"], "unknown")

    def test_selected_resources_are_redacted_and_permissions_remain_unknown(self):
        requirements = [{"kind": "service_connection", "name": "fabric-service"}, {"kind": "variable_group", "name": "fabric-vars"}, {"kind": "agent_pool", "name": "fabric-pool"}]
        def reader(url, token):
            if "serviceendpoint" in url:
                return {"value": [{"id": "00000000-0000-4000-8000-000000000001", "name": "fabric-service", "isReady": True, "authorization": {"password": "private-marker"}}]}, None
            if "variablegroups" in url:
                return {"value": [{"id": 2, "name": "fabric-vars", "type": "AzureKeyVault", "variables": {"private": "private-marker"}}]}, None
            return {"value": [{"id": 3, "name": "fabric-pool"}]}, None
        result = module.inspect("example", "project", requirements, token_provider=lambda: "token", read_page=reader)
        self.assertEqual([entry["status"] for entry in result["resources"]], ["observed"] * 3)
        self.assertEqual(result["resources"][0]["resource_id"], "00000000-0000-4000-8000-000000000001")
        self.assertTrue(result["resources"][1]["key_vault_linked"])
        self.assertFalse(result["permissions_and_checks_verified"])
        self.assertFalse(result["absence_proven"])
        self.assertNotIn("private-marker", json.dumps(result))

    def test_failed_resource_kind_is_unknown_and_host_is_restricted(self):
        requirements = [{"kind": "service_connection", "name": "fabric"}, {"kind": "agent_pool", "name": "pool"}]
        def reader(url, token):
            if "serviceendpoint" in url:
                raise RuntimeError("secret-marker")
            return {"value": []}, None
        result = module.inspect("example", "project", requirements, token_provider=lambda: "token", read_page=reader)
        self.assertEqual(result["status"], "observed-partial")
        self.assertEqual([entry["status"] for entry in result["resources"]], ["unknown", "not-observed"])
        self.assertNotIn("secret-marker", json.dumps(result))
        with patch.object(module.urllib.request, "build_opener") as opener:
            with self.assertRaises(ValueError):
                module._read("https://attacker.invalid/_apis/distributedtask/pools?api-version=7.1", "private")
            opener.assert_not_called()

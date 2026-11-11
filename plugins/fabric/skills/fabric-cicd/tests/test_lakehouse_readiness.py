import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from lakehouse_readiness import inspect
from test_target_contract import valid


class LakehouseReadinessTests(unittest.TestCase):
    def test_schema_and_endpoint_are_required_and_connection_is_redacted(self):
        contract = valid()
        workspace = "00000000-0000-4000-8000-000000000099"
        lakehouse = "00000000-0000-4000-8000-000000000098"
        endpoint = "00000000-0000-4000-8000-000000000097"
        item = {"id": lakehouse, "workspaceId": workspace, "type": "Lakehouse", "displayName": contract["target"]["lakehouse"]["name"], "properties": {"defaultSchema": "dbo", "sqlEndpointProperties": {"id": endpoint, "provisioningStatus": "Success", "connectionString": "private-marker"}}}
        result = inspect(workspace, lakehouse, contract, lambda _: item)
        self.assertEqual(result["status"], "observed-ready")
        self.assertFalse(result["deployment_authorized"])
        self.assertNotIn("private-marker", json.dumps(result))
        with_id = valid()
        with_id["target"]["lakehouse"]["id"] = "00000000-0000-4000-8000-000000000001"
        calls = []
        mismatch = inspect(workspace, lakehouse, with_id, lambda path: calls.append(path))
        self.assertEqual(mismatch["status"], "unknown")
        self.assertEqual(calls, [])
        self.assertEqual(inspect(workspace, lakehouse, contract, lambda _: dict(item, properties={}))["status"], "unknown")
        self.assertEqual(inspect(workspace, lakehouse, contract, lambda _: dict(item, displayName="other"))["status"], "incompatible")
        item["properties"]["sqlEndpointProperties"]["provisioningStatus"] = "InProgress"
        self.assertEqual(inspect(workspace, lakehouse, contract, lambda _: item)["status"], "unknown")
        item["properties"]["sqlEndpointProperties"]["provisioningStatus"] = "Failed"
        self.assertEqual(inspect(workspace, lakehouse, contract, lambda _: item)["status"], "incompatible")

    def test_failed_or_inaccessible_reads_stay_unknown(self):
        def unavailable(_):
            raise ValueError("private-marker")
        result = inspect("00000000-0000-4000-8000-000000000099", "00000000-0000-4000-8000-000000000098", valid(), unavailable)
        self.assertEqual(result["status"], "unknown")
        self.assertNotIn("private-marker", json.dumps(result))

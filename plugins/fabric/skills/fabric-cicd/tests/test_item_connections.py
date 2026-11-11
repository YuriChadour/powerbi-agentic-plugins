import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from item_connections import inspect
from test_managed_items import valid_contract
from test_target_contract import valid


class ItemConnectionsTests(unittest.TestCase):
    def test_observed_ids_only_and_automatic_connection_unknown(self):
        contract, managed = valid(), valid_contract()
        notebook = dict(managed["managed_items"][1], path="example.Notebook", dependencies=[])
        managed["managed_items"] = [notebook]
        workspace = "00000000-0000-4000-8000-000000000099"
        item_id = "00000000-0000-4000-8000-000000000098"
        connection = "00000000-0000-4000-8000-000000000097"
        contract["connections"] = [connection]
        item = {"id": item_id, "workspaceId": workspace, "logicalId": notebook["logical_id"], "type": "Notebook"}
        def reader(endpoint):
            return {"value": [{"id": connection, "connectionDetails": {"path": "private-marker"}}]} if endpoint.endswith("/connections") else item
        result = inspect(workspace, item_id, notebook["logical_id"], contract, managed, reader)
        self.assertEqual(result["status"], "observed-approved-subset")
        self.assertFalse(result["complete_binding_coverage_verified"])
        self.assertNotIn("private-marker", json.dumps(result))
        def automatic(endpoint):
            return {"value": [{"connectivityType": "Automatic"}]} if endpoint.endswith("/connections") else item
        self.assertEqual(inspect(workspace, item_id, notebook["logical_id"], contract, managed, automatic)["status"], "unknown")
        contract["connections"] = []
        self.assertEqual(inspect(workspace, item_id, notebook["logical_id"], contract, managed, reader)["status"], "mismatch")
        contract.pop("connections")
        self.assertEqual(inspect(workspace, item_id, notebook["logical_id"], contract, managed, reader)["status"], "unknown")

    def test_wrong_logical_identity_never_reads_connections(self):
        contract, managed = valid(), valid_contract()
        notebook = dict(managed["managed_items"][1], path="example.Notebook", dependencies=[])
        managed["managed_items"] = [notebook]
        contract["connections"] = []
        workspace = "00000000-0000-4000-8000-000000000099"
        item_id = "00000000-0000-4000-8000-000000000098"
        calls = []
        def reader(endpoint):
            calls.append(endpoint)
            return {"id": item_id, "workspaceId": workspace, "logicalId": "00000000-0000-4000-8000-000000000001", "type": "Notebook"}
        result = inspect(workspace, item_id, notebook["logical_id"], contract, managed, reader)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(len(calls), 1)

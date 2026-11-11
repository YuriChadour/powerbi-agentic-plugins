import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from pipeline_bindings import assess


class PipelineBindingsTests(unittest.TestCase):
    def test_explicit_references_match_mismatch_and_unknown(self):
        workspace = "00000000-0000-4000-8000-000000000001"
        lakehouse = "00000000-0000-4000-8000-000000000002"
        connection = "00000000-0000-4000-8000-000000000003"
        source = json.dumps({"properties": {"activities": [{"destination": {"workspaceId": workspace, "lakehouseId": lakehouse}, "externalReferences": {"connection": connection}}]}})
        refs = [{"path": "/properties/activities/0/destination/workspaceId", "kind": "workspace"}, {"path": "/properties/activities/0/destination/lakehouseId", "kind": "lakehouse"}, {"path": "/properties/activities/0/externalReferences/connection", "kind": "connection"}]
        args = {"workspace_id": workspace, "lakehouse_id": lakehouse, "connection_ids": [connection]}
        result = assess(source, refs, **args)
        self.assertEqual(result["status"], "matched-unverified")
        self.assertFalse(result["complete_coverage_verified"])
        self.assertFalse(result["deployment_authorized"])
        self.assertEqual(assess(source, refs, **dict(args, lakehouse_id=connection))["status"], "mismatch")
        self.assertEqual(assess(source.replace(workspace, workspace.replace("-", "%2D")), refs, **args)["status"], "matched-unverified")
        self.assertEqual(assess(source.replace(workspace, workspace.replace("-", "%252D")), refs, **args)["status"], "unknown")
        self.assertEqual(assess(source.replace(workspace, workspace.replace("-", "%2")), refs, **args)["status"], "unknown")
        self.assertEqual(assess(source.replace(workspace, connection.replace("-", "%2D")), refs, **args)["status"], "mismatch")
        self.assertEqual(assess(source, refs + [{"path": "/missing", "kind": "workspace"}], **args)["status"], "unknown")
        self.assertEqual(assess('{"a":1,"a":2}', refs, **args)["status"], "unknown")

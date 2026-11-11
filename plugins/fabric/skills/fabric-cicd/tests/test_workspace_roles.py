import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from workspace_roles import inspect
from test_target_contract import valid


class WorkspaceRolesTests(unittest.TestCase):
    def test_direct_assignment_is_redacted_and_not_effective_access(self):
        contract = valid()
        workspace = "00000000-0000-4000-8000-000000000099"
        identity = contract["identities"][0]
        page = {"value": [{"principal": {"id": identity["object_id"], "type": "ServicePrincipal", "displayName": "private-marker"}, "role": identity["role"]}]}
        result = inspect(workspace, contract, lambda _: page)
        self.assertEqual(result["status"], "observed")
        self.assertEqual(result["direct_assignments"][0]["status"], "matched")
        self.assertFalse(result["effective_access_verified"])
        self.assertNotIn("private-marker", json.dumps(result))
        contract["identities"][0]["principal_type"] = "User"
        self.assertEqual(inspect(workspace, contract, lambda _: page)["direct_assignments"][0]["status"], "mismatch")
        contract["identities"][0]["principal_type"] = "ServicePrincipal"
        self.assertEqual(inspect(workspace, contract, lambda _: {"value": []})["direct_assignments"][0]["status"], "not-directly-assigned")
        page["value"][0]["role"] = "Viewer"
        self.assertEqual(inspect(workspace, contract, lambda _: page)["direct_assignments"][0]["status"], "mismatch")

    def test_incomplete_or_untrusted_pagination_is_unknown(self):
        contract = valid()
        workspace = "00000000-0000-4000-8000-000000000099"
        bad = {"value": [], "continuationToken": "abc", "continuationUri": "https://attacker.invalid/path?continuationToken=abc"}
        self.assertEqual(inspect(workspace, contract, lambda _: bad)["status"], "unknown")
        same = {"value": [], "continuationToken": "abc"}
        self.assertEqual(inspect(workspace, contract, lambda _: same)["status"], "unknown")
        pages = iter(({"value": [], "continuationToken": "abc"}, {"value": []}))
        self.assertEqual(inspect(workspace, contract, lambda _: next(pages))["status"], "observed")

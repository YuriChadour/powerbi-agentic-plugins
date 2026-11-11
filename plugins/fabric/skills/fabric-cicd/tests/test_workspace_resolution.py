import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

spec = importlib.util.spec_from_file_location("workspace", Path(__file__).parents[1] / "scripts" / "workspace_resolution.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class WorkspaceResolutionTests(unittest.TestCase):
    def test_explicit_read_token_uses_bounded_get_and_rejects_untrusted_url(self):
        response = MagicMock()
        response.status = 200
        response.read.return_value = b'{"value": []}'
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with patch.dict(module.os.environ, {"FABRIC_READ_TOKEN": "private-marker"}), patch.object(module.urllib.request, "build_opener", return_value=opener):
            result = module._read_fabric("workspaces/00000000-0000-4000-8000-000000000001/items")
            self.assertEqual(result, {"value": []})
            request = opener.open.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.full_url, "https://api.fabric.microsoft.com/v1/workspaces/00000000-0000-4000-8000-000000000001/items")
            with self.assertRaises(ValueError) as error:
                module._read_fabric("https://attacker.invalid/path")
            self.assertNotIn("private-marker", str(error.exception))
    def test_pagination_requires_complete_safe_tenant_inventory(self):
        first = {"workspaces": [], "continuationToken": "abc", "continuationUri": "https://api.fabric.microsoft.com/v1/admin/workspaces?continuationToken=abc"}
        responses = iter((first, {"workspaces": []}))
        result = module.tenant_inventory(lambda _: next(responses))
        self.assertEqual(result["status"], "complete")
        self.assertEqual(len(result["pages"]), 2)
        malicious = dict(first, continuationUri="https://attacker.invalid/v1/admin/workspaces?continuationToken=abc")
        self.assertEqual(module.tenant_inventory(lambda _: malicious)["status"], "unknown")
        restricted = dict(first, continuationUri="https://api.fabric.microsoft.com/v1/admin/workspaces?continuationToken=abc&name=other")
        self.assertEqual(module.tenant_inventory(lambda _: restricted)["status"], "unknown")
        self.assertEqual(module.tenant_inventory(lambda _: dict(first, continuationUri=42))["status"], "unknown")
        self.assertEqual(module.tenant_inventory(lambda _: first)["status"], "unknown")

    def test_missing_name_is_not_absent_under_limited_visibility(self):
        self.assertEqual(module.resolve_name([[]], "Example", complete=True, scope="accessible")["status"], "unknown")
        self.assertEqual(module.resolve_name([[]], "Example", complete=False, scope="tenant")["status"], "unknown")
        self.assertEqual(module.resolve_name([[]], "Example", complete=True, scope="tenant")["status"], "absent")
        self.assertEqual(module.resolve_name([], "Example", complete=True, scope="tenant")["status"], "invalid")

    def test_id_lookup_never_treats_inaccessible_as_absent(self):
        workspace = "00000000-0000-4000-8000-000000000001"
        item = {"id": workspace, "type": "Workspace"}
        self.assertEqual(module.resolve_id(workspace, read_page=lambda _: item)["status"], "existing")
        self.assertEqual(module.resolve_id(workspace, read_page=lambda _: {})["status"], "unknown")
        self.assertEqual(module.resolve_id(workspace, read_page=lambda _: dict(item, type="Personal"))["status"], "incompatible")

    def test_ambiguous_incompatible_and_valid_names(self):
        first = {"id": "00000000-0000-4000-8000-000000000001", "displayName": "Example", "type": "Workspace", "capacityId": "00000000-0000-4000-8000-000000000003"}
        second = dict(first, id="00000000-0000-4000-8000-000000000002", displayName="EXAMPLE")
        self.assertEqual(module.resolve_name([[first], [second]], "Example", complete=True, scope="tenant")["status"], "ambiguous")
        self.assertEqual(module.resolve_name([[first]], "Example", complete=True, scope="tenant", capacity_id=first["capacityId"])["status"], "existing")
        self.assertEqual(module.resolve_name([[first]], "Example", complete=True, scope="tenant", capacity_id=second["id"])["status"], "incompatible")
        self.assertEqual(module.resolve_name([[dict(first, type="Personal")]], "Example", complete=True, scope="tenant")["status"], "incompatible")
        self.assertEqual(module.resolve_name([[first, first]], "Example", complete=True, scope="tenant")["status"], "unknown")


if __name__ == "__main__":
    unittest.main()

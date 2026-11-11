import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import azure_devops_checks as module


class AzureDevOpsChecksTests(unittest.TestCase):
    def test_explicit_check_types_do_not_verify_settings(self):
        requirements = [{"resource_type": "environment", "resource_id": "12", "check_types": ["Approval", "Exclusive lock"]}]
        page = {"value": [{"id": 1, "type": {"name": "Approval"}, "resource": {"type": "environment", "id": "12"}, "isDisabled": False, "settings": {"private": "secret-marker"}}]}
        result = module.inspect("example", "project", requirements, token_provider=lambda: "read-token", read_page=lambda *_: (page, None))
        self.assertEqual([check["status"] for check in result["resources"][0]["checks"]], ["observed-enabled", "not-observed"])
        self.assertFalse(result["settings_and_permissions_verified"])
        self.assertFalse(result["deployment_authorized"])
        self.assertNotIn("secret-marker", json.dumps(result))
        page["value"][0].pop("isDisabled")
        result = module.inspect("example", "project", requirements, token_provider=lambda: "read-token", read_page=lambda *_: (page, None))
        self.assertEqual(result["resources"][0]["checks"][0]["status"], "unknown")

    def test_partial_or_wrong_resource_remains_unknown(self):
        requirements = [{"resource_type": "queue", "resource_id": "1", "check_types": ["Approval"]}]
        result = module.inspect("example", "project", requirements, token_provider=lambda: "token", read_page=lambda *_: ({"value": []}, "partial"))
        self.assertEqual(result["resources"][0]["status"], "unknown")
        with patch.object(module.urllib.request, "build_opener") as opener:
            with self.assertRaises(ValueError):
                module._read("https://attacker.invalid/_apis/pipelines/checks/configurations?api-version=7.1-preview.1&resourceType=queue&resourceId=1", "private")
            opener.assert_not_called()

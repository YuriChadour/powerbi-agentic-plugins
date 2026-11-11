import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import azure_devops_policies as module


class AzureDevOpsPoliciesTests(unittest.TestCase):
    def test_exact_scoped_policy_and_differences_are_reported(self):
        repository = "00000000-0000-4000-8000-000000000001"
        expected = {"repository_id": repository, "ref_name": "refs/heads/DEV", "build_definition_id": 5, "path_filters": ["/fabric/*", "/cicd/fabric-validation.yml"]}
        policy = {"id": 7, "isEnabled": True, "isBlocking": True, "type": {"id": module.BUILD_POLICY}, "settings": {"buildDefinitionId": 5, "manualQueueOnly": False, "filenamePatterns": expected["path_filters"], "scope": [{"repositoryId": repository, "refName": expected["ref_name"], "matchKind": "Exact"}]}, "createdBy": {"name": "private-marker"}}
        result = module.inspect("example", "project", expected, token_provider=lambda: "token", read_page=lambda *_: ({"value": [policy]}, None))
        self.assertEqual(result["status"], "matched-unverified")
        self.assertFalse(result["permissions_verified"])
        self.assertNotIn("private-marker", json.dumps(result))
        policy["settings"]["filenamePatterns"] = ["/cicd/*"]
        result = module.inspect("example", "project", expected, token_provider=lambda: "token", read_page=lambda *_: ({"value": [policy]}, None))
        self.assertEqual(result["status"], "conflict")
        self.assertIn("path_filters", result["differing_fields"])
        self.assertEqual(module.inspect("example", "project", expected, token_provider=lambda: "token", read_page=lambda *_: ({"value": []}, None))["status"], "not-observed")

    def test_untrusted_host_and_incomplete_pagination_fail_closed(self):
        with patch.object(module.urllib.request, "build_opener") as opener:
            with self.assertRaises(ValueError):
                module._read("https://attacker.invalid/_apis/git/policy/configurations?api-version=7.1&policyType=" + module.BUILD_POLICY, "private")
            opener.assert_not_called()
        requirement = {"repository_id": "00000000-0000-4000-8000-000000000001", "ref_name": "refs/heads/DEV", "build_definition_id": 5, "path_filters": ["/fabric/*"]}
        self.assertEqual(module.inspect("example", "project", requirement, token_provider=lambda: "token", read_page=lambda *_: ({"value": []}, "same"))["status"], "unknown")

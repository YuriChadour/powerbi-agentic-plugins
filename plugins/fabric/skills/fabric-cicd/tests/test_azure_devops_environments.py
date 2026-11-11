import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from azure_devops_environments import inspect
import azure_devops_environments as module


class AzureDevOpsEnvironmentTests(unittest.TestCase):
    def test_explicit_names_and_paginated_inventory_do_not_claim_absence(self):
        calls = []
        responses = iter((({"value": [{"id": 1, "name": "fabric-test", "private": "secret-marker"}]}, "next"), ({"value": []}, None)))
        def reader(url, token):
            calls.append(url)
            return next(responses)
        result = inspect("example-org", "Example Project", ["fabric-test", "fabric-prod"], token_provider=lambda: "token-marker", read_page=reader)
        self.assertEqual([item["status"] for item in result["environments"]], ["observed", "not-observed"])
        self.assertEqual(result["environments"][0]["environment_id"], 1)
        self.assertFalse(result["absence_proven"])
        self.assertFalse(result["checks_and_permissions_verified"])
        self.assertNotIn("marker", json.dumps(result))
        self.assertTrue(all(url.startswith("https://dev.azure.com/example-org/Example%20Project/") for url in calls))
        self.assertIn("continuationToken=next", calls[1])

    def test_failures_and_malformed_pagination_are_redacted(self):
        def fail():
            raise RuntimeError("secret-marker")
        result = inspect("example", "project", ["fabric-test"], token_provider=fail)
        self.assertEqual(result["status"], "unknown")
        self.assertNotIn("secret-marker", json.dumps(result))
        repeated = lambda *_: ({"value": []}, "same")
        self.assertEqual(inspect("example", "project", ["fabric-test"], token_provider=lambda: "token", read_page=repeated)["status"], "unknown")
        self.assertEqual(inspect("example", "..", ["fabric-test"], token_provider=lambda: "token")["status"], "invalid")
        self.assertEqual(inspect("example", "\ud800", ["fabric-test"], token_provider=lambda: "token")["status"], "invalid")

    def test_only_explicit_read_token_is_used(self):
        with patch.dict(module.os.environ, {"AZURE_DEVOPS_EXT_PAT": "not-the-read-token"}, clear=True):
            with self.assertRaises(ValueError):
                module._token()
        with patch.dict(module.os.environ, {"AZURE_DEVOPS_READ_TOKEN": "read-token"}, clear=True):
            self.assertEqual(module._token(), "read-token")

    def test_untrusted_host_never_receives_token(self):
        with patch.object(module.urllib.request, "build_opener") as opener:
            with self.assertRaises(ValueError):
                module._read("https://attacker.invalid/org/project/_apis/pipelines/environments?api-version=7.2-preview.1", "private-token")
            opener.assert_not_called()

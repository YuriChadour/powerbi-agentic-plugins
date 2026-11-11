import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from azure_devops_retention import inspect


class RetentionTests(unittest.TestCase):
    def test_matching_lease_covers_deadline_without_authorizing(self):
        lease = {"runId": 7, "definitionId": 3, "validUntil": "2030-05-02T00:00:00Z"}
        kwargs = {"now": datetime(2030, 1, 1, tzinfo=timezone.utc), "token_provider": lambda: "token", "read": lambda url, token: {"count": 1, "value": [lease]}}
        result = inspect("example", "project", 7, 3, "2030-05-01T00:00:00Z", **kwargs)
        self.assertEqual(result["status"], "covered-unverified")
        self.assertFalse(result["deployment_authorized"])
        self.assertFalse(result["artifact_provenance_verified"])
        kwargs["read"] = lambda url, token: [lease]
        self.assertEqual(inspect("example", "project", 7, 3, "2030-05-01T00:00:00Z", **kwargs)["status"], "covered-unverified")
        lease["validUntil"] = "2030-04-30T00:00:00Z"
        self.assertEqual(inspect("example", "project", 7, 3, "2030-05-01T00:00:00Z", **kwargs)["status"], "insufficient")
        lease["validUntil"] = "2030-05-01T00:00:00Z"
        self.assertEqual(inspect("example", "project", 7, 3, "2030-05-01T00:00:00Z", **kwargs)["status"], "insufficient")
        lease["runId"] = 8
        self.assertEqual(inspect("example", "project", 7, 3, "2030-05-01T00:00:00Z", **kwargs)["status"], "unknown")

    def test_unreadable_malformed_or_invalid_inputs_fail_closed(self):
        kwargs = {"now": datetime(2030, 1, 1, tzinfo=timezone.utc), "token_provider": lambda: "token", "read": lambda url, token: {"count": 2, "value": []}}
        self.assertEqual(inspect("example", "project", 7, 3, "2030-05-01T00:00:00Z", **kwargs)["status"], "unknown")
        self.assertEqual(inspect("example", "project", 7, 3, "2030-05-01", **kwargs)["status"], "invalid")
        self.assertEqual(inspect("example", "../project", 7, 3, "2030-05-01T00:00:00Z", **kwargs)["status"], "invalid")


if __name__ == "__main__":
    unittest.main()

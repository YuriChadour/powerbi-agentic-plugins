import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from capacity_readiness import inspect
from lifecycle import assess
from test_target_contract import valid


class CapacityReadinessTests(unittest.TestCase):
    def test_lifecycle_checks_capacity_only_when_explicitly_selected(self):
        target = valid()
        calls = []
        def read(identifier):
            calls.append(identifier)
            return {"status": "observed-active", "read_principal_access_only": True, "creation_authorized": False}
        with tempfile.TemporaryDirectory() as tmp:
            report = assess(Path(tmp), target, capacity_reader=read)
            self.assertEqual(calls, [])
            self.assertIn("selected_capacity_read", report["release_readiness"]["unverified_requirements"])
            report = assess(Path(tmp), target, inspect_capacity=True, capacity_reader=read)
            self.assertEqual(calls, [target["target"]["capacity_id"]])
            self.assertEqual(report["capacity_assessment"]["status"], "observed-active")
            self.assertNotIn("selected_capacity_read", report["release_readiness"]["unverified_requirements"])
            self.assertFalse(report["release_readiness"]["deployment_authorized"])

    def test_complete_paginated_inventory_and_inactive_capacity(self):
        chosen = "00000000-0000-4000-8000-000000000001"
        seen = []
        def read(endpoint):
            seen.append(endpoint)
            if endpoint == "capacities":
                return {"value": [], "continuationToken": "page", "continuationUri": "https://api.fabric.microsoft.com/v1/capacities?continuationToken=page"}
            return {"value": [{"id": chosen, "state": "Active"}]}
        result = inspect(chosen, read_page=read)
        self.assertEqual(result["status"], "observed-active")
        self.assertFalse(result["creation_authorized"])
        self.assertTrue(result["read_principal_access_only"])
        self.assertEqual(seen, ["capacities", "capacities?continuationToken=page"])
        self.assertEqual(inspect(chosen, read_page=lambda _: {"value": [{"id": chosen, "state": "Inactive"}]})["status"], "inactive")

    def test_missing_duplicate_untrusted_pagination_and_read_failure_fail_closed(self):
        chosen = "00000000-0000-4000-8000-000000000001"
        self.assertEqual(inspect(chosen, read_page=lambda _: {"value": []})["status"], "unknown")
        self.assertEqual(inspect(chosen, read_page=lambda _: {"value": [{"id": chosen, "state": "Active"}, {"id": chosen, "state": "Active"}]})["status"], "unknown")
        self.assertEqual(inspect(chosen, read_page=lambda _: {"value": [], "continuationToken": "page", "continuationUri": "https://evil.invalid/v1/capacities?continuationToken=page"})["status"], "unknown")
        def fail(_):
            raise OSError("token-marker")
        result = inspect(chosen, read_page=fail)
        self.assertEqual(result["status"], "unknown")
        self.assertNotIn("token-marker", str(result))
        self.assertEqual(inspect("not-an-id", read_page=fail)["status"], "invalid")


if __name__ == "__main__":
    unittest.main()

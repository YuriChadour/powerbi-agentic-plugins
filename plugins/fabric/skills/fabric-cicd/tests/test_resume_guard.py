import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from resume_guard import compare


class ResumeGuardTests(unittest.TestCase):
    def test_changed_target_revision_roles_resources_and_lock_stop(self):
        plan = {"version": 1, "target_id": "00000000-0000-4000-8000-000000000001", "revision": "a" * 40, "contract_sha256": "b" * 64, "roles": {"00000000-0000-4000-8000-000000000002": "Contributor"}, "protected_resources": {"environment": "fabric-test", "identity": "approved"}, "lock_id": "lock-1", "run_id": "run-1"}
        observed = dict(plan, access="authorized", lock_held=True)
        self.assertEqual(compare(plan, observed)["status"], "consistent-unverified")
        self.assertFalse(compare(plan, observed)["resume_authorized"])
        for change in ({"target_id": "00000000-0000-4000-8000-000000000003"}, {"revision": "c" * 40}, {"contract_sha256": "c" * 64}, {"roles": {}}, {"protected_resources": {}}, {"lock_held": False}, {"run_id": "other"}, {"access": "unknown"}):
            with self.subTest(change=change):
                self.assertEqual(compare(plan, dict(observed, **change))["status"], "blocked")

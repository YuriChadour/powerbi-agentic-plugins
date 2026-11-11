import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path

spec = importlib.util.spec_from_file_location("promotion", Path(__file__).parents[1] / "scripts" / "promotion_evidence.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PromotionEvidenceTests(unittest.TestCase):
    def test_trusted_records_must_link_digest_test_and_approval(self):
        digest = "a" * 64
        build = {"digest": digest, "revision": "b" * 40, "producer": "pipeline", "run_id": "build-run", "expires_at": "2030-01-01T00:00:00Z"}
        test = {"digest": digest, "producer": "pipeline", "build_run_id": "build-run", "run_id": "test-run", "target": "test-workspace", "status": "succeeded"}
        approval = {"digest": digest, "producer": "pipeline", "build_run_id": "build-run", "run_id": "approval", "test_run_id": "test-run", "status": "approved"}
        now = datetime(2029, 1, 1, tzinfo=timezone.utc)
        target = "test-workspace"
        self.assertEqual(module.compare(build, test, approval, digest, target, now), [])
        for changed in (
            dict(test, status="failed"), dict(test, digest="c" * 64),
            dict(test, producer="other"), dict(test, run_id="different"), dict(test, build_run_id="other-build"),
        ):
            with self.subTest(changed=changed):
                self.assertTrue(module.compare(build, changed, approval, digest, target, now))
        self.assertTrue(module.compare(build, test, dict(approval, status="pending"), digest, target, now))
        self.assertTrue(module.compare(build, test, approval, "c" * 64, target, now))
        self.assertTrue(module.compare(build, test, approval, digest, "wrong-target", now))
        self.assertTrue(module.compare(dict(build, expires_at="2020-01-01T00:00:00Z"), test, approval, digest, target, now))
        self.assertTrue(module.compare({}, test, approval, digest, target, now))


if __name__ == "__main__":
    unittest.main()

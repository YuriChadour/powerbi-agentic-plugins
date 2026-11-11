import hashlib
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from promotion_gate import check
from release_artifact import package
from snapshot_fixture import make_snapshot


class PromotionGateTests(unittest.TestCase):
    def test_digest_producer_revision_test_and_approval_are_bound(self):
        revision = "b" * 40
        artifact = make_snapshot(revision)
        digest = hashlib.sha256(artifact).hexdigest()
        build = {"digest": digest, "revision": revision, "producer": "pipeline", "run_id": "build", "expires_at": "2030-01-01T00:00:00Z"}
        test = {"digest": digest, "producer": "pipeline", "build_run_id": "build", "run_id": "test", "target": "test-target", "status": "succeeded"}
        approval = {"digest": digest, "producer": "pipeline", "build_run_id": "build", "run_id": "approval", "test_run_id": "test", "status": "approved"}
        context = {"expected_producer": "pipeline", "expected_build_run": "build", "expected_revision": revision, "expected_test_target": "test-target", "now": datetime(2029, 1, 1, tzinfo=timezone.utc)}
        self.assertEqual(check(artifact, digest, build, test, approval, **context)["status"], "consistent-unverified")
        self.assertFalse(check(artifact, digest, build, test, approval, **context)["deployment_authorized"])
        incomplete = package({"fabric/Example.Notebook/definition.json": b"{}"}, revision)
        incomplete_digest = hashlib.sha256(incomplete).hexdigest()
        self.assertEqual(check(incomplete, incomplete_digest, dict(build, digest=incomplete_digest), dict(test, digest=incomplete_digest), dict(approval, digest=incomplete_digest), **context)["status"], "blocked")
        for overrides in ({"expected_producer": "other"}, {"expected_revision": "c" * 40}, {"expected_test_target": "other"}):
            self.assertEqual(check(artifact, digest, build, test, approval, **dict(context, **overrides))["status"], "blocked")
        self.assertEqual(check(artifact, "c" * 64, build, test, approval, **context)["status"], "blocked")
        self.assertEqual(check(artifact, digest, build, dict(test, status="failed"), approval, **context)["status"], "blocked")
        self.assertEqual(check(artifact, digest, build, test, dict(approval, status="pending"), **context)["status"], "blocked")

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from release_status import inspect
from test_managed_items import valid_contract
from test_target_contract import valid


class ReleaseStatusTests(unittest.TestCase):
    def test_test_prod_linkage_is_reported_but_never_authenticated(self):
        managed = valid_contract()
        digest = "a" * 64
        revision = "b" * 40
        test_id = managed["workspaces"]["test"]["id"]
        prod_id = managed["workspaces"]["prod"]["id"]
        records = {
            "build": {"digest": digest, "revision": revision, "producer": "builder", "run_id": "build", "expires_at": "2030-01-01T00:00:00Z"},
            "test": {"digest": digest, "producer": "builder", "build_run_id": "build", "run_id": "test-run", "target": test_id, "status": "succeeded"},
            "approval": {"digest": digest, "producer": "builder", "build_run_id": "build", "run_id": "approval", "test_run_id": "test-run", "status": "approved"},
            "prod": {"digest": digest, "target": prod_id, "run_id": "prod-run", "status": "succeeded", "test_run_id": "test-run"},
        }
        now = datetime(2029, 1, 1, tzinfo=timezone.utc)
        result = inspect(records, managed, now)
        self.assertEqual(result["promotion_link"], "consistent-unverified")
        self.assertEqual(result["test"]["artifact_sha256"], digest)
        self.assertEqual(result["prod"]["artifact_sha256"], digest)
        self.assertEqual(result["test"]["recorded_workspace_id"], test_id)
        self.assertEqual(result["prod"]["recorded_workspace_id"], prod_id)
        self.assertFalse(result["records_authenticated"])
        self.assertFalse(result["deployment_authorized"])
        expired = copy.deepcopy(records)
        expired["build"]["expires_at"] = "2028-01-01T00:00:00Z"
        self.assertFalse(inspect(expired, managed, now)["test_and_approval_consistent"])
        failed = copy.deepcopy(records)
        failed["test"]["status"] = "failed"
        self.assertEqual(inspect(failed, managed, now)["promotion_link"], "mismatch-or-incomplete")
        mismatch = copy.deepcopy(records)
        mismatch["prod"]["digest"] = "c" * 64
        mismatch_result = inspect(mismatch, managed, now)
        self.assertEqual(mismatch_result["promotion_link"], "mismatch-or-incomplete")
        self.assertEqual(mismatch_result["prod"]["artifact_sha256"], "c" * 64)
        self.assertIn("PROD artifact digest differs from the build", mismatch_result["linkage_issues"])
        mismatch["prod"]["digest"] = "private-marker"
        mismatch["prod"]["target"] = "private-marker"
        safe = inspect(mismatch, managed, now)
        self.assertIsNone(safe["prod"]["artifact_sha256"])
        self.assertIsNone(safe["prod"]["recorded_workspace_id"])
        self.assertNotIn("private-marker", json.dumps(safe))
        records["test"]["extra_secret"] = "private-marker"
        result = inspect(records, managed, now)
        self.assertNotIn("private-marker", json.dumps(result))
        self.assertFalse(result["test_and_approval_consistent"])

    def test_lifecycle_status_reads_record_without_writes(self):
        managed = valid_contract()
        managed["managed_items"] = [dict(managed["managed_items"][1], path="example.Notebook", dependencies=[])]
        digest, revision = "a" * 64, "b" * 40
        records = {
            "build": {"digest": digest, "revision": revision, "producer": "builder", "run_id": "build", "expires_at": "2999-01-01T00:00:00Z"},
            "test": {"digest": digest, "producer": "builder", "build_run_id": "build", "run_id": "test-run", "target": managed["workspaces"]["test"]["id"], "status": "succeeded"},
            "approval": {"digest": digest, "producer": "builder", "build_run_id": "build", "run_id": "approval", "test_run_id": "test-run", "status": "approved"},
            "prod": None,
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "target.json").write_text(json.dumps(valid()), encoding="utf-8")
            (root / "managed.json").write_text(json.dumps(managed), encoding="utf-8")
            (root / "evidence.json").write_text(json.dumps(records), encoding="utf-8")
            before = {path.name: path.read_bytes() for path in root.iterdir()}
            script = Path(__file__).parents[1] / "scripts" / "lifecycle.py"
            result = subprocess.run([sys.executable, str(script), "status", "--repo", str(root), "--contract", str(root / "target.json"), "--managed-contract", str(root / "managed.json"), "--release-evidence", str(root / "evidence.json")], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)["release_status"]
            self.assertEqual(report["status"], "recorded-unverified")
            self.assertFalse(report["records_authenticated"])
            self.assertIsNone(report["prod"]["artifact_sha256"])
            self.assertIsNone(report["prod"]["recorded_workspace_id"])
            self.assertEqual(before, {path.name: path.read_bytes() for path in root.iterdir()})
            (root / "evidence.json").write_text("{}", encoding="utf-8")
            invalid = subprocess.run([sys.executable, str(script), "status", "--repo", str(root), "--contract", str(root / "target.json"), "--managed-contract", str(root / "managed.json"), "--release-evidence", str(root / "evidence.json")], capture_output=True, text=True)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertEqual(json.loads(invalid.stdout)["status"], "invalid")

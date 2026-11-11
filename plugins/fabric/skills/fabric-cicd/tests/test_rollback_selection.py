import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from rollback_selection import assess
from snapshot_fixture import make_snapshot
from test_target_contract import valid


class RollbackSelectionTests(unittest.TestCase):
    def test_requires_retained_target_verified_artifact_and_new_approval(self):
        revision = "a" * 40
        data = make_snapshot(revision)
        digest = hashlib.sha256(data).hexdigest()
        record = {"digest": digest, "source_revision": revision, "target": "test", "producer": "pipeline", "run_id": "123", "verification": "succeeded", "verified_at": "2028-01-01T00:00:00Z", "expires_at": "2030-01-01T00:00:00Z"}
        kwargs = {"target": "test", "producer": "pipeline", "now": datetime(2029, 1, 1, tzinfo=timezone.utc)}
        result = assess(data, digest, record, **kwargs)
        self.assertEqual(result["status"], "candidate-unverified")
        self.assertTrue(result["approval_required"])
        self.assertTrue(result["target_preflight_required"])
        self.assertFalse(result["deletions_authorized"])
        self.assertEqual(result["prior_verification"]["run_id"], "123")
        for changed in (dict(record, verification="failed"), dict(record, target="prod"), dict(record, expires_at="2028-02-01T00:00:00Z"), dict(record, digest="b" * 64)):
            self.assertEqual(assess(data, digest, changed, **kwargs)["status"], "blocked")
        unsafe = assess(data, digest, dict(record, run_id="private-marker"), **kwargs)
        self.assertEqual(unsafe["status"], "blocked")
        self.assertNotIn("private-marker", json.dumps(unsafe))
        self.assertEqual(assess(data, "b" * 64, record, **kwargs)["status"], "blocked")

    def test_lifecycle_plan_checks_target_and_requires_new_protected_approval(self):
        revision = "a" * 40
        data = make_snapshot(revision)
        digest = hashlib.sha256(data).hexdigest()
        target = "00000000-0000-4000-8000-000000000002"
        contract = valid()
        contract["target"].pop("workspace_name")
        contract["target"].update({"class": "test", "workspace_id": target})
        contract["deployment"]["write_guard"] = "ALLOW_FABRIC_TEST_WRITE"
        record = {"digest": digest, "source_revision": revision, "target": target, "producer": "pipeline", "run_id": "123", "verification": "succeeded", "verified_at": "2020-01-01T00:00:00Z", "expires_at": "2999-01-01T00:00:00Z"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "snapshot.zip").write_bytes(data)
            (root / "target.json").write_text(json.dumps(contract), encoding="utf-8")
            (root / "record.json").write_text(json.dumps(record), encoding="utf-8")
            script = Path(__file__).parents[1] / "scripts" / "lifecycle.py"
            command = [sys.executable, str(script), "rollback-plan", "--repo", str(root), "--contract", str(root / "target.json"), "--artifact", str(root / "snapshot.zip"), "--digest", digest, "--verification-record", str(root / "record.json"), "--producer", "pipeline"]
            before = {path.name: path.read_bytes() for path in root.iterdir()}
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "candidate-unverified")
            self.assertTrue(report["approval_required"])
            self.assertTrue(report["target_preflight_required"])
            self.assertEqual(report["prior_verification"]["run_id"], "123")
            self.assertEqual(before, {path.name: path.read_bytes() for path in root.iterdir()})
            contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000001"
            (root / "target.json").write_text(json.dumps(contract), encoding="utf-8")
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)

import hashlib
import io
import json
import sys
import unittest
import zipfile
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import build_provenance
from build_provenance import inspect
from snapshot_fixture import make_snapshot


class BuildProvenanceTests(unittest.TestCase):
    def test_cli_binds_optional_metadata_and_retention_reads_to_same_run(self):
        revision = "a" * 40
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            values = {
                "artifact": b"artifact", "metadata": b"{}",
                "build": json.dumps({"build_id": 12, "definition_id": 9, "branch": "refs/heads/DEV", "revision": revision}).encode(),
                "contract": json.dumps({"source": {"branch": "DEV", "revision": revision, "source_root": "fabric"}, "deployment": {"organization": "org", "project": "project"}, "evidence": {"retention_days": 1}}).encode(),
                "managed-contract": json.dumps({"source_root": "fabric", "dev_git": {"branch": "DEV", "repository": {}}}).encode(),
            }
            args = []
            for name, value in values.items():
                path = root / name
                path.write_bytes(value)
                args.extend(["--" + name, str(path)])
            deadline = (datetime.now(timezone.utc) + timedelta(days=365)).isoformat()
            args.extend(["--inspect-artifact-name", "fabric-source-snapshot", "--retention-until", deadline])
            with patch.object(sys, "argv", ["build_provenance.py", *args]), patch.object(build_provenance, "validate_contract", return_value=[]), patch.object(build_provenance, "validate_managed", return_value=[]), patch.object(build_provenance, "inspect", return_value={"status": "producer-match-artifact-origin-unverified"}), patch("azure_devops_artifact.inspect", return_value={"status": "observed-unverified"}) as artifact, patch("azure_devops_retention.inspect", return_value={"status": "covered-unverified"}) as retention, redirect_stdout(io.StringIO()):
                self.assertEqual(build_provenance.main(), 0)
                artifact.assert_called_once_with("org", "project", 9, 12, "fabric-source-snapshot")
                retention.assert_called_once_with("org", "project", 12, 9, deadline)
                retention.return_value = {"status": "unknown"}
                self.assertEqual(build_provenance.main(), 1)
                sys.argv[-1] = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    build_provenance.main()

    def test_matching_producer_does_not_authenticate_local_artifact_origin(self):
        revision = "a" * 40
        artifact = make_snapshot(revision)
        digest = hashlib.sha256(artifact).hexdigest()
        requirement = {"build_id": 12, "definition_id": 9, "repository_id": "00000000-0000-4000-8000-000000000001", "branch": "refs/heads/DEV", "revision": revision}
        metadata = {"version": 1, "build_id": "12", "pipeline_id": "9", "source_branch": "refs/heads/DEV", "source_revision": revision, "artifact_sha256": digest, "provenance_authenticated": False}
        reader = lambda *args, **kwargs: {"status": "matched-unverified", "source_repository_match": "matched-unverified"}
        result = inspect(artifact, metadata, requirement, "org", "project", {}, build_reader=reader)
        self.assertEqual(result["status"], "producer-match-artifact-origin-unverified")
        self.assertFalse(result["artifact_provenance_verified"])
        self.assertFalse(result["deployment_authorized"])
        self.assertEqual(inspect(artifact + b"x", metadata, requirement, "org", "project", {}, build_reader=reader)["status"], "blocked")
        self.assertEqual(inspect(artifact, dict(metadata, build_id="13"), requirement, "org", "project", {}, build_reader=reader)["status"], "blocked")
        self.assertEqual(inspect(artifact, metadata, requirement, "org", "project", {}, build_reader=lambda *a, **k: {"status": "unknown"})["status"], "unknown")
        with zipfile.ZipFile(io.BytesIO(artifact)) as archive:
            managed = json.loads(archive.read("cicd/managed-items.yml"))
        self.assertEqual(inspect(artifact, metadata, requirement, "org", "project", {}, expected_managed=managed, build_reader=reader)["status"], "producer-match-artifact-origin-unverified")
        managed["protected_resources"]["test"]["environment"] = "other"
        self.assertEqual(inspect(artifact, metadata, requirement, "org", "project", {}, expected_managed=managed, build_reader=reader)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()

import hashlib
import io
import json
import stat
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from azure_devops_artifact_download import _unpack, fetch
import azure_devops_artifact_download as downloader_module
from snapshot_fixture import make_snapshot


class ArtifactDownloadTests(unittest.TestCase):
    def test_cli_writes_only_new_output_after_success(self):
        revision = "a" * 40
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = {
                "build": {"branch": "refs/heads/DEV", "revision": revision},
                "contract": {"source": {"branch": "DEV", "revision": revision, "source_root": "fabric"}, "deployment": {"organization": "org", "project": "project"}},
                "managed-contract": {"source_root": "fabric", "dev_git": {"branch": "DEV", "repository": {}}},
            }
            args = []
            for name, value in inputs.items():
                path = root / name
                path.write_text(json.dumps(value), encoding="utf-8")
                args.extend(["--" + name, str(path)])
            destination = root / "snapshot.zip"
            args.extend(["--download-host", "artifacts.example.com", "--output", str(destination)])
            with patch.object(sys, "argv", ["download.py", *args]), patch.object(downloader_module, "validate_contract", return_value=[]), patch.object(downloader_module, "validate_managed", return_value=[]), patch.object(downloader_module, "fetch", return_value=({"status": "retrieved-unverified", "deployment_authorized": False}, b"checked")), redirect_stdout(io.StringIO()):
                self.assertEqual(downloader_module.main(), 0)
                self.assertEqual(destination.read_bytes(), b"checked")
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    downloader_module.main()
                self.assertEqual(destination.read_bytes(), b"checked")

    def test_exact_run_download_is_checked_but_does_not_authorize(self):
        revision = "a" * 40
        source = make_snapshot(revision)
        requirement = {"build_id": 12, "definition_id": 9, "repository_id": "00000000-0000-4000-8000-000000000001", "branch": "refs/heads/DEV", "revision": revision}
        metadata = {"version": 1, "build_id": "12", "pipeline_id": "9", "source_branch": "refs/heads/DEV", "source_revision": revision, "artifact_sha256": hashlib.sha256(source).hexdigest(), "provenance_authenticated": False}
        with zipfile.ZipFile(io.BytesIO(source)) as archive:
            managed = json.loads(archive.read("cicd/managed-items.yml"))
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr("fabric-source.zip", source)
            archive.writestr("build-metadata.json", json.dumps(metadata))
        calls = []
        def read(url, token):
            calls.append((url, token))
            return {"name": "fabric-source-snapshot", "signedContent": {"url": "https://artifacts.example.com/download?signature=private-marker", "signatureExpires": "2030-01-01T00:00:00Z"}}
        def download(url):
            self.assertIn("private-marker", url)
            return output.getvalue()
        reader = lambda *args, **kwargs: {"status": "matched-unverified", "source_repository_match": "matched-unverified"}
        options = dict(token_provider=lambda: "token-marker", metadata_reader=read, downloader=download, build_reader=reader, now=datetime(2029, 1, 1, tzinfo=timezone.utc))
        result, data = fetch("org", "project", requirement, {}, managed, "artifacts.example.com", **options)
        self.assertEqual(result["status"], "retrieved-unverified")
        self.assertEqual(data, source)
        self.assertFalse(result["artifact_provenance_verified"])
        self.assertFalse(result["deployment_authorized"])
        self.assertNotIn("marker", json.dumps(result))
        self.assertIn("/pipelines/9/runs/12/artifacts?", calls[0][0])
        self.assertNotIn("token-marker", calls[0][0])
        target = {"selected": "target"}
        canonical = lambda value: hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
        review = {"version": 1, "status": "plan-unverified", "scope": "source-snapshot-only", "queue_authorized": False, "deployment_authorized": False, "pipeline_protection_verified": False, "organization": "org", "project": "project", "pipeline_id": 9, "source_branch": "refs/heads/DEV", "source_revision": revision, "repository_id": requirement["repository_id"], "target_contract_sha256": canonical(target), "managed_contract_sha256": canonical(managed), "snapshot_sha256": hashlib.sha256(source).hexdigest(), "committed_asset_sha256": {"cicd/fabric-source-snapshot.yml": "b" * 64}}
        result, data = fetch("org", "project", requirement, {}, managed, "artifacts.example.com", reviewed_plan=review, target=target, **options)
        self.assertEqual(result["queue_review_consistency"], "matched-unverified")
        self.assertEqual(result["queue_review_sha256"], canonical(review))
        self.assertEqual(data, source)
        queued = {"status": "queued-unverified", "run_id": 12, "source_revision": revision, "expected_snapshot_sha256": review["snapshot_sha256"], "review_sha256": canonical(review), "external_write_attempted": True, "artifact_provenance_verified": False, "deployment_authorized": False}
        result, data = fetch("org", "project", requirement, {}, managed, "artifacts.example.com", reviewed_plan=review, target=target, queue_result=queued, **options)
        self.assertEqual(result["queue_result_consistency"], "matched-unverified")
        self.assertEqual(data, source)
        count = len(calls)
        self.assertEqual(fetch("org", "project", requirement, {}, managed, "artifacts.example.com", reviewed_plan=review, target=target, queue_result=dict(queued, run_id=13), **options)[0]["status"], "unknown")
        self.assertEqual(len(calls), count)
        wrong_review = dict(review, source_revision="b" * 40)
        self.assertEqual(fetch("org", "project", requirement, {}, managed, "artifacts.example.com", reviewed_plan=wrong_review, target=target, **options)[0]["status"], "unknown")
        self.assertEqual(len(calls), count)
        wrong_digest = dict(review, snapshot_sha256="c" * 64)
        self.assertEqual(fetch("org", "project", requirement, {}, managed, "artifacts.example.com", reviewed_plan=wrong_digest, target=target, **options)[0]["status"], "unknown")
        result, data = fetch("org", "project", requirement, {}, managed, "other.example.com", **options)
        self.assertEqual(result["status"], "unknown")
        self.assertIsNone(data)
        count = len(calls)
        options["build_reader"] = lambda *args, **kwargs: {"status": "mismatch"}
        self.assertEqual(fetch("org", "project", requirement, {}, managed, "artifacts.example.com", **options)[0]["status"], "unknown")
        self.assertEqual(len(calls), count)
        options["build_reader"] = reader
        options["downloader"] = lambda url: b"not-an-archive"
        self.assertEqual(fetch("org", "project", requirement, {}, managed, "artifacts.example.com", **options)[0]["status"], "unknown")
        options["downloader"] = download
        options["metadata_reader"] = lambda url, token: {"name": "fabric-source-snapshot", "signedContent": {"url": "https://artifacts.example.com:443/download?signature=private-marker", "signatureExpires": "2030-01-01T00:00:00Z"}}
        self.assertEqual(fetch("org", "project", requirement, {}, managed, "artifacts.example.com", **options)[0]["status"], "unknown")
        options["metadata_reader"] = read
        self.assertEqual(fetch("org", "project", requirement, {}, managed, "127.0.0.1", **options)[0]["status"], "unknown")
        options["now"] = datetime(2031, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(fetch("org", "project", requirement, {}, managed, "artifacts.example.com", **options)[0]["status"], "unknown")

    def test_extra_duplicate_and_symlink_members_are_rejected(self):
        for kind in ("extra", "duplicate", "symlink"):
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w") as archive:
                if kind == "symlink":
                    info = zipfile.ZipInfo("fabric-source.zip")
                    info.create_system = 3
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(info, "target")
                else:
                    archive.writestr("fabric-source.zip", b"source")
                archive.writestr("build-metadata.json", "{}")
                if kind == "extra":
                    archive.writestr("../outside", b"bad")
                if kind == "duplicate":
                    with self.assertWarns(UserWarning):
                        archive.writestr("fabric-source.zip", b"other")
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                _unpack(output.getvalue())


if __name__ == "__main__":
    unittest.main()

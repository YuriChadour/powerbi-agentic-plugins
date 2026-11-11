import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_managed_items import valid_contract

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import pipeline_source_snapshot as module


class PipelineSourceSnapshotTests(unittest.TestCase):
    def test_detached_git_checkout_packages_committed_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q", "-b", "DEV")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", "baseline")
            baseline = git("rev-parse", "HEAD")
            contract = valid_contract()
            contract["dev_git"]["branch"] = "DEV"
            contract["dev_git"]["initial_sync"]["source_revision"] = baseline
            contract["managed_items"] = [dict(contract["managed_items"][0], path="Example.Lakehouse", dependencies=[])]
            folder = root / "fabric" / "Example.Lakehouse"
            folder.mkdir(parents=True)
            (folder / "lakehouse.metadata.json").write_text("{}", encoding="utf-8")
            item = contract["managed_items"][0]
            (folder / ".platform").write_text(json.dumps({"metadata": {"type": "Lakehouse", "displayName": "Example"}, "config": {"logicalId": item["logical_id"]}}), encoding="utf-8")
            (root / "cicd").mkdir()
            (root / "cicd" / "managed-items.yml").write_text(json.dumps(contract), encoding="utf-8")
            (root / "cicd" / "requirements-fabric-cicd.lock").write_text("example==1.0\n", encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "source")
            revision = git("rev-parse", "HEAD")
            git("checkout", "--detach", "-q")
            git("update-ref", "-d", "refs/heads/DEV")
            output = root / "snapshot.zip"
            result = module.build(root, output, {"BUILD_SOURCEBRANCH": "refs/heads/DEV", "BUILD_SOURCEVERSION": revision})
            self.assertEqual(result["status"], "source-snapshot-only")
            self.assertTrue(output.is_file())
            self.assertNotEqual(subprocess.run(["git", "-C", str(root), "show-ref", "--verify", "--quiet", "refs/heads/DEV"]).returncode, 0)

    def test_detached_checkout_uses_and_removes_temporary_branch_ref(self):
        revision = "a" * 40
        mapping = valid_contract()
        mapping["dev_git"]["branch"] = "DEV"
        raw = json.dumps(mapping).encode()
        commands = []
        def git(repo, *args, check=True):
            commands.append(args)
            if args == ("rev-parse", "HEAD"):
                return SimpleNamespace(returncode=0, stdout=revision.encode())
            if args[:2] == ("cat-file", "-s"):
                return SimpleNamespace(returncode=0, stdout=str(len(raw)).encode())
            if args[0] == "show":
                return SimpleNamespace(returncode=0, stdout=raw)
            if args[:2] == ("rev-parse", "--verify"):
                return SimpleNamespace(returncode=1, stdout=b"")
            return SimpleNamespace(returncode=0, stdout=b"")
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "_git", side_effect=git), patch.object(module, "source_snapshot", return_value=b"snapshot"):
            output = Path(temp) / "snapshot.zip"
            result = module.build(Path(temp), output, {"BUILD_SOURCEBRANCH": "refs/heads/DEV", "BUILD_SOURCEVERSION": revision})
            self.assertFalse(result["release_authorized"])
            self.assertEqual(output.read_bytes(), b"snapshot")
            self.assertIn(("update-ref", "refs/heads/DEV", revision, "0" * 40), commands)
            self.assertIn(("update-ref", "-d", "refs/heads/DEV", revision), commands)
            output.unlink()
            commands.clear()
            with patch.object(module, "source_snapshot", side_effect=ValueError("invalid source")), self.assertRaises(ValueError):
                module.build(Path(temp), output, {"BUILD_SOURCEBRANCH": "refs/heads/DEV", "BUILD_SOURCEVERSION": revision})
            self.assertFalse(output.exists())
            self.assertIn(("update-ref", "-d", "refs/heads/DEV", revision), commands)

    def test_wrong_checkout_branch_and_revision_stop_before_packaging(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "source_snapshot") as snapshot:
            with self.assertRaises(ValueError):
                module.build(Path(temp), Path(temp) / "output", {"BUILD_SOURCEBRANCH": "refs/pull/1/merge", "BUILD_SOURCEVERSION": "a" * 40})
            with self.assertRaises(ValueError):
                module.build(Path(temp), Path(temp) / "output", {"BUILD_SOURCEBRANCH": "refs/heads/DEV", "BUILD_SOURCEVERSION": "bad"})
            snapshot.assert_not_called()

    def test_branch_mismatch_stops_before_creating_a_ref(self):
        mapping = valid_contract()
        mapping["dev_git"]["branch"] = "DEV"
        raw = json.dumps(mapping).encode()
        revision = "a" * 40
        calls = []
        def git(repo, *args, check=True):
            calls.append(args)
            if args == ("rev-parse", "HEAD"):
                output = revision.encode()
            elif args[:2] == ("cat-file", "-s"):
                output = str(len(raw)).encode()
            elif args[0] == "show":
                output = raw
            else:
                raise AssertionError("Unexpected Git operation")
            return SimpleNamespace(returncode=0, stdout=output)
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "_git", side_effect=git), patch.object(module, "source_snapshot") as snapshot:
            with self.assertRaisesRegex(ValueError, "source branch"):
                module.build(Path(temp), Path(temp) / "output", {"BUILD_SOURCEBRANCH": "refs/heads/OTHER", "BUILD_SOURCEVERSION": revision})
            snapshot.assert_not_called()
            self.assertFalse(any(call[0] == "update-ref" for call in calls))

    def test_pipeline_metadata_binds_claimed_run_revision_and_digest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            metadata = root / "metadata.json"
            result = {"status": "source-snapshot-only", "revision": "a" * 40, "sha256": "b" * 64, "release_authorized": False}
            args = ["snapshot", "--repo", temp, "--output", str(root / "snapshot.zip"), "--metadata", str(metadata)]
            variables = {"BUILD_BUILDID": "42", "SYSTEM_DEFINITIONID": "5", "BUILD_SOURCEBRANCH": "refs/heads/DEV"}
            with patch.object(sys, "argv", args), patch.dict(os.environ, variables), patch.object(module, "build", return_value=result), patch("sys.stdout", new_callable=__import__("io").StringIO):
                self.assertEqual(module.main(), 0)
            record = json.loads(metadata.read_text(encoding="utf-8"))
            self.assertEqual((record["build_id"], record["pipeline_id"], record["source_revision"], record["artifact_sha256"]), ("42", "5", "a" * 40, "b" * 64))
            self.assertFalse(record["provenance_authenticated"])
            metadata.unlink()
            with patch.object(sys, "argv", args), patch.dict(os.environ, dict(variables, BUILD_BUILDID="bad")), patch.object(module, "build") as build, patch("sys.stderr", new_callable=__import__("io").StringIO), self.assertRaises(SystemExit):
                module.main()
            build.assert_not_called()
            self.assertFalse(metadata.exists())


if __name__ == "__main__":
    unittest.main()

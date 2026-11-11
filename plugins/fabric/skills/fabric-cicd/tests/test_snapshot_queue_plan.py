import copy
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from test_managed_items import valid_contract
from test_target_contract import valid

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from snapshot_queue_plan import _queue, plan, queue
import snapshot_queue_plan as queue_module


class SnapshotQueuePlanTests(unittest.TestCase):
    def test_cli_plan_is_read_only_and_save_is_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target, managed, output = root / "target.json", root / "managed.json", root / "review.json"
            target.write_text("{}", encoding="utf-8")
            managed.write_text("{}", encoding="utf-8")
            args = ["--repo", str(root), "--contract", str(target), "--managed-contract", str(managed), "--remote", "origin", "--pipeline-id", "7", "--pipeline-name", "snapshot", "--agent-image", "windows-2022", "--python-version", "3.11.4"]
            report = {"status": "plan-unverified", "scope": "source-snapshot-only", "queue_authorized": False}
            with patch.object(queue_module, "plan", return_value=report), redirect_stdout(StringIO()):
                with patch.object(sys, "argv", ["queue.py", "plan", *args]):
                    self.assertEqual(queue_module.main(), 0)
                    self.assertFalse(output.exists())
                with patch.object(sys, "argv", ["queue.py", "save-plan", *args, "--output", str(output)]):
                    self.assertEqual(queue_module.main(), 0)
                    self.assertEqual(json.loads(output.read_text(encoding="utf-8")), report)
                    with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                        queue_module.main()
                with patch.object(sys, "argv", ["queue.py", "queue", *args, "--reviewed", str(output)]), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    queue_module.main()

    def test_queue_requires_confirmation_and_rechecks_the_review(self):
        reviewed = {"status": "plan-unverified", "scope": "source-snapshot-only", "source_revision": "a" * 40, "snapshot_sha256": "b" * 64}
        calls = []
        writer = lambda value: calls.append(value) or {"run_id": 42}
        inputs = (Path("."), {}, {}, "origin", 7, "pipeline", "windows-2022", "3.11.4", reviewed)
        self.assertEqual(queue(*inputs, confirmed=False, planner=lambda *a: reviewed, writer=writer)["status"], "blocked")
        self.assertEqual(queue(*inputs, confirmed=True, planner=lambda *a: dict(reviewed, source_revision="b" * 40), writer=writer)["status"], "blocked")
        self.assertEqual(calls, [])
        result = queue(*inputs, confirmed=True, planner=lambda *a: reviewed, writer=writer)
        self.assertEqual(result["status"], "queued-unverified")
        self.assertEqual(result["run_id"], 42)
        self.assertEqual(result["review_sha256"], queue_module._hash(reviewed))
        self.assertEqual(result["expected_snapshot_sha256"], reviewed["snapshot_sha256"])
        self.assertFalse(result["deployment_authorized"])
        self.assertEqual(len(calls), 1)
        def fail(_):
            raise ValueError("secret-marker")
        result = queue(*inputs, confirmed=True, planner=lambda *a: reviewed, writer=fail)
        self.assertEqual(result["status"], "unknown")
        self.assertTrue(result["external_write_attempted"])
        self.assertNotIn("secret-marker", json.dumps(result))

    def test_queue_request_has_only_selected_run_inputs(self):
        selected = {"organization": "org", "project": "project", "pipeline_id": 7, "source_branch": "refs/heads/DEV", "source_revision": "a" * 40, "repository_id": "00000000-0000-4000-8000-000000000001"}
        response_body = {"id": 42, "definition": {"id": 7}, "sourceBranch": "refs/heads/DEV", "sourceVersion": "a" * 40, "repository": {"id": selected["repository_id"], "type": "TfsGit"}}
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size): return json.dumps(response_body).encode()
        class Opener:
            def open(self, request, timeout):
                self.request = request
                return Response()
        opener = Opener()
        with patch.dict("os.environ", {"AZURE_DEVOPS_WRITE_TOKEN": "token-marker"}), patch("snapshot_queue_plan.urllib.request.build_opener", return_value=opener):
            self.assertEqual(_queue(selected), {"run_id": 42})
        self.assertEqual(opener.request.get_method(), "POST")
        self.assertEqual(json.loads(opener.request.data), {"definition": {"id": 7}, "sourceBranch": "refs/heads/DEV", "sourceVersion": "a" * 40})
        self.assertEqual(opener.request.full_url, "https://dev.azure.com/org/project/_apis/build/builds?api-version=7.1")
        self.assertNotIn("token-marker", opener.request.full_url)
        response_body["sourceVersion"] = "b" * 40
        with patch.dict("os.environ", {"AZURE_DEVOPS_WRITE_TOKEN": "token-marker"}), patch("snapshot_queue_plan.urllib.request.build_opener", return_value=opener), self.assertRaises(ValueError):
            _queue(selected)

    def test_plan_binds_revision_committed_assets_and_exact_pipeline(self):
        target, managed = valid(), valid_contract()
        managed["dev_git"]["repository"] = {"provider": "AzureDevOps", "organization": "org", "project": "project", "repository": "example-repository"}
        target["managed_items"] = [{key: item[key] for key in ("path", "type", "dependencies")} for item in managed["managed_items"]]
        assets = {"cicd/fabric-source-snapshot.yml": b"reviewed yaml", "cicd/pipeline_source_snapshot.py": b"reviewed script"}
        def commit(repo, revision, path):
            self.assertEqual(revision, target["source"]["revision"])
            return json.dumps(managed).encode() if path == "cicd/managed-items.yml" else assets[path]
        pipeline = {"status": "matched-unverified", "pipeline_id": 7, "yaml_path": "cicd/fabric-source-snapshot.yml", "repository_id": "00000000-0000-4000-8000-000000000001", "source_project_id": "00000000-0000-4000-8000-000000000002"}
        options = dict(revision_reader=lambda *a: {"status": "observed"}, repository_reader=lambda *a: {"status": "matched-unverified"}, pipeline_reader=lambda *a: pipeline, snapshot_builder=lambda *a: b"selected snapshot", commit_reader=commit, asset_builder=lambda *a: assets)
        with tempfile.TemporaryDirectory() as tmp:
            result = plan(Path(tmp), target, managed, "origin", 7, "snapshot", "windows-2022", "3.11.4", **options)
            self.assertEqual(result["status"], "plan-unverified")
            self.assertEqual(result["source_revision"], "a" * 40)
            self.assertFalse(result["queue_authorized"])
            self.assertFalse(result["deployment_authorized"])
            changed = dict(options, asset_builder=lambda *a: {"cicd/fabric-source-snapshot.yml": b"different"})
            self.assertEqual(plan(Path(tmp), target, managed, "origin", 7, "snapshot", "windows-2022", "3.11.4", **changed)["status"], "blocked")
            wrong_pipeline = dict(options, pipeline_reader=lambda *a: dict(pipeline, yaml_path="pbi/pipeline.yml"))
            self.assertEqual(plan(Path(tmp), target, managed, "origin", 7, "snapshot", "windows-2022", "3.11.4", **wrong_pipeline)["status"], "blocked")
            subset = copy.deepcopy(target)
            subset["managed_items"] = subset["managed_items"][:1]
            self.assertEqual(plan(Path(tmp), subset, managed, "origin", 7, "snapshot", "windows-2022", "3.11.4", **options)["status"], "blocked")


if __name__ == "__main__":
    unittest.main()

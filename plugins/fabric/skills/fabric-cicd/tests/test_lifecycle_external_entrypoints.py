import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import lifecycle
import fabric_workspace_apply
import fabric_workspace_role_apply
import snapshot_queue_plan
import managed_name_resolution


class ExternalEntrypointTests(unittest.TestCase):
    def test_item_name_mode_calls_only_explicit_read_helper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target, managed, artifact = (root / name for name in ("target.json", "managed.json", "snapshot.zip"))
            target.write_text("{}", encoding="utf-8")
            managed.write_text("{}", encoding="utf-8")
            artifact.write_bytes(b"snapshot")
            args = ["lifecycle.py", "inspect-item-name", "--repo", str(root), "--contract", str(target), "--managed-contract", str(managed), "--artifact", str(artifact), "--digest", "a" * 64, "--item-path", "Example.Notebook"]
            result = {"status": "not-observed", "absence_proven": False, "deployment_authorized": False}
            with patch.object(sys, "argv", args), patch.object(managed_name_resolution, "inspect", return_value=result) as read, redirect_stdout(StringIO()):
                self.assertEqual(lifecycle.main(), 0)
                read.assert_called_once_with(b"snapshot", "a" * 64, {}, {}, "Example.Notebook")
    def test_item_links_are_explicit_and_require_target_inventory_and_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target, managed, links, artifact = (root / name for name in ("target.json", "managed.json", "links.json", "snapshot.zip"))
            target.write_text("{}", encoding="utf-8")
            managed.write_text("{}", encoding="utf-8")
            links.write_text('[{"version": 1}]', encoding="utf-8")
            artifact.write_bytes(b"snapshot")
            args = ["lifecycle.py", "plan", "--repo", str(root), "--contract", str(target), "--managed-contract", str(managed), "--inspect-target", "--inspect-items", "--inspect-item-links", str(links), "--artifact", str(artifact), "--digest", "a" * 64]
            with patch.object(sys, "argv", args), patch.object(lifecycle, "assess", return_value={"status": "inputs-valid-lifecycle-unverified"}) as assess, redirect_stdout(StringIO()):
                self.assertEqual(lifecycle.main(), 0)
                self.assertEqual(assess.call_args.kwargs["item_links"], [{"version": 1}])
                self.assertEqual(assess.call_args.kwargs["item_artifact"], b"snapshot")
            links.write_text('{"version": 1}', encoding="utf-8")
            with patch.object(sys, "argv", args), patch.object(lifecycle, "assess", return_value={"status": "inputs-valid-lifecycle-unverified"}) as assess, redirect_stdout(StringIO()):
                self.assertEqual(lifecycle.main(), 0)
                self.assertEqual(assess.call_args.kwargs["item_links"], [{"version": 1}])
            links.write_text("null", encoding="utf-8")
            with patch.object(sys, "argv", args), patch.object(lifecycle, "assess") as assess, redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                lifecycle.main()
            assess.assert_not_called()

    def test_both_operations_require_saved_review_and_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target, managed, review = root / "target.json", root / "managed.json", root / "review.json"
            target.write_text("{}", encoding="utf-8")
            managed.write_text("{}", encoding="utf-8")
            common = ["--repo", str(root), "--contract", str(target), "--managed-contract", str(managed)]
            scenarios = (
                ("workspace", fabric_workspace_apply, "apply", [], "planned-unverified", "created-readback-unverified"),
                ("role", fabric_workspace_role_apply, "apply", ["--workspace-id", "workspace", "--identity-id", "identity"], "planned-unverified", "applied-readback-unverified"),
                ("snapshot-queue", snapshot_queue_plan, "queue", ["--source-pipeline-id", "7", "--source-pipeline-name", "snapshot", "--source-remote", "origin", "--agent-image", "windows-2022", "--python-version", "3.11.4"], "plan-unverified", "queued-unverified"),
            )
            for prefix, module, method, selected, plan_status, success in scenarios:
                with self.subTest(prefix=prefix):
                    report = {"status": plan_status, "scope": prefix, "deployment_authorized": False}
                    mode = "snapshot-queue" if prefix == "snapshot-queue" else prefix + "-apply"
                    with patch.object(module, "plan", return_value=report), redirect_stdout(StringIO()):
                        with patch.object(sys, "argv", ["lifecycle.py", prefix + "-plan", *common, *selected]):
                            self.assertEqual(lifecycle.main(), 0)
                            self.assertFalse(review.exists())
                        with patch.object(sys, "argv", ["lifecycle.py", prefix + "-save-plan", *common, *selected, "--output", str(review)]):
                            self.assertEqual(lifecycle.main(), 0)
                            self.assertEqual(json.loads(review.read_text(encoding="utf-8")), report)
                    command = ["lifecycle.py", mode, *common, *selected, "--reviewed", str(review)]
                    with patch.object(module, method, return_value={"status": success, "deployment_authorized": False}) as operation, redirect_stdout(StringIO()):
                        with patch.object(sys, "argv", command), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                            lifecycle.main()
                        operation.assert_not_called()
                        with patch.object(sys, "argv", [*command, "--confirm-external-write"]):
                            self.assertEqual(lifecycle.main(), 0)
                        self.assertTrue(operation.call_args.kwargs["confirmed"])
                    review.unlink()

    def test_modes_reject_unrelated_or_unconfirmed_inputs_before_reads(self):
        cases = (
            ["role-plan", "--repo", ".", "--contract", "missing", "--managed-contract", "missing", "--workspace-id", "workspace", "--identity-id", "identity", "--source-pipeline-id", "7"],
            ["snapshot-queue-plan", "--repo", ".", "--contract", "missing", "--managed-contract", "missing", "--source-pipeline-id", "7", "--source-pipeline-name", "snapshot", "--source-remote", "origin", "--agent-image", "windows-2022", "--python-version", "3.11.4", "--workspace-id", "workspace"],
            ["role-apply", "--repo", ".", "--contract", "missing", "--managed-contract", "missing", "--workspace-id", "workspace", "--identity-id", "identity", "--reviewed", "missing"],
        )
        for case in cases:
            with self.subTest(case=case), patch.object(sys, "argv", ["lifecycle.py", *case]), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                lifecycle.main()


if __name__ == "__main__":
    unittest.main()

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
from fabric_workspace_apply import _write, apply, plan
import fabric_workspace_apply as workspace_module


class WorkspaceApplyTests(unittest.TestCase):
    def setUp(self):
        self.contract, self.managed = valid(), valid_contract()
        self.contract["managed_items"] = [{key: item[key] for key in ("path", "type", "dependencies")} for item in self.managed["managed_items"]]
        self.capacity = self.contract["target"]["capacity_id"]
        self.workspace = "00000000-0000-4000-8000-000000000099"
        self.active = lambda _: {"status": "observed-active", "creation_authorized": False}
        self.empty = lambda: {"status": "complete", "scope": "tenant", "pages": [[]]}

    def make_plan(self, inventory=None, capacity=None):
        return plan(self.contract, self.managed, inventory_reader=inventory or self.empty, capacity_reader=capacity or self.active)

    def test_cli_requires_explicit_review_and_never_overwrites_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target, managed, output = root / "target.json", root / "managed.json", root / "review.json"
            target.write_text(json.dumps(self.contract), encoding="utf-8")
            managed.write_text(json.dumps(self.managed), encoding="utf-8")
            args = ["--contract", str(target), "--managed-contract", str(managed)]
            report = self.make_plan()
            with patch.object(workspace_module, "plan", return_value=report), redirect_stdout(StringIO()):
                with patch.object(sys, "argv", ["workspace.py", "plan", *args]):
                    self.assertEqual(workspace_module.main(), 0)
                    self.assertFalse(output.exists())
                with patch.object(sys, "argv", ["workspace.py", "save-plan", *args, "--output", str(output)]):
                    self.assertEqual(workspace_module.main(), 0)
                    self.assertEqual(json.loads(output.read_text(encoding="utf-8")), report)
                    with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                        workspace_module.main()
                with patch.object(sys, "argv", ["workspace.py", "apply", *args, "--reviewed", str(output)]), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    workspace_module.main()

    def test_plan_requires_complete_inventory_active_capacity_and_isolated_target(self):
        report = self.make_plan()
        self.assertEqual(report["action"], "create")
        self.assertFalse(report["external_writes"])
        self.assertFalse(report["deployment_authorized"])
        existing = lambda: {"status": "complete", "scope": "tenant", "pages": [[{"id": self.workspace, "displayName": "example", "type": "Workspace", "capacityId": self.capacity}]]}
        self.assertEqual(self.make_plan(existing)["action"], "reuse")
        wrong = lambda: {"status": "complete", "scope": "tenant", "pages": [[{"id": self.workspace, "displayName": "example", "type": "Workspace", "capacityId": "00000000-0000-4000-8000-000000000098"}]]}
        self.assertEqual(self.make_plan(wrong)["status"], "blocked")
        self.assertEqual(self.make_plan(capacity=lambda _: {"status": "inactive"})["status"], "blocked")
        self.assertEqual(self.make_plan(inventory=lambda: {"status": "complete", "scope": "accessible", "pages": [[]]})["status"], "blocked")
        changed = copy.deepcopy(self.contract)
        changed["managed_items"][1]["path"] = "unapproved"
        self.assertEqual(plan(changed, self.managed, inventory_reader=self.empty, capacity_reader=self.active)["status"], "blocked")
        target = copy.deepcopy(self.contract)
        target["target"]["class"] = "test"
        self.assertEqual(plan(target, self.managed, inventory_reader=self.empty, capacity_reader=self.active)["status"], "blocked")

    def test_create_revalidates_guard_and_readback_and_never_retries(self):
        reviewed = self.make_plan()
        calls = []
        writer = lambda value: calls.append(value) or self.workspace
        inputs = (self.contract, self.managed, reviewed)
        self.assertEqual(apply(*inputs, confirmed=False, planner=lambda *a: reviewed, writer=writer)["status"], "blocked")
        self.assertEqual(apply(*inputs, confirmed=True, planner=lambda *a: dict(reviewed, capacity_id="changed"), writer=writer)["status"], "blocked")
        self.assertEqual(apply(*inputs, confirmed=True, planner=lambda *a: reviewed, writer=writer, environment={})["status"], "blocked")
        self.assertEqual(calls, [])
        options = dict(confirmed=True, planner=lambda *a: reviewed, writer=writer, environment={reviewed["write_guard"]: "true"})
        result = apply(*inputs, workspace_reader=lambda *a: {"status": "existing", "workspace_id": self.workspace}, **options)
        self.assertEqual(result["status"], "created-readback-unverified")
        self.assertEqual(result["review_sha256"], workspace_module._hash(reviewed))
        self.assertFalse(result["deployment_authorized"])
        self.assertEqual(len(calls), 1)
        result = apply(*inputs, workspace_reader=lambda *a: {"status": "unknown"}, **options)
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["workspace_id"], self.workspace)
        self.assertEqual(len(calls), 2)
        def failed(_):
            raise ValueError("token-marker")
        result = apply(*inputs, confirmed=True, planner=lambda *a: reviewed, writer=failed, environment={reviewed["write_guard"]: "true"})
        self.assertEqual(result["status"], "unknown")
        self.assertNotIn("token-marker", json.dumps(result))

    def test_writer_posts_only_reviewed_workspace_name_and_capacity(self):
        reviewed = self.make_plan()
        body = {"id": self.workspace, "displayName": "example", "type": "Workspace"}
        class Response:
            status = 201
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size): return json.dumps(body).encode()
        class Opener:
            def open(self, request, timeout):
                self.request = request
                return Response()
        opener = Opener()
        with patch.dict("os.environ", {"FABRIC_WRITE_TOKEN": "token-marker"}), patch("fabric_workspace_apply.urllib.request.build_opener", return_value=opener):
            self.assertEqual(_write(reviewed), self.workspace)
        self.assertEqual(opener.request.get_method(), "POST")
        self.assertEqual(json.loads(opener.request.data), {"displayName": "example", "capacityId": self.capacity})
        self.assertNotIn("token-marker", opener.request.full_url)
        body["displayName"] = "other"
        with patch.dict("os.environ", {"FABRIC_WRITE_TOKEN": "token-marker"}), patch("fabric_workspace_apply.urllib.request.build_opener", return_value=opener), self.assertRaises(ValueError):
            _write(reviewed)


if __name__ == "__main__":
    unittest.main()

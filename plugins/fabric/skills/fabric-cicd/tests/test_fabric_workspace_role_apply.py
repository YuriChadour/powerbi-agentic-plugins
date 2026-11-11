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
from fabric_workspace_role_apply import _write, apply, plan
import fabric_workspace_role_apply as role_module


class WorkspaceRoleApplyTests(unittest.TestCase):
    def setUp(self):
        self.target, self.managed = valid(), valid_contract()
        self.target["managed_items"] = [{key: item[key] for key in ("path", "type", "dependencies")} for item in self.managed["managed_items"]]
        self.target["target"].pop("workspace_name")
        self.workspace = "00000000-0000-4000-8000-000000000099"
        self.target["target"]["workspace_id"] = self.workspace
        self.target["identities"][0]["principal_type"] = "ServicePrincipal"
        self.identity = self.target["identities"][0]["object_id"]
        self.workspace_reader = lambda *args: {"status": "existing", "workspace_id": self.workspace}

    def roles(self, status):
        return lambda *args: {"status": "observed", "direct_assignments": [{"identity_index": 1, "status": status}]}

    def make_plan(self, status):
        return plan(self.target, self.managed, self.workspace, self.identity, workspace_reader=self.workspace_reader, role_reader=self.roles(status))

    def test_cli_plan_is_read_only_and_saved_review_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target, managed, output = root / "target.json", root / "managed.json", root / "review.json"
            target.write_text(json.dumps(self.target), encoding="utf-8")
            managed.write_text(json.dumps(self.managed), encoding="utf-8")
            args = ["--contract", str(target), "--managed-contract", str(managed), "--workspace-id", self.workspace, "--identity-id", self.identity]
            report = self.make_plan("not-directly-assigned")
            with patch.object(role_module, "plan", return_value=report), redirect_stdout(StringIO()):
                with patch.object(sys, "argv", ["roles.py", "plan", *args]):
                    self.assertEqual(role_module.main(), 0)
                    self.assertFalse(output.exists())
                with patch.object(sys, "argv", ["roles.py", "save-plan", *args, "--output", str(output)]):
                    self.assertEqual(role_module.main(), 0)
                    self.assertEqual(json.loads(output.read_text(encoding="utf-8")), report)
                    with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                        role_module.main()
                with patch.object(sys, "argv", ["roles.py", "apply", *args, "--reviewed", str(output)]), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    role_module.main()

    def test_plan_is_scoped_and_rejects_mismatch_and_missing_principal_type(self):
        report = self.make_plan("not-directly-assigned")
        self.assertEqual(report["action"], "add-direct-assignment")
        self.assertFalse(report["external_writes"])
        self.assertFalse(report["effective_access_verified"])
        self.assertEqual(self.make_plan("matched")["action"], "unchanged")
        self.assertEqual(self.make_plan("mismatch")["status"], "blocked")
        changed = copy.deepcopy(self.target)
        del changed["identities"][0]["principal_type"]
        self.assertEqual(plan(changed, self.managed, self.workspace, self.identity, workspace_reader=self.workspace_reader, role_reader=self.roles("not-directly-assigned"))["status"], "blocked")
        self.assertEqual(plan(self.target, self.managed, self.managed["workspaces"]["dev"]["id"], self.identity, workspace_reader=self.workspace_reader, role_reader=self.roles("not-directly-assigned"))["status"], "blocked")

    def test_confirmation_guard_stale_plan_and_readback(self):
        reviewed, matched = self.make_plan("not-directly-assigned"), self.make_plan("matched")
        calls = []
        writer = lambda value: calls.append(value)
        inputs = (self.target, self.managed, self.workspace, self.identity, reviewed)
        self.assertEqual(apply(*inputs, confirmed=False, planner=lambda *a: reviewed, writer=writer)["status"], "blocked")
        self.assertEqual(apply(*inputs, confirmed=True, planner=lambda *a: matched, writer=writer)["status"], "blocked")
        self.assertEqual(apply(*inputs, confirmed=True, planner=lambda *a: reviewed, guard=lambda *a: {"status": "blocked"}, writer=writer)["status"], "blocked")
        self.assertEqual(calls, [])
        sequence = iter((reviewed, matched))
        result = apply(*inputs, confirmed=True, planner=lambda *a: next(sequence), guard=lambda *a: {"status": "guard-present-unverified"}, writer=writer)
        self.assertEqual(result["status"], "applied-readback-unverified")
        self.assertEqual(result["review_sha256"], role_module._hash(reviewed))
        self.assertFalse(result["deployment_authorized"])
        self.assertEqual(len(calls), 1)
        sequence = iter((reviewed, {"status": "unknown"}))
        self.assertEqual(apply(*inputs, confirmed=True, planner=lambda *a: next(sequence), guard=lambda *a: {"status": "guard-present-unverified"}, writer=writer)["status"], "unknown")

    def test_writer_sends_only_one_selected_role(self):
        reviewed = self.make_plan("not-directly-assigned")
        body = {"principal": {"id": self.identity, "type": "ServicePrincipal"}, "role": "Contributor"}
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
        with patch.dict("os.environ", {"FABRIC_WRITE_TOKEN": "token-marker"}), patch("fabric_workspace_role_apply.urllib.request.build_opener", return_value=opener):
            _write(reviewed)
        self.assertEqual(opener.request.get_method(), "POST")
        self.assertEqual(json.loads(opener.request.data), body)
        self.assertNotIn("token-marker", opener.request.full_url)
        body["role"] = "Admin"
        with patch.dict("os.environ", {"FABRIC_WRITE_TOKEN": "token-marker"}), patch("fabric_workspace_role_apply.urllib.request.build_opener", return_value=opener), self.assertRaises(ValueError):
            _write(reviewed)


if __name__ == "__main__":
    unittest.main()

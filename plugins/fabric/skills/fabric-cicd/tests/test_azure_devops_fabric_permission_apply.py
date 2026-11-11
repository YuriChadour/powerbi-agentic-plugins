import copy
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from test_managed_items import valid_contract
from test_target_contract import valid

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import azure_devops_fabric_permission_apply as module
from azure_devops_fabric_permission_apply import apply, plan


class FabricPermissionApplyTests(unittest.TestCase):
    def inputs(self):
        contract, managed = valid(), valid_contract()
        contract["target"].pop("workspace_name")
        contract["target"].update({"class": "test", "workspace_id": managed["workspaces"]["test"]["id"]})
        contract["deployment"].update(managed["protected_resources"]["test"])
        managed["dev_git"]["repository"] = {"provider": "AzureDevOps", "organization": "org", "project": "source", "repository": "repo"}
        requirement = {"resource_type": "environment", "resource_id": "12", "pipeline_id": 7, "pipeline_yaml": "cicd/fabric-test.yml"}
        return contract, managed, requirement

    def make_plan(self, contract, managed, requirement, access="not-authorized"):
        pipeline = lambda *args: {"status": "matched-unverified", "pipeline_id": requirement["pipeline_id"], "yaml_path": requirement["pipeline_yaml"], "repository_id": "00000000-0000-4000-8000-000000000010", "source_project_id": "00000000-0000-4000-8000-000000000011"}
        targets = lambda *args: {"status": "matched-unverified"}
        permission = lambda *args: {"status": "planned-unverified", "changes": [{**{key: requirement[key] for key in ("resource_type", "resource_id", "pipeline_id")}, "observed_access": access, "open_access": False, "action": "unchanged" if access == "authorized" else "authorize-selected-pipeline"}]}
        return plan(contract, managed, requirement, pipeline_reader=pipeline, target_reader=targets, permissions_planner=permission)

    def test_confirmed_fresh_plan_grants_only_selected_pipeline_and_checks_readback(self):
        contract, managed, requirement = self.inputs()
        before = self.make_plan(contract, managed, requirement)
        after = self.make_plan(contract, managed, requirement, "authorized")
        observations = iter((before, after))
        writes = []
        result = apply(contract, managed, requirement, before, confirmed=True, planner=lambda *_: next(observations), writer=lambda *args: writes.append(args))
        self.assertEqual(result["status"], "applied-readback-unverified")
        self.assertFalse(result["deployment_authorized"])
        self.assertEqual(writes, [("org", "project", {key: requirement[key] for key in ("resource_type", "resource_id", "pipeline_id")})])
        self.assertEqual(before["pipeline_name"], contract["deployment"]["pipeline"])
        self.assertEqual(before["resource_name"], contract["deployment"]["environment"])

    def test_no_confirmation_stale_plan_or_unsafe_target_never_writes(self):
        contract, managed, requirement = self.inputs()
        before = self.make_plan(contract, managed, requirement)
        writes = []
        writer = lambda *args: writes.append(args)
        self.assertEqual(apply(contract, managed, requirement, before, confirmed=False, writer=writer)["status"], "blocked")
        changed = copy.deepcopy(before)
        changed["observed_access"] = "authorized"
        self.assertEqual(apply(contract, managed, requirement, before, confirmed=True, planner=lambda *_: changed, writer=writer)["status"], "blocked")
        contract["target"]["workspace_id"] = managed["workspaces"]["dev"]["id"]
        blocked = plan(contract, managed, requirement, pipeline_reader=lambda *args: {"status": "matched-unverified", "pipeline_id": 7, "yaml_path": requirement["pipeline_yaml"], "repository_id": "00000000-0000-4000-8000-000000000010", "source_project_id": "00000000-0000-4000-8000-000000000011"}, target_reader=lambda *args: {"status": "unknown"})
        self.assertEqual(blocked["status"], "blocked")
        self.assertFalse(writes)

    def test_secret_like_input_stops_before_reading(self):
        contract, managed, requirement = self.inputs()
        contract["deployment"]["pipeline"] = "ghp_" + "a" * 24
        calls = []
        report = plan(contract, managed, requirement, pipeline_reader=lambda *args: calls.append(args))
        self.assertEqual(report["status"], "blocked")
        self.assertFalse(calls)
        self.assertNotIn(contract["deployment"]["pipeline"], str(report))

    def test_unapproved_or_powerbi_yaml_cannot_grant_fabric_access(self):
        contract, managed, requirement = self.inputs()
        mismatched = lambda *args: {"status": "matched-unverified", "pipeline_id": 7, "yaml_path": "cicd/powerbi.yml", "repository_id": "00000000-0000-4000-8000-000000000010", "source_project_id": "00000000-0000-4000-8000-000000000011"}
        self.assertEqual(plan(contract, managed, requirement, pipeline_reader=mismatched)["status"], "blocked")
        requirement["pipeline_yaml"] = "pbi/pipeline.yml"
        self.assertEqual(plan(contract, managed, requirement, pipeline_reader=mismatched)["status"], "blocked")

    def test_missing_readback_is_unknown_and_is_never_retried(self):
        contract, managed, requirement = self.inputs()
        before = self.make_plan(contract, managed, requirement)
        observations = iter((before, {"status": "unknown"}))
        writes = []
        result = apply(contract, managed, requirement, before, confirmed=True, planner=lambda *_: next(observations), writer=lambda *args: writes.append(args))
        self.assertEqual(result["status"], "unknown")
        self.assertTrue(result["external_write_attempted"])
        self.assertEqual(len(writes), 1)
        changed = self.make_plan(contract, managed, requirement, "authorized")
        changed["source_repository_id"] = "00000000-0000-4000-8000-000000000099"
        observations = iter((before, changed))
        result = apply(contract, managed, requirement, before, confirmed=True, planner=lambda *_: next(observations), writer=lambda *args: None)
        self.assertEqual(result["status"], "unknown")

    def test_already_authorized_is_idempotent_and_open_access_blocks(self):
        contract, managed, requirement = self.inputs()
        unchanged = self.make_plan(contract, managed, requirement, "authorized")
        writes = []
        self.assertEqual(apply(contract, managed, requirement, unchanged, confirmed=True, planner=lambda *_: unchanged, writer=lambda *args: writes.append(args))["status"], "unchanged")
        open_access = lambda *args: {"status": "blocked", "changes": []}
        result = plan(contract, managed, requirement, pipeline_reader=lambda *args: {"status": "matched-unverified", "pipeline_id": 7, "yaml_path": requirement["pipeline_yaml"], "repository_id": "00000000-0000-4000-8000-000000000010", "source_project_id": "00000000-0000-4000-8000-000000000011"}, target_reader=lambda *args: {"status": "matched-unverified"}, permissions_planner=open_access)
        self.assertEqual(result["status"], "blocked")
        self.assertFalse(writes)

    def test_patch_only_contains_selected_pipeline_and_never_opens_all_access(self):
        _, _, requirement = self.inputs()
        requests = []
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *_args): return None
            def read(self, _limit): return b"{}"
        class Opener:
            def open(self, request, timeout):
                requests.append(request)
                return Response()
        with patch.dict(os.environ, {"AZURE_DEVOPS_WRITE_TOKEN": "test-token"}), patch.object(module.urllib.request, "build_opener", return_value=Opener()):
            module._write("org", "project", requirement)
        request = requests[0]
        self.assertEqual(request.get_method(), "PATCH")
        self.assertEqual(json.loads(request.data), {"pipelines": [{"id": 7, "authorized": True}]})
        self.assertTrue(request.full_url.startswith("https://dev.azure.com/org/project/"))

    def test_cli_rejects_apply_without_explicit_confirmation(self):
        argv = ["tool", "apply", "--contract", "target.json", "--managed-contract", "managed.json", "--requirement", "permission.json", "--reviewed", "review.json"]
        with patch.object(sys, "argv", argv), patch.object(module, "apply") as execute, patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(SystemExit):
            module.main()
        execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()

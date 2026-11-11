import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_managed_items import valid_contract
from test_target_contract import valid

SCRIPTS = Path(__file__).parents[1] / "scripts"


def matching_managed():
    value = valid_contract()
    value["managed_items"] = [dict(value["managed_items"][1], path="example.Notebook", dependencies=[])]
    return value


sys.path.insert(0, str(SCRIPTS))
try:
    import azure_devops_permission_plan  # Make the lazy dependency available after removing the test path.
    spec = importlib.util.spec_from_file_location("lifecycle_assessment", SCRIPTS / "lifecycle.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
finally:
    sys.path.remove(str(SCRIPTS))


class LifecycleResolutionTests(unittest.TestCase):
    def test_permission_plan_reuses_the_explicit_read_without_writes(self):
        requirement = [{"resource_type": "environment", "resource_id": "12", "pipeline_id": 34}]
        calls = []
        def reader(org, project, selected):
            calls.append((org, project, selected))
            return {"status": "observed", "resources": [{"requirement_index": 1, "status": "observed", "explicit_pipeline_access": "not-authorized", "open_access": False}]}
        with tempfile.TemporaryDirectory() as temp:
            report = module.assess(Path(temp), valid(), matching_managed(), ado_permission_requirements=requirement, permissions_reader=reader)
        self.assertEqual(len(calls), 1)
        self.assertEqual(report["azure_devops_permission_plan"]["changes"][0]["action"], "authorize-selected-pipeline")
        self.assertFalse(report["azure_devops_permission_plan"]["external_writes"])
        self.assertFalse(report["release_readiness"]["deployment_authorized"])

    def test_pipeline_identity_is_bound_to_permission_diff(self):
        requirement = [{"resource_type": "environment", "resource_id": "12", "pipeline_id": 34}]
        managed = matching_managed()
        managed["dev_git"]["repository"] = {"provider": "AzureDevOps", "organization": "org", "project": "source", "repository": "repo"}
        calls = []
        def pipeline(org, project, identifier, name, repository):
            calls.append((identifier, name, repository))
            return {"status": "matched-unverified", "deployment_authorized": False}
        def permissions(org, project, selected):
            return {"status": "observed", "resources": [{"requirement_index": 1, "status": "observed", "explicit_pipeline_access": "not-authorized", "open_access": False}]}
        with tempfile.TemporaryDirectory() as temp:
            report = module.assess(Path(temp), valid(), managed, ado_permission_requirements=requirement, permissions_reader=permissions, ado_pipeline_id=34, pipeline_reader=pipeline)
            self.assertTrue(report["azure_devops_permission_plan"]["pipeline_identity_match"])
            self.assertEqual(calls[0][1], valid()["deployment"]["pipeline"])
            report = module.assess(Path(temp), valid(), managed, ado_permission_requirements=requirement, permissions_reader=permissions, ado_pipeline_id=35, pipeline_reader=pipeline)
            self.assertEqual(report["azure_devops_permission_plan"]["status"], "blocked")
            self.assertFalse(report["azure_devops_permission_plan"]["pipeline_identity_match"])
            target_reader = lambda *_args: {"status": "matched-unverified", "deployment_authorized": False}
            report = module.assess(Path(temp), valid(), managed, ado_permission_requirements=requirement, permissions_reader=permissions, ado_pipeline_id=34, pipeline_reader=pipeline, inspect_permission_targets=True, permission_target_reader=target_reader)
            self.assertTrue(report["azure_devops_permission_plan"]["contract_resource_match"])
            self.assertFalse(report["release_readiness"]["deployment_authorized"])
            target_reader = lambda *_args: {"status": "unknown"}
            report = module.assess(Path(temp), valid(), managed, ado_permission_requirements=requirement, permissions_reader=permissions, ado_pipeline_id=34, pipeline_reader=pipeline, inspect_permission_targets=True, permission_target_reader=target_reader)
            self.assertEqual(report["azure_devops_permission_plan"]["status"], "blocked")

    def test_branch_access_uses_only_resolved_source_identity(self):
        managed = matching_managed()
        managed["dev_git"]["repository"] = {"provider": "AzureDevOps", "organization": "org", "project": "source", "repository": "repo"}
        project_id = "00000000-0000-4000-8000-000000000010"
        repository_id = "00000000-0000-4000-8000-000000000011"
        pipeline = lambda *_args: {"status": "matched-unverified", "pipeline_id": 34, "source_project_id": project_id, "repository_id": repository_id}
        calls = []
        def branch(*args):
            calls.append(args)
            return {"status": "observed-unverified", "group_membership_verified": False, "direct_push_authorized": False}
        with tempfile.TemporaryDirectory() as temp:
            report = module.assess(Path(temp), valid(), managed, ado_pipeline_id=34, pipeline_reader=pipeline, ado_branch_descriptor="identity", branch_access_reader=branch)
        self.assertEqual(calls, [("org", project_id, repository_id, "DEV", "identity")])
        self.assertFalse(report["azure_devops_branch_access_assessment"]["direct_push_authorized"])
        self.assertIn("dev_branch_effective_permissions", report["release_readiness"]["unverified_requirements"])
    def test_protected_identity_and_keyvault_are_explicit_and_never_authorize(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "resolve_id") as lookup:
            contract = valid()
            contract["target"].pop("workspace_name")
            contract["target"].update({"class": "test", "workspace_id": "00000000-0000-4000-8000-000000000002"})
            contract["deployment"].update({"environment": "test", "identity_reference": "test-connection", "write_guard": "ALLOW_FABRIC_TEST_WRITE", "tenant_id": "00000000-0000-4000-8000-000000000010", "client_id": "00000000-0000-4000-8000-000000000011", "key_vault": {"name": "example-vault", "secret_name": "example-secret"}})
            lookup.return_value = {"status": "existing", "workspace_id": contract["target"]["workspace_id"]}
            calls = []
            def protected(target, managed, workspace):
                calls.append("identity")
                return {"status": "authenticated-read-unverified", "target_write_authorized": False}
            def vault(target, managed, workspace, name, secret_name):
                calls.append("vault")
                return {"status": "retrievable-unverified", "secret_value_returned": False, "deployment_authorized": False}
            report = module.assess(Path(temp), contract, matching_managed(), True, inspect_protected=True, protected_reader=protected, inspect_keyvault=True, keyvault_reader=vault)
            self.assertEqual(calls, ["identity", "vault"])
            self.assertFalse(report["protected_identity_assessment"]["target_write_authorized"])
            self.assertFalse(report["key_vault_assessment"]["deployment_authorized"])
            self.assertFalse(report["release_readiness"]["deployment_authorized"])
            self.assertEqual(module.assess(Path(temp), contract, matching_managed(), inspect_protected=True)["status"], "blocked")
            requirement = [{"kind": "variable_group", "name": "vars", "vault_name": "example-vault", "secret_name": "example-secret", "service_endpoint_id": "00000000-0000-4000-8000-000000000012"}]
            def resources(org, project, selected):
                return {"status": "observed", "resources": [{"requirement_index": 1, "kind": "variable_group", "status": "observed", "key_vault_binding_status": "matched-unverified"}]}
            report = module.assess(Path(temp), contract, matching_managed(), ado_requirements=requirement, resource_reader=resources)
            self.assertTrue(report["azure_devops_resource_assessment"]["resources"][0]["key_vault_contract_match"])
            requirement[0]["vault_name"] = "different-vault"
            report = module.assess(Path(temp), contract, matching_managed(), ado_requirements=requirement, resource_reader=resources)
            self.assertFalse(report["azure_devops_resource_assessment"]["resources"][0]["key_vault_contract_match"])
            self.assertIn("azure_devops_key_vault_binding_match", report["release_readiness"]["unverified_requirements"])

    def test_readiness_never_authorizes_deployment_from_observations(self):
        result = module.readiness({})
        self.assertEqual(result["status"], "unverified")
        self.assertFalse(result["deployment_authorized"])
        self.assertIn("deployment_runner", result["unverified_requirements"])
        result = module.readiness({"azure_devops_environment_assessment": {"status": "observed", "environments": [{"status": "not-observed"}]}})
        self.assertIn("azure_devops_environment_matches", result["unverified_requirements"])
        result = module.readiness({"azure_devops_resource_assessment": {"status": "observed", "resources": [{"status": "observed", "identity_status": "mismatch"}]}})
        self.assertIn("azure_devops_service_identity_matches", result["unverified_requirements"])
        result = module.readiness({"target_assessment": {"target_class": "test"}, "key_vault_required": True})
        self.assertIn("protected_identity_read", result["unverified_requirements"])
        self.assertIn("key_vault_read", result["unverified_requirements"])
        result = module.readiness({"key_vault_required": True, "azure_devops_resource_assessment": {"status": "observed", "resources": [{"kind": "variable_group", "status": "observed", "key_vault_binding_status": "mismatch"}]}})
        self.assertIn("azure_devops_key_vault_binding_match", result["unverified_requirements"])
        rehearsal = module.readiness({"target_assessment": {"target_class": "rehearsal"}, "key_vault_required": False})
        self.assertNotIn("protected_identity_read", rehearsal["unverified_requirements"])
        self.assertNotIn("key_vault_read", rehearsal["unverified_requirements"])
        result = module.readiness({"azure_devops_permission_assessment": {"status": "observed", "resources": [{"status": "observed", "explicit_pipeline_access": "authorized", "open_access": True}]}})
        self.assertIn("azure_devops_pipeline_permission_matches", result["unverified_requirements"])
        result = module.readiness({"azure_devops_build_assessment": {"status": "matched-unverified", "source_repository_match": "unknown"}})
        self.assertIn("producer_build_source_match", result["unverified_requirements"])

    def test_roles_require_existing_target_and_are_reported_separately(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "resolve_id") as lookup:
            contract = valid()
            contract["target"].pop("workspace_name")
            contract["target"]["workspace_id"] = "00000000-0000-4000-8000-000000000099"
            lookup.return_value = {"status": "existing", "workspace_id": contract["target"]["workspace_id"]}
            calls = []
            def reader(identifier, supplied):
                calls.append(identifier)
                return {"status": "observed", "direct_assignments": [], "effective_access_verified": False}
            report = module.assess(Path(temp), contract, matching_managed(), True, True, reader)
            self.assertEqual(report["direct_role_assessment"]["status"], "observed")
            self.assertFalse(report["direct_role_assessment"]["effective_access_verified"])
            self.assertEqual(calls, [contract["target"]["workspace_id"]])
            self.assertEqual(module.assess(Path(temp), contract, matching_managed(), False, True, reader)["status"], "blocked")
            lakehouse_id = "00000000-0000-4000-8000-000000000098"
            lakehouse_calls = []
            def lakehouse_reader(workspace, identifier, supplied):
                lakehouse_calls.append((workspace, identifier))
                return {"status": "observed-ready", "deployment_authorized": False}
            report = module.assess(Path(temp), contract, matching_managed(), True, lakehouse_id=lakehouse_id, lakehouse_reader=lakehouse_reader)
            self.assertEqual(report["lakehouse_assessment"]["status"], "observed-ready")
            self.assertFalse(report["lakehouse_assessment"]["deployment_authorized"])
            self.assertEqual(lakehouse_calls, [(contract["target"]["workspace_id"], lakehouse_id)])
            inventory_calls = []
            def item_reader(workspace, mapping):
                inventory_calls.append(workspace)
                return {"status": "observed", "managed_items": [], "absence_proven": False}
            report = module.assess(Path(temp), contract, matching_managed(), True, inspect_items=True, item_reader=item_reader)
            self.assertFalse(report["managed_item_assessment"]["absence_proven"])
            self.assertEqual(inventory_calls, [contract["target"]["workspace_id"]])

    def test_tenant_absence_makes_only_a_proposal(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "tenant_inventory") as inventory:
            root = Path(temp)
            inventory.return_value = {"status": "complete", "pages": [[]], "scope": "tenant"}
            result = module.assess(root, valid(), matching_managed(), inspect_target=True)
            self.assertEqual(result["target_resolution"]["status"], "proposed-create")
            self.assertEqual(result["target_alias_check"], "unverified")
            self.assertEqual(list(root.iterdir()), [])

    def test_unavailable_inventory_and_name_alias_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "tenant_inventory") as inventory:
            root = Path(temp)
            inventory.return_value = {"status": "unknown"}
            result = module.assess(root, valid(), matching_managed(), inspect_target=True)
            self.assertEqual(result["target_resolution"]["status"], "unknown")
            inventory.return_value = {"status": "complete", "pages": [[{"id": "00000000-0000-4000-8000-000000000003", "displayName": "example", "type": "Workspace", "capacityId": "00000000-0000-4000-8000-000000000001"}]], "scope": "tenant"}
            self.assertEqual(module.assess(root, valid(), matching_managed(), inspect_target=True)["status"], "blocked")

    def test_live_lookup_requires_mapping(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "tenant_inventory") as inventory:
            self.assertEqual(module.assess(Path(temp), valid(), inspect_target=True)["status"], "blocked")
            inventory.assert_not_called()

    def test_unaligned_scope_stops_before_any_lookup(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "tenant_inventory") as inventory:
            result = module.assess(Path(temp), valid(), valid_contract(), inspect_target=True)
            self.assertEqual(result["status"], "blocked")
            self.assertIn("scope", result["errors"][0])
            inventory.assert_not_called()

    def test_local_source_check_requires_mapping_and_is_separate(self):
        with tempfile.TemporaryDirectory() as temp:
            calls = []
            def source_reader(repo, contract, managed):
                calls.append(repo)
                return {"status": "observed", "repository_identity_verified": False, "release_authorized": False}
            self.assertEqual(module.assess(Path(temp), valid(), inspect_source=True, source_reader=source_reader)["status"], "blocked")
            report = module.assess(Path(temp), valid(), matching_managed(), inspect_source=True, source_reader=source_reader)
            self.assertEqual(report["source_revision_validation"]["status"], "observed")
            self.assertFalse(report["source_revision_validation"]["release_authorized"])
            self.assertEqual(len(calls), 1)
            def repository_reader(repo, contract, managed, remote):
                return {"status": "matched-unverified", "release_authorized": False}
            report = module.assess(Path(temp), valid(), matching_managed(), source_remote="origin", repository_reader=repository_reader)
            self.assertEqual(report["source_repository_linkage"]["status"], "matched-unverified")
            self.assertFalse(report["source_repository_linkage"]["release_authorized"])

    def test_dev_git_observation_never_claims_historical_sync_direction(self):
        with tempfile.TemporaryDirectory() as temp:
            calls = []
            def reader(identifier):
                calls.append(identifier)
                return {"status": "observed"}
            def validator(managed, observed, repo):
                return []
            report = module.assess(Path(temp), valid(), matching_managed(), inspect_git=True, git_reader=reader, git_validator=validator)
            self.assertEqual(report["dev_git_assessment"]["status"], "observed")
            self.assertEqual(report["dev_git_assessment"]["initial_sync_direction"], "recorded-unverified")
            self.assertEqual(report["git_metadata_status"]["fabric_connection"], "observed")
            self.assertEqual(len(calls), 1)
            report = module.assess(Path(temp), valid(), matching_managed(), inspect_git=True, git_reader=reader, git_validator=lambda *_: ["mismatch"])
            self.assertEqual(report["dev_git_assessment"]["status"], "unknown")

    def test_azure_devops_lookup_is_explicit_and_never_proves_absence(self):
        with tempfile.TemporaryDirectory() as temp:
            calls = []
            def reader(org, project, names):
                calls.append((org, project, names))
                return {"status": "observed", "environments": [], "absence_proven": False}
            result = module.assess(Path(temp), valid(), matching_managed(), inspect_ado=True, ado_reader=reader)
            self.assertFalse(result["azure_devops_environment_assessment"]["absence_proven"])
            self.assertEqual(calls, [("org", "project", ["test", "prod"])])
            self.assertEqual(module.assess(Path(temp), valid(), inspect_ado=True, ado_reader=reader)["status"], "blocked")

    def test_explicit_azure_devops_resources_are_separate_from_environments(self):
        with tempfile.TemporaryDirectory() as temp:
            requirements = [{"kind": "service_connection", "name": "test-connection"}]
            calls = []
            def reader(org, project, selected):
                calls.append((org, project, selected))
                return {"status": "observed", "resources": [], "permissions_and_checks_verified": False}
            report = module.assess(Path(temp), valid(), matching_managed(), ado_requirements=requirements, resource_reader=reader)
            self.assertFalse(report["azure_devops_resource_assessment"]["permissions_and_checks_verified"])
            self.assertEqual(report["azure_devops_environment_assessment"]["status"], "not-inspected")
            self.assertEqual(calls[0][2], requirements)
            checks = [{"resource_type": "environment", "resource_id": "12", "check_types": ["Approval"]}]
            def checks_reader(org, project, selected):
                return {"status": "observed", "resources": [], "settings_and_permissions_verified": False, "deployment_authorized": False}
            report = module.assess(Path(temp), valid(), matching_managed(), ado_check_requirements=checks, checks_reader=checks_reader)
            self.assertFalse(report["azure_devops_check_assessment"]["deployment_authorized"])
            permissions = [{"resource_type": "variablegroup", "resource_id": "12", "pipeline_id": 7}]
            def permissions_reader(org, project, selected):
                self.assertEqual(selected, permissions)
                return {"status": "observed", "deployment_authorized": False}
            report = module.assess(Path(temp), valid(), matching_managed(), ado_permission_requirements=permissions, permissions_reader=permissions_reader)
            self.assertFalse(report["azure_devops_permission_assessment"]["deployment_authorized"])
            source = valid()["source"]
            build = {"build_id": 14, "definition_id": 6, "repository_id": "00000000-0000-4000-8000-000000000001", "branch": "refs/heads/" + source["branch"], "revision": source["revision"].lower()}
            def build_reader(org, project, selected, *, source_repository):
                self.assertEqual(selected, build)
                self.assertEqual(source_repository["provider"], "AzureDevOps")
                return {"status": "matched-unverified", "artifact_provenance_verified": False}
            azure_managed = matching_managed()
            azure_managed["dev_git"]["repository"] = {"provider": "AzureDevOps", "organization": "org", "project": "project", "repository": "repo"}
            report = module.assess(Path(temp), valid(), azure_managed, ado_build_requirement=build, build_reader=build_reader)
            self.assertFalse(report["azure_devops_build_assessment"]["artifact_provenance_verified"])
            wrong = {**build, "revision": "f" * 40}
            self.assertEqual(module.assess(Path(temp), valid(), azure_managed, ado_build_requirement=wrong, build_reader=build_reader)["status"], "blocked")
            self.assertEqual(module.assess(Path(temp), valid(), matching_managed(), ado_build_requirement=build, build_reader=build_reader)["status"], "blocked")
            policy = {"repository_id": "00000000-0000-4000-8000-000000000001", "ref_name": "refs/heads/DEV", "build_definition_id": 5, "path_filters": ["/fabric/*"]}
            def policy_reader(org, project, selected):
                return {"status": "matched-unverified", "permissions_verified": False}
            report = module.assess(Path(temp), valid(), matching_managed(), ado_policy_requirement=policy, policy_reader=policy_reader)
            self.assertFalse(report["azure_repos_policy_assessment"]["permissions_verified"])


if __name__ == "__main__":
    unittest.main()

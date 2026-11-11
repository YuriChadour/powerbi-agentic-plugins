"""Lifecycle assessment and reviewed local starters; deployment is not implemented."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from strict_json import loads as strict_loads
from discover import discover
from target_plan import plan as target_plan
from target_guard import validate_target
from validate_managed_items import validate as validate_managed
from workspace_resolution import resolve_id, resolve_name, tenant_inventory


def readiness(report: dict) -> dict:
    """Summarize unverified gates; never authorize a release from local facts."""
    missing = []
    for field, expected, label in (
        ("source_revision_validation", "observed", "selected_source_revision"),
        ("source_repository_linkage", "matched-unverified", "repository_identity"),
        ("dev_git_assessment", "observed", "dev_git_connection"),
        ("target_resolution", "existing", "target_resolution"),
        ("lakehouse_assessment", "observed-ready", "lakehouse_and_endpoint"),
        ("direct_role_assessment", "observed", "direct_roles"),
        ("managed_item_assessment", "observed", "managed_inventory"),
        ("azure_devops_environment_assessment", "observed", "azure_devops_environments"),
        ("azure_devops_resource_assessment", "observed", "azure_devops_resources"),
        ("azure_devops_check_assessment", "observed", "azure_devops_checks"),
        ("azure_repos_policy_assessment", "matched-unverified", "azure_repos_policy"),
    ):
        if report.get(field, {}).get("status") != expected:
            missing.append(label)
    if report.get("target_assessment", {}).get("target_class") in ("test", "prod") and report.get("protected_identity_assessment", {}).get("status") != "authenticated-read-unverified":
        missing.append("protected_identity_read")
    if report.get("key_vault_required") is True and report.get("key_vault_assessment", {}).get("status") != "retrievable-unverified":
        missing.append("key_vault_read")
    roles = report.get("direct_role_assessment", {})
    if roles.get("status") == "observed" and (not roles.get("direct_assignments") or any(item.get("status") != "matched" for item in roles["direct_assignments"])):
        missing.append("direct_role_matches")
    items = report.get("managed_item_assessment", {})
    if items.get("status") == "observed" and (not items.get("managed_items") or any(item.get("status") != "matched" for item in items["managed_items"])):
        missing.append("managed_item_matches")
    environments = report.get("azure_devops_environment_assessment", {})
    if environments.get("status") == "observed" and (not environments.get("environments") or any(item.get("status") != "observed" for item in environments["environments"])):
        missing.append("azure_devops_environment_matches")
    resources = report.get("azure_devops_resource_assessment", {})
    if resources.get("status") == "observed" and (not resources.get("resources") or any(item.get("status") != "observed" or item.get("service_connection_ready", True) is not True for item in resources["resources"])):
        missing.append("azure_devops_resource_matches")
    if resources.get("status") == "observed" and any((item.get("kind") == "service_connection" or "identity_status" in item) and item.get("identity_status") != "matched-unverified" for item in resources.get("resources", [])):
        missing.append("azure_devops_service_identity_matches")
    if resources.get("status") == "observed" and report.get("key_vault_required") is True and not any(item.get("kind") == "variable_group" and item.get("key_vault_binding_status") == "matched-unverified" and item.get("key_vault_contract_match") is True for item in resources.get("resources", [])):
        missing.append("azure_devops_key_vault_binding_match")
    checks = report.get("azure_devops_check_assessment", {})
    if checks.get("status") == "observed" and (not checks.get("resources") or any(item.get("status") != "observed" or not item.get("checks") or any(check.get("status") != "observed-enabled" for check in item["checks"]) for item in checks["resources"])):
        missing.append("azure_devops_check_matches")
    permissions = report.get("azure_devops_permission_assessment", {})
    if permissions.get("status") in ("observed", "observed-partial") and (not permissions.get("resources") or any(item.get("status") != "observed" or item.get("explicit_pipeline_access") != "authorized" or item.get("open_access") is not False for item in permissions["resources"])):
        missing.append("azure_devops_pipeline_permission_matches")
    producer = report.get("azure_devops_build_assessment", {})
    if producer.get("status") not in (None, "not-inspected", "matched-unverified") or (producer.get("status") == "matched-unverified" and producer.get("source_repository_match") != "matched-unverified"):
        missing.append("producer_build_source_match")
    if report.get("azure_devops_pipeline_assessment", {}).get("status") != "matched-unverified":
        missing.append("azure_devops_pipeline_identity")
    if report.get("azure_devops_branch_access_assessment", {}).get("group_membership_verified") is not True:
        missing.append("dev_branch_effective_permissions")
    if report.get("target_assessment", {}).get("workspace_creation_requires_resolution") and report.get("capacity_assessment", {}).get("status") != "observed-active":
        missing.append("selected_capacity_read")
    missing.extend(("historical_initial_sync", "item_bindings_and_connections", "protected_resource_permissions", "authenticated_promotion_evidence", "deployment_runner"))
    return {"status": "unverified", "unverified_requirements": missing, "deployment_authorized": False}


def assess(repo: Path, contract: object, managed: object = None, inspect_target: bool = False, inspect_roles: bool = False, role_reader=None, lakehouse_id=None, lakehouse_reader=None, inspect_items=False, item_reader=None, inspect_source=False, source_reader=None, inspect_git=False, git_reader=None, git_validator=None, inspect_ado=False, ado_reader=None, ado_requirements=None, resource_reader=None, ado_check_requirements=None, checks_reader=None, ado_policy_requirement=None, policy_reader=None, source_remote=None, repository_reader=None, ado_permission_requirements=None, permissions_reader=None, ado_build_requirement=None, build_reader=None, inspect_protected=False, protected_reader=None, inspect_keyvault=False, keyvault_reader=None, ado_pipeline_id=None, pipeline_reader=None, inspect_permission_targets=False, permission_target_reader=None, ado_branch_descriptor=None, branch_access_reader=None, inspect_capacity=False, capacity_reader=None, item_links=None, item_artifact=None, item_digest=None) -> dict:
    if (item_links is None and (item_artifact is not None or item_digest is not None)) or (item_links is not None and (not isinstance(item_links, list) or not item_links or not inspect_target or not inspect_items or managed is None or not isinstance(item_artifact, bytes) or not isinstance(item_digest, str))):
        return {"version": 1, "status": "blocked", "errors": ["Item links require explicit target, inventory, managed mapping, snapshot and digest"]}
    if (inspect_roles or lakehouse_id or inspect_items or inspect_protected or inspect_keyvault) and not inspect_target:
        return {"version": 1, "status": "blocked", "errors": ["Target resolution is required before reading target resources"]}
    target = target_plan(contract)
    if target["status"] == "invalid":
        return {"version": 1, "status": "invalid", "errors": target["errors"]}
    alias_status = "unverified"
    if managed is not None:
        errors = validate_managed(managed)
        if errors:
            return {"version": 1, "status": "invalid", "errors": errors}
        normalize = lambda value: value.replace("\\", "/").strip("/")
        if normalize(contract["source"]["source_root"]) != normalize(managed["source_root"]) or contract["source"]["branch"] != managed["dev_git"]["branch"]:
            return {"version": 1, "status": "blocked", "errors": ["Target source root or DEV branch differs from the managed contract"]}
        declared = {normalize(item["path"]): item for item in managed["managed_items"]}
        selected = {normalize(item["path"]): item for item in contract["managed_items"]}
        if len(declared) != len(managed["managed_items"]) or len(selected) != len(contract["managed_items"]) or len({path.casefold() for path in declared}) != len(declared) or len({path.casefold() for path in selected}) != len(selected):
            return {"version": 1, "status": "blocked", "errors": ["Managed item paths are ambiguous"]}
        for path, item in selected.items():
            source_item = declared.get(path)
            if source_item is None or source_item["type"] != item["type"] or {normalize(dep) for dep in source_item["dependencies"]} != {normalize(dep) for dep in item["dependencies"]}:
                return {"version": 1, "status": "blocked", "errors": ["Target managed scope or dependencies differ from the managed contract"]}
        target_id = contract["target"].get("workspace_id")
        if target_id:
            ids = {name: entry["id"] for name, entry in managed["workspaces"].items()}
            errors = validate_target(contract["target"]["class"], target_id, ids)
            if errors:
                return {"version": 1, "status": "blocked", "errors": errors}
            alias_status = "isolated" if contract["target"]["class"] == "rehearsal" else "matches-selected-scope"
    capacity_assessment = {"status": "not-inspected"}
    if inspect_capacity:
        if capacity_reader is None:
            from capacity_readiness import inspect as capacity_reader
        try:
            capacity_assessment = capacity_reader(contract["target"].get("capacity_id"))
            if not isinstance(capacity_assessment, dict):
                raise ValueError
        except Exception:
            capacity_assessment = {"status": "unknown", "creation_authorized": False}
    target_resolution = {"status": "not-inspected"}
    if inspect_target:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed workspace mapping is required before inspecting the target"]}
        selected = contract["target"]
        if selected.get("workspace_id"):
            target_resolution = resolve_id(selected["workspace_id"], selected.get("capacity_id"))
        else:
            inventory = tenant_inventory()
            if inventory["status"] != "complete":
                target_resolution = {"status": "unknown", "reason": "Tenant-wide workspace discovery is unavailable"}
            else:
                target_resolution = resolve_name(inventory["pages"], selected["workspace_name"], complete=True, scope="tenant", capacity_id=selected.get("capacity_id"))
        if target_resolution["status"] == "existing":
            ids = {name: entry["id"] for name, entry in managed["workspaces"].items()}
            errors = validate_target(selected["class"], target_resolution["workspace_id"], ids)
            if errors:
                return {"version": 1, "status": "blocked", "errors": errors}
            alias_status = "isolated" if selected["class"] == "rehearsal" else "matches-selected-scope"
        elif target_resolution["status"] == "absent" and selected["class"] == "rehearsal":
            target_resolution = {"status": "proposed-create", "reason": "Workspace ID remains pending approval and creation"}
        elif target_resolution["status"] in ("ambiguous", "incompatible", "invalid", "absent"):
            return {"version": 1, "status": "blocked", "errors": ["Target is ambiguous, incompatible or does not match the configured environment"]}
    role_assessment = {"status": "not-inspected"}
    if inspect_roles and target_resolution["status"] == "existing":
        if role_reader is None:
            from workspace_roles import inspect as role_reader
        role_assessment = role_reader(target_resolution["workspace_id"], contract)
    elif inspect_roles:
        role_assessment = {"status": "unknown", "reason": "Resolved existing target is required before reading roles"}
    lakehouse_assessment = {"status": "not-inspected"}
    if lakehouse_id and target_resolution["status"] == "existing":
        if lakehouse_reader is None:
            from lakehouse_readiness import inspect as lakehouse_reader
        lakehouse_assessment = lakehouse_reader(target_resolution["workspace_id"], lakehouse_id, contract)
    elif lakehouse_id:
        lakehouse_assessment = {"status": "unknown", "reason": "Resolved existing target is required before reading Lakehouse state"}
    item_assessment = {"status": "not-inspected"}
    if inspect_items and target_resolution["status"] == "existing":
        if item_reader is None:
            from managed_inventory import inspect as item_reader
        selected_paths = {item["path"].replace("\\", "/").strip("/") for item in contract["managed_items"]}
        selected_manifest = dict(managed, managed_items=[item for item in managed["managed_items"] if item["path"].replace("\\", "/").strip("/") in selected_paths])
        if item_links is None:
            item_assessment = item_reader(target_resolution["workspace_id"], selected_manifest)
        else:
            item_assessment = item_reader(target_resolution["workspace_id"], managed, target=contract, links=item_links, artifact=item_artifact, digest=item_digest)
    elif inspect_items:
        item_assessment = {"status": "unknown", "reason": "Resolved existing target is required before reading item inventory"}
    protected_identity = {"status": "not-inspected"}
    key_vault = {"status": "not-inspected"}
    if inspect_protected or inspect_keyvault:
        if target_resolution["status"] != "existing":
            protected_identity = {"status": "unknown", "reason": "Resolved existing target is required"} if inspect_protected else protected_identity
            key_vault = {"status": "unknown", "reason": "Resolved existing target is required"} if inspect_keyvault else key_vault
        else:
            if inspect_protected:
                if protected_reader is None:
                    from protected_identity import inspect as protected_reader
                try:
                    protected_identity = protected_reader(contract, managed, target_resolution["workspace_id"])
                except Exception:
                    protected_identity = {"status": "unknown", "reason": "Protected identity inspection failed"}
            if inspect_keyvault:
                vault = contract["deployment"].get("key_vault")
                if not isinstance(vault, dict):
                    key_vault = {"status": "unknown", "reason": "Approved Key Vault reference is required"}
                else:
                    if keyvault_reader is None:
                        from key_vault_preflight import inspect as keyvault_reader
                    try:
                        key_vault = keyvault_reader(contract, managed, target_resolution["workspace_id"], vault["name"], vault["secret_name"])
                    except Exception:
                        key_vault = {"status": "unknown", "reason": "Key Vault inspection failed"}
    source_assessment = {"status": "not-inspected"}
    if inspect_source:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed contract is required before checking the source revision"]}
        if source_reader is None:
            from source_revision import inspect as source_reader
        source_assessment = source_reader(repo, contract, managed)
    repository_assessment = {"status": "not-inspected"}
    if source_remote is not None:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed contract is required before checking the Git remote"]}
        if repository_reader is None:
            from source_repository import inspect as repository_reader
        repository_assessment = repository_reader(repo, contract, managed, source_remote)
    git_assessment = {"status": "not-inspected", "initial_sync_direction": "recorded-unverified"}
    if inspect_git:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed contract is required before checking DEV Git integration"]}
        if git_reader is None:
            from discover import get_fabric_git_connection as git_reader
        if git_validator is None:
            from validate_managed_items import validate_live_baseline as git_validator
        try:
            observed = git_reader(managed["dev_git"]["workspace_id"])
            problems = git_validator(managed, observed, repo)
            git_assessment = {"status": "observed" if not problems else "unknown", "initial_sync_direction": "recorded-unverified"}
        except (OSError, ValueError, TypeError):
            git_assessment = {"status": "unknown", "initial_sync_direction": "recorded-unverified"}
    ado_assessment = {"status": "not-inspected"}
    if inspect_ado:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed contract is required before inspecting Azure DevOps environments"]}
        if ado_reader is None:
            from azure_devops_environments import inspect as ado_reader
        try:
            deployment = contract["deployment"]
            names = [managed["protected_resources"][name]["environment"] for name in ("test", "prod")]
            ado_assessment = ado_reader(deployment["organization"], deployment["project"], names)
        except (OSError, ValueError, TypeError):
            ado_assessment = {"status": "unknown"}
    ado_resources = {"status": "not-inspected"}
    if ado_requirements is not None:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed contract is required before inspecting Azure DevOps resources"]}
        if resource_reader is None:
            from azure_devops_resources import inspect as resource_reader
        try:
            deployment = contract["deployment"]
            ado_resources = resource_reader(deployment["organization"], deployment["project"], ado_requirements)
            vault = deployment.get("key_vault")
            if isinstance(vault, dict) and isinstance(ado_requirements, list) and isinstance(ado_resources, dict) and isinstance(ado_resources.get("resources"), list):
                for result in ado_resources["resources"]:
                    if not isinstance(result, dict) or result.get("kind") != "variable_group" or type(result.get("requirement_index")) is not int:
                        continue
                    index = result["requirement_index"] - 1
                    if 0 <= index < len(ado_requirements) and isinstance(ado_requirements[index], dict):
                        requirement = ado_requirements[index]
                        required_vault = requirement.get("vault_name")
                        required_secret = requirement.get("secret_name")
                        result["key_vault_contract_match"] = isinstance(required_vault, str) and isinstance(required_secret, str) and required_vault.casefold() == vault["name"].casefold() and required_secret.casefold() == vault["secret_name"].casefold()
        except (OSError, ValueError, TypeError):
            ado_resources = {"status": "unknown"}
    ado_checks = {"status": "not-inspected"}
    if ado_check_requirements is not None:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed contract is required before inspecting Azure DevOps checks"]}
        if checks_reader is None:
            from azure_devops_checks import inspect as checks_reader
        try:
            deployment = contract["deployment"]
            ado_checks = checks_reader(deployment["organization"], deployment["project"], ado_check_requirements)
        except (OSError, ValueError, TypeError):
            ado_checks = {"status": "unknown"}
    ado_pipeline = {"status": "not-inspected"}
    if ado_pipeline_id is not None:
        if managed is None or managed["dev_git"]["repository"]["provider"] != "AzureDevOps":
            return {"version": 1, "status": "blocked", "errors": ["Azure Repos source mapping is required before inspecting the pipeline"]}
        if pipeline_reader is None:
            from azure_devops_pipeline import inspect as pipeline_reader
        try:
            deployment = contract["deployment"]
            ado_pipeline = pipeline_reader(deployment["organization"], deployment["project"], ado_pipeline_id, deployment["pipeline"], managed["dev_git"]["repository"])
        except (OSError, ValueError, TypeError):
            ado_pipeline = {"status": "unknown"}
    ado_branch_access = {"status": "not-inspected"}
    if ado_branch_descriptor is not None:
        if not isinstance(ado_pipeline, dict) or ado_pipeline.get("status") != "matched-unverified" or not ado_pipeline.get("source_project_id") or not ado_pipeline.get("repository_id"):
            ado_branch_access = {"status": "unknown", "reason": "Matched Azure Repos pipeline and source identity are required"}
        else:
            if branch_access_reader is None:
                from azure_devops_branch_access import inspect as branch_access_reader
            ado_branch_access = branch_access_reader(managed["dev_git"]["repository"]["organization"], ado_pipeline["source_project_id"], ado_pipeline["repository_id"], managed["dev_git"]["branch"], ado_branch_descriptor)
    ado_permissions = {"status": "not-inspected"}
    ado_permission_plan = {"status": "not-inspected"}
    ado_permission_targets = {"status": "not-inspected"}
    if ado_permission_requirements is not None:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed contract is required before inspecting Azure DevOps pipeline permissions"]}
        if permissions_reader is None:
            from azure_devops_permissions import inspect as permissions_reader
        try:
            deployment = contract["deployment"]
            ado_permissions = permissions_reader(deployment["organization"], deployment["project"], ado_permission_requirements)
        except (OSError, ValueError, TypeError):
            ado_permissions = {"status": "unknown"}
        from azure_devops_permission_plan import plan as plan_permissions
        deployment = contract["deployment"]
        ado_permission_plan = plan_permissions(deployment["organization"], deployment["project"], "fabric", ado_permission_requirements, reader=lambda *_args: ado_permissions)
        if ado_pipeline_id is not None:
            pipeline_matches = isinstance(ado_pipeline, dict) and ado_pipeline.get("status") == "matched-unverified" and isinstance(ado_permission_requirements, list) and all(isinstance(item, dict) and item.get("pipeline_id") == ado_pipeline_id for item in ado_permission_requirements)
            ado_permission_plan["pipeline_identity_match"] = pipeline_matches
            if not pipeline_matches:
                ado_permission_plan["status"] = "blocked"
        if inspect_permission_targets:
            if ado_pipeline_id is None:
                return {"version": 1, "status": "blocked", "errors": ["Pipeline identity inspection is required before matching protected resources"]}
            if permission_target_reader is None:
                from azure_devops_permission_targets import inspect as permission_target_reader
            ado_permission_targets = permission_target_reader(contract, managed, ado_permission_requirements, ado_pipeline)
            matched = isinstance(ado_permission_targets, dict) and ado_permission_targets.get("status") == "matched-unverified"
            ado_permission_plan["contract_resource_match"] = matched
            if not matched:
                ado_permission_plan["status"] = "blocked"
    elif inspect_permission_targets:
        return {"version": 1, "status": "blocked", "errors": ["Explicit pipeline permission requirements are required before matching protected resources"]}
    ado_policy = {"status": "not-inspected"}
    if ado_policy_requirement is not None:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed contract is required before inspecting Azure Repos policy"]}
        if policy_reader is None:
            from azure_devops_policies import inspect as policy_reader
        try:
            deployment = contract["deployment"]
            ado_policy = policy_reader(deployment["organization"], deployment["project"], ado_policy_requirement)
        except (OSError, ValueError, TypeError):
            ado_policy = {"status": "unknown"}
    ado_build = {"status": "not-inspected"}
    if ado_build_requirement is not None:
        if managed is None:
            return {"version": 1, "status": "blocked", "errors": ["A managed contract is required before inspecting a producer build"]}
        if managed["dev_git"]["repository"]["provider"] != "AzureDevOps":
            return {"version": 1, "status": "blocked", "errors": ["This build inspection supports Azure Repos sources only"]}
        if not isinstance(ado_build_requirement, dict) or ado_build_requirement.get("branch") != "refs/heads/" + contract["source"]["branch"] or ado_build_requirement.get("revision") != contract["source"]["revision"].lower():
            return {"version": 1, "status": "blocked", "errors": ["Producer build must match the selected DEV branch and revision"]}
        if build_reader is None:
            from azure_devops_build import inspect as build_reader
        try:
            deployment = contract["deployment"]
            ado_build = build_reader(deployment["organization"], deployment["project"], ado_build_requirement, source_repository=managed["dev_git"]["repository"])
        except (OSError, ValueError, TypeError):
            ado_build = {"status": "unknown"}
    repository = discover(repo)
    report = {
        "version": 1,
        "status": "inputs-valid-lifecycle-unverified",
        "scope_candidates": repository["scope_candidates"],
        "scope_approved": False,
        "source_roots": repository["source_roots"],
        "existing_cicd_file_count": len(repository["existing_cicd_files"]),
        "existing_cicd_files": repository["existing_cicd_files"],
        "git_metadata_status": {
            "remotes": repository["git_remotes"]["status"],
            "local_branches": repository["local_branches"]["status"],
            "fabric_connection": git_assessment["status"],
            "initial_sync": "not-verified",
        },
        "target_assessment": target,
        "source_scope_linkage": "matches-managed" if managed is not None else "unverified",
        "source_repository_linkage": repository_assessment,
        "source_revision_validation": source_assessment,
        "dev_git_assessment": git_assessment,
        "azure_devops_environment_assessment": ado_assessment,
        "azure_devops_resource_assessment": ado_resources,
        "azure_devops_check_assessment": ado_checks,
        "azure_devops_permission_assessment": ado_permissions,
        "azure_devops_pipeline_assessment": ado_pipeline,
        "azure_devops_branch_access_assessment": ado_branch_access,
        "azure_devops_permission_target_assessment": ado_permission_targets,
        "azure_devops_permission_plan": ado_permission_plan,
        "azure_devops_build_assessment": ado_build,
        "azure_repos_policy_assessment": ado_policy,
        "target_alias_check": alias_status,
        "target_resolution": target_resolution,
        "capacity_assessment": capacity_assessment,
        "direct_role_assessment": role_assessment,
        "lakehouse_assessment": lakehouse_assessment,
        "managed_item_assessment": item_assessment,
        "protected_identity_assessment": protected_identity,
        "key_vault_assessment": key_vault,
        "key_vault_required": "key_vault" in contract["deployment"],
        "next_action": "Review scope, existing assets and live prerequisites before approving any bootstrap or release.",
    }
    report["release_readiness"] = readiness(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Assess the lifecycle without making changes")
    parser.add_argument("mode", choices=("plan", "status", "save-plan", "validate", "validate-pbi", "inspect-bindings", "inspect-item-name", "item-link-plan", "item-link-save-plan", "rollback-plan", "render-config", "config-plan", "config-save-plan", "config-apply", "pbi-plan", "pbi-validation-plan", "pbi-validation-save-plan", "pbi-validation-apply", "starter-plan", "starter-save-plan", "starter-apply", "overlay-plan", "overlay-save-plan", "overlay-apply", "validation-plan", "validation-save-plan", "validation-apply", "snapshot-plan", "snapshot-save-plan", "snapshot-apply", "snapshot-queue-plan", "snapshot-queue-save-plan", "snapshot-queue", "workspace-plan", "workspace-save-plan", "workspace-apply", "role-plan", "role-save-plan", "role-apply", "permission-plan", "permission-save-plan", "permission-apply"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--contract", type=Path, help="Target contract, required except for source validation")
    parser.add_argument("--managed-contract", type=Path, help="Optional DEV/TEST/PROD mapping for target-ID checks")
    parser.add_argument("--starter-contract", type=Path, help="Explicit managed-item mapping for starter modes")
    parser.add_argument("--pbi-mapping", type=Path, help="Approved Power BI mapping for validate-pbi")
    parser.add_argument("--release-graph", type=Path, help="Explicit dependency graph for pbi-plan")
    parser.add_argument("--artifact", type=Path, help="Source snapshot for inspect-bindings")
    parser.add_argument("--digest", help="Externally authenticated SHA-256 for inspect-bindings")
    parser.add_argument("--verification-record", type=Path, help="Prior target verification record for rollback-plan")
    parser.add_argument("--producer", help="Expected trusted producer for rollback-plan")
    parser.add_argument("--release-evidence", type=Path, help="Unverified release evidence for status mode")
    parser.add_argument("--extracted", type=Path, help="Protected extracted snapshot directory for render-config")
    parser.add_argument("--parameters", type=Path, help="Reviewed target parameter file for render-config")
    parser.add_argument("--config-dir", type=Path, help="Explicit existing output directory for reviewed config generation")
    parser.add_argument("--inspect-target", action="store_true", help="Explicit read-only Fabric target lookup; name resolution requires tenant-admin inventory")
    parser.add_argument("--inspect-capacity", action="store_true", help="Explicitly read the contract's selected Fabric capacity")
    parser.add_argument("--inspect-roles", action="store_true", help="Read direct assignments only after explicit target inspection")
    parser.add_argument("--inspect-lakehouse-id", help="Read a specific Lakehouse after explicit target inspection")
    parser.add_argument("--inspect-items", action="store_true", help="Read the managed item inventory after explicit target inspection")
    parser.add_argument("--inspect-item-links", type=Path, help="Explicit snapshot-bound item link or link array for inventory inspection")
    parser.add_argument("--inspect-protected-identity", action="store_true", help="Use the explicit protected identity for target metadata readback")
    parser.add_argument("--inspect-keyvault", action="store_true", help="Explicitly check the approved Key Vault secret without returning it")
    parser.add_argument("--inspect-source", action="store_true", help="Check selected commit and DEV baseline in local Git")
    parser.add_argument("--inspect-remote", help="Compare one explicit local Git remote with the managed repository")
    parser.add_argument("--inspect-fabric-git", action="store_true", help="Read and compare the DEV workspace Git connection")
    parser.add_argument("--inspect-ado-environments", action="store_true", help="Read TEST/PROD environments using AZURE_DEVOPS_READ_TOKEN")
    parser.add_argument("--inspect-ado-resources", type=Path, help="Read explicit non-secret service connection, variable group and agent pool requirements")
    parser.add_argument("--inspect-ado-checks", type=Path, help="Read explicit protected-resource check requirements")
    parser.add_argument("--inspect-ado-permissions", type=Path, help="Read explicit protected-resource pipeline permissions")
    parser.add_argument("--inspect-ado-build", type=Path, help="Read one explicit producer build's metadata")
    parser.add_argument("--inspect-ado-pipeline-id", type=int, help="Read one explicit pipeline definition and its Azure Repos source")
    parser.add_argument("--inspect-ado-permission-targets", action="store_true", help="Match permission resource IDs to the selected protected Fabric target")
    parser.add_argument("--inspect-ado-branch-access", type=Path, help="Read one explicit principal descriptor's DEV branch ACL")
    parser.add_argument("--inspect-ado-policy", type=Path, help="Read one explicit path-scoped build-policy requirement")
    parser.add_argument("--output", type=Path, help="New output path; only permitted with save-plan")
    parser.add_argument("--target-key", help="Target-specific folder for overlay operations")
    parser.add_argument("--resolved-workspace-id", help="Explicit rehearsal workspace UUID to bind in a new overlay; still requires live verification")
    parser.add_argument("--reviewed", type=Path, help="Previously saved overlay plan")
    parser.add_argument("--replace", action="append", default=[], help="Explicit existing overlay file to replace")
    parser.add_argument("--agent-image", help="Explicit hosted agent image for validation assets")
    parser.add_argument("--python-version", help="Exact Python version for validation assets")
    parser.add_argument("--lock-source", type=Path, help="Explicit reviewed dependency lock for snapshot assets")
    parser.add_argument("--include-key-vault-example", action="store_true", help="Include the separately reviewed protected-job Key Vault example")
    parser.add_argument("--permission-requirement", type=Path, help="One explicitly selected Fabric resource and pipeline permission")
    parser.add_argument("--source-pipeline-id", type=int, help="Explicit source-snapshot pipeline ID")
    parser.add_argument("--source-pipeline-name", help="Explicit source-snapshot pipeline name")
    parser.add_argument("--source-remote", help="Explicit Git remote for the source-snapshot queue plan")
    parser.add_argument("--workspace-id", help="Resolved target workspace ID for role operations")
    parser.add_argument("--identity-id", help="Explicit contract principal ID for role operations")
    parser.add_argument("--item-path", help="Explicit managed item path for source-to-target item inspection")
    parser.add_argument("--item-id", help="Explicit target item UUID for link generation")
    parser.add_argument("--confirm-external-write", action="store_true", help="Confirm the exact reviewed external operation")
    args = parser.parse_args()
    if (args.item_path or args.item_id) and args.mode not in ("inspect-item-name", "item-link-plan", "item-link-save-plan"):
        parser.error("Item selectors are supported only by item-name and item-link modes")
    if args.inspect_item_links and (args.mode not in ("plan", "status", "save-plan") or not args.inspect_target or not args.inspect_items or not args.managed_contract or not args.artifact or not args.digest):
        parser.error("Item-link inspection requires plan/status, --inspect-target, --inspect-items, --managed-contract, --artifact and --digest")
    if args.resolved_workspace_id is not None and (not args.mode.startswith("overlay-") or not args.managed_contract):
        parser.error("Workspace binding is only available for overlay modes with --managed-contract")
    if args.inspect_capacity and args.mode not in ("plan", "status", "save-plan"):
        parser.error("Capacity inspection is only available in plan and status modes")
    if (args.inspect_protected_identity or args.inspect_keyvault) and (args.mode not in ("plan", "status", "save-plan") or not args.inspect_target):
        parser.error("Protected identity and Key Vault reads require plan/status and --inspect-target")
    if args.release_evidence and args.mode != "status":
        parser.error("--release-evidence is supported only with status")
    if (args.lock_source or args.include_key_vault_example) and not args.mode.startswith("snapshot-"):
        parser.error("Snapshot asset options are supported only with snapshot modes")
    if args.permission_requirement and not args.mode.startswith("permission-"):
        parser.error("Permission apply inputs are supported only with permission modes")
    if args.confirm_external_write and not (args.mode.startswith("permission-") or args.mode.startswith("role-") or args.mode.startswith("workspace-") or args.mode == "snapshot-queue"):
        parser.error("External-write confirmation is supported only for reviewed apply or queue modes")
    if (args.source_pipeline_id is not None or args.source_pipeline_name or args.source_remote) and not args.mode.startswith("snapshot-queue"):
        parser.error("Source pipeline inputs are supported only with snapshot queue modes")
    if (args.workspace_id or args.identity_id) and not args.mode.startswith("role-"):
        parser.error("Workspace and identity selectors are supported only with role modes")
    if args.inspect_ado_pipeline_id is not None and args.mode not in ("plan", "status", "save-plan"):
        parser.error("Pipeline definition inspection is only available in plan and status modes")
    if args.inspect_ado_permission_targets and (args.mode not in ("plan", "status", "save-plan") or args.inspect_ado_pipeline_id is None or not args.inspect_ado_permissions):
        parser.error("Protected resource matching requires plan/status, --inspect-ado-pipeline-id and --inspect-ado-permissions")
    if args.inspect_ado_branch_access and (args.mode not in ("plan", "status", "save-plan") or args.inspect_ado_pipeline_id is None):
        parser.error("Branch access inspection requires plan/status and --inspect-ado-pipeline-id")
    if args.mode in ("inspect-item-name", "item-link-plan", "item-link-save-plan"):
        name_check = args.mode == "inspect-item-name"
        forbidden = (args.starter_contract, args.pbi_mapping, args.release_graph, args.verification_record, args.producer, args.release_evidence, args.extracted, args.parameters, args.config_dir, args.target_key, args.resolved_workspace_id, args.reviewed, args.replace, args.agent_image, args.python_version, args.lock_source, args.include_key_vault_example, args.permission_requirement, args.inspect_target, args.inspect_capacity, args.inspect_roles, args.inspect_lakehouse_id, args.inspect_items, args.inspect_item_links, args.inspect_source, args.inspect_remote, args.inspect_fabric_git, args.inspect_ado_environments, args.inspect_ado_resources, args.inspect_ado_checks, args.inspect_ado_permissions, args.inspect_ado_build, args.inspect_ado_pipeline_id, args.inspect_ado_permission_targets, args.inspect_ado_branch_access, args.inspect_ado_policy, args.inspect_protected_identity, args.inspect_keyvault, args.confirm_external_write)
        if (not args.contract or not args.managed_contract or not args.artifact or not args.digest or not args.item_path or (name_check and args.item_id) or (not name_check and not args.item_id) or (args.mode == "item-link-save-plan") != (args.output is not None) or any(forbidden)):
            parser.error("Item inspection requires target, managed mapping, snapshot, digest and item path; link modes also require an item ID")
        try:
            from release_artifact import MAX_TOTAL
            if not args.repo.resolve(strict=True).is_dir() or any(path.stat().st_size > 1024 * 1024 for path in (args.contract, args.managed_contract)) or args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024:
                raise ValueError
            target = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
            managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
            data = args.artifact.read_bytes()
            if name_check:
                from managed_name_resolution import inspect as inspect_name
                result = inspect_name(data, args.digest, target, managed, args.item_path)
            else:
                from managed_item_link import build as build_link
                link = build_link(data, args.digest, target, managed, args.item_path, args.item_id)
                if args.mode == "item-link-save-plan":
                    with args.output.open("x", encoding="utf-8") as stream:
                        json.dump(link, stream, indent=2, sort_keys=True)
                        stream.write("\n")
                    print(json.dumps({"status": "saved-unverified", "deployment_authorized": False}))
                    return 0
                result = {"status": "planned-unverified", "link": link, "deployment_authorized": False}
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result.get("status") in ("planned-unverified", "candidate-unverified", "not-observed") else 1
        except (OSError, UnicodeError, ValueError, TypeError):
            parser.exit(1, "Cannot inspect or save the selected item inputs.\n")
    if args.mode.startswith("snapshot-queue") or args.mode.startswith("role-") or args.mode.startswith("workspace-"):
        source_queue = args.mode.startswith("snapshot-queue")
        workspace_operation = args.mode.startswith("workspace-")
        action = args.mode.removeprefix("snapshot-queue-") if source_queue else args.mode.removeprefix("workspace-") if workspace_operation else args.mode.removeprefix("role-")
        if args.mode == "snapshot-queue":
            action = "apply"
        forbidden = (args.starter_contract, args.pbi_mapping, args.release_graph, args.artifact, args.digest, args.verification_record, args.producer, args.release_evidence, args.extracted, args.parameters, args.config_dir, args.target_key, args.replace, args.lock_source, args.include_key_vault_example, args.permission_requirement, args.inspect_target, args.inspect_roles, args.inspect_lakehouse_id, args.inspect_items, args.inspect_source, args.inspect_remote, args.inspect_fabric_git, args.inspect_ado_environments, args.inspect_ado_resources, args.inspect_ado_checks, args.inspect_ado_permissions, args.inspect_ado_build, args.inspect_ado_pipeline_id, args.inspect_ado_permission_targets, args.inspect_ado_branch_access, args.inspect_ado_policy, args.inspect_protected_identity, args.inspect_keyvault)
        selectors_missing = (not args.source_pipeline_id or not args.source_pipeline_name or not args.source_remote or not args.agent_image or not args.python_version) if source_queue else (args.agent_image or args.python_version) if workspace_operation else (not args.workspace_id or not args.identity_id or args.agent_image or args.python_version)
        if not args.contract or not args.managed_contract or selectors_missing or any(forbidden) or (action == "save-plan") != (args.output is not None) or (action == "apply") != (args.reviewed is not None) or args.confirm_external_write != (action == "apply"):
            parser.error("Selected operation requires exact target and managed inputs; apply also requires --reviewed and --confirm-external-write")
        try:
            paths = (args.contract, args.managed_contract) + ((args.reviewed,) if args.reviewed else ())
            if not args.repo.resolve(strict=True).is_dir() or any(path.stat().st_size > 1024 * 1024 for path in paths):
                raise ValueError
            contract, managed = (strict_loads(path.read_text(encoding="utf-8-sig")) for path in paths[:2])
            if source_queue:
                from snapshot_queue_plan import plan as selected_plan, queue as selected_apply
                inputs = (args.repo, contract, managed, args.source_remote, args.source_pipeline_id, args.source_pipeline_name, args.agent_image, args.python_version)
                expected, success = "plan-unverified", "queued-unverified"
            elif workspace_operation:
                from fabric_workspace_apply import plan as selected_plan, apply as selected_apply
                inputs = (contract, managed)
                expected, success = "planned-unverified", "created-readback-unverified"
            else:
                from fabric_workspace_role_apply import plan as selected_plan, apply as selected_apply
                inputs = (contract, managed, args.workspace_id, args.identity_id)
                expected, success = "planned-unverified", "applied-readback-unverified"
            if action == "apply":
                result = selected_apply(*inputs, strict_loads(args.reviewed.read_text(encoding="utf-8-sig")), confirmed=True)
            else:
                result = selected_plan(*inputs)
                if action == "save-plan":
                    if result.get("status") != expected:
                        raise ValueError
                    with args.output.open("x", encoding="utf-8") as stream:
                        json.dump(result, stream, indent=2, sort_keys=True)
                        stream.write("\n")
                    print(json.dumps({"status": "saved", "external_writes": False}))
                    return 0
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result.get("status") in (expected, success, "unchanged", "existing-unverified") else 1
        except (OSError, UnicodeError, ValueError, TypeError):
            parser.exit(1, "Cannot read or save the selected operation inputs.\n")
    if args.mode.startswith("permission-"):
        action = args.mode.removeprefix("permission-")
        forbidden = (args.starter_contract, args.pbi_mapping, args.release_graph, args.artifact, args.digest, args.verification_record, args.producer, args.release_evidence, args.extracted, args.parameters, args.config_dir, args.target_key, args.replace, args.agent_image, args.python_version, args.lock_source, args.inspect_target, args.inspect_roles, args.inspect_lakehouse_id, args.inspect_items, args.inspect_source, args.inspect_remote, args.inspect_fabric_git, args.inspect_ado_environments, args.inspect_ado_resources, args.inspect_ado_checks, args.inspect_ado_permissions, args.inspect_ado_build, args.inspect_ado_pipeline_id, args.inspect_ado_permission_targets, args.inspect_ado_branch_access, args.inspect_ado_policy, args.inspect_protected_identity, args.inspect_keyvault)
        if not args.contract or not args.managed_contract or not args.permission_requirement or any(forbidden) or (action == "save-plan") != (args.output is not None) or (action == "apply") != (args.reviewed is not None) or args.confirm_external_write != (action == "apply"):
            parser.error("Permission modes require target, managed mapping and one requirement; apply also requires --reviewed and --confirm-external-write")
        from azure_devops_fabric_permission_apply import apply as apply_permission, plan as plan_permission
        try:
            paths = (args.contract, args.managed_contract, args.permission_requirement) + ((args.reviewed,) if args.reviewed else ())
            if not args.repo.resolve(strict=True).is_dir() or any(path.stat().st_size > 1024 * 1024 for path in paths):
                raise ValueError
            contract, managed, requirement = (strict_loads(path.read_text(encoding="utf-8-sig")) for path in paths[:3])
            if action == "apply":
                result = apply_permission(contract, managed, requirement, strict_loads(args.reviewed.read_text(encoding="utf-8-sig")), confirmed=True)
            else:
                result = plan_permission(contract, managed, requirement)
                if action == "save-plan":
                    if result.get("status") != "planned-unverified":
                        raise ValueError
                    with args.output.open("x", encoding="utf-8") as stream:
                        json.dump(result, stream, indent=2, sort_keys=True)
                        stream.write("\n")
                    print(json.dumps({"status": "saved", "external_writes": False}))
                    return 0
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result.get("status") in ("planned-unverified", "unchanged", "applied-readback-unverified") else 1
        except (OSError, UnicodeError, ValueError, TypeError):
            parser.exit(1, "Cannot read or save the selected permission inputs.\n")
    if args.mode == "rollback-plan":
        if not args.contract or not args.artifact or not args.digest or not args.verification_record or not args.producer or args.managed_contract or args.starter_contract or args.pbi_mapping or args.release_graph or args.extracted or args.parameters or args.config_dir or args.output or args.target_key or args.reviewed or args.replace or args.agent_image or args.python_version or args.inspect_target or args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items or args.inspect_source or args.inspect_remote or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy or args.inspect_ado_permissions or args.inspect_ado_build:
            parser.error("rollback-plan requires --repo, --contract, --artifact, --digest, --verification-record and --producer only")
        import io
        import zipfile
        from datetime import datetime, timezone
        from release_artifact import MAX_TOTAL
        from rollback_selection import assess as assess_rollback
        from validate_snapshot import inspect as inspect_snapshot
        from validate_target_contract import validate as validate_target_contract
        try:
            if not args.repo.resolve(strict=True).is_dir() or args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024 or args.verification_record.stat().st_size > 1024 * 1024 or args.contract.stat().st_size > 1024 * 1024:
                raise ValueError
            contract = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
            record = strict_loads(args.verification_record.read_text(encoding="utf-8-sig"))
            data = args.artifact.read_bytes()
            if validate_target_contract(contract) or not contract["target"].get("workspace_id"):
                raise ValueError
            target = contract["target"]["workspace_id"]
            inspect_snapshot(data, args.digest)
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                manifest = strict_loads(archive.read("cicd/managed-items.yml"))
            if validate_managed(manifest) or validate_target(contract["target"]["class"], target, {name: entry["id"] for name, entry in manifest["workspaces"].items()}):
                raise ValueError
            result = assess_rollback(data, args.digest, record, target=target, producer=args.producer, now=datetime.now(timezone.utc))
        except (OSError, UnicodeError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
            parser.exit(1, "Cannot evaluate rollback inputs or target.\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["status"] == "candidate-unverified" else 1
    if args.verification_record or args.producer:
        parser.error("--verification-record and --producer are supported only with rollback-plan")
    if args.mode.startswith("config-"):
        if not args.contract or not args.artifact or not args.digest or not args.extracted or not args.parameters or not args.config_dir or args.managed_contract or args.starter_contract or args.pbi_mapping or args.release_graph or args.target_key or args.agent_image or args.python_version or args.inspect_target or args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items or args.inspect_source or args.inspect_remote or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy or args.inspect_ado_permissions or args.inspect_ado_build:
            parser.error("Config modes require --repo, --contract, --artifact, --digest, --extracted, --parameters and --config-dir")
        action = args.mode.removeprefix("config-")
        if (action == "save-plan") != (args.output is not None) or (action == "apply") != (args.reviewed is not None) or (args.replace and action != "apply"):
            parser.error("config-save-plan requires --output; config-apply requires --reviewed")
        import hashlib
        from deployment_config import render
        from release_artifact import MAX_TOTAL
        from render_files import apply as apply_files, plan as plan_files
        try:
            repo = args.repo.resolve(strict=True)
            output_root = args.config_dir.resolve(strict=True)
            extracted = args.extracted.resolve(strict=True)
            if not repo.is_dir() or not output_root.is_dir() or args.config_dir.is_symlink() or output_root == extracted or extracted in output_root.parents or args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024:
                raise ValueError("Configuration directory or artifact is unsafe")
            if args.output:
                review_path = args.output.resolve()
                if review_path == extracted or extracted in review_path.parents:
                    raise ValueError("Review output must be outside the extracted snapshot")
            config_path = (output_root / "config.yml").resolve()
            if config_path in {args.contract.resolve(strict=True), args.artifact.resolve(strict=True), args.parameters.resolve(strict=True)}:
                raise ValueError("Configuration output must not replace an input")
            contract_bytes = args.contract.read_bytes()
            result = render(args.artifact.read_bytes(), args.digest, strict_loads(contract_bytes.decode("utf-8-sig")), args.extracted, args.parameters)
            if result["status"] != "rendered-unverified":
                raise ValueError(result["reason"])
            content = (json.dumps(result["configuration"], indent=2, sort_keys=True) + "\n").encode("utf-8")
            desired = {"config.yml": content}
            changes = plan_files(output_root, desired)
            review = {"version": 1, "repository": str(repo), "config_directory": str(output_root), "contract_sha256": hashlib.sha256(contract_bytes).hexdigest(), "artifact_sha256": args.digest, "parameters_sha256": hashlib.sha256(args.parameters.read_bytes()).hexdigest(), "changes": changes}
            if action == "apply":
                if strict_loads(args.reviewed.read_text(encoding="utf-8")) != review:
                    raise ValueError("Configuration review is stale")
                completed = apply_files(output_root, desired, changes, set(args.replace))
                output = {"status": "applied-unverified", "changed_files": len(completed), "deployment_authorized": False}
            elif action == "save-plan":
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(review, stream, indent=2, sort_keys=True)
                    stream.write("\n")
                output = {"status": "saved", "deployment_authorized": False}
            else:
                output = review
            print(json.dumps(output, indent=2, sort_keys=True))
        except (OSError, UnicodeError, ValueError, RuntimeError):
            parser.exit(1, "Cannot generate configuration; check verified inputs, review and output directory.\n")
        return 0
    if args.config_dir:
        parser.error("--config-dir is supported only with config modes")
    if args.mode == "render-config":
        if not args.contract or not args.artifact or not args.digest or not args.extracted or not args.parameters or args.managed_contract or args.starter_contract or args.pbi_mapping or args.release_graph or args.output or args.target_key or args.reviewed or args.replace or args.agent_image or args.python_version or args.inspect_target or args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items or args.inspect_source or args.inspect_remote or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy or args.inspect_ado_permissions or args.inspect_ado_build:
            parser.error("render-config requires --repo, --contract, --artifact, --digest, --extracted and --parameters only")
        from deployment_config import render
        from release_artifact import MAX_TOTAL
        try:
            if not args.repo.resolve(strict=True).is_dir() or args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024:
                raise ValueError
            result = render(args.artifact.read_bytes(), args.digest, strict_loads(args.contract.read_text(encoding="utf-8-sig")), args.extracted, args.parameters)
        except (OSError, UnicodeError, ValueError):
            parser.exit(1, "Cannot read deployment configuration inputs.\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["status"] == "rendered-unverified" else 1
    if args.extracted or args.parameters:
        parser.error("--extracted and --parameters are supported only with render-config")
    if args.mode == "inspect-bindings":
        if not args.contract or not args.artifact or not args.digest or args.managed_contract or args.starter_contract or args.pbi_mapping or args.release_graph or args.output or args.target_key or args.reviewed or args.replace or args.agent_image or args.python_version or args.inspect_target or args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items or args.inspect_source or args.inspect_remote or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy or args.inspect_ado_permissions or args.inspect_ado_build:
            parser.error("inspect-bindings requires --repo, --contract, --artifact and --digest only")
        from binding_source_check import inspect
        from release_artifact import MAX_TOTAL
        try:
            if not args.repo.resolve(strict=True).is_dir() or args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024:
                raise ValueError
            result = inspect(args.artifact.read_bytes(), args.digest, strict_loads(args.contract.read_text(encoding="utf-8-sig")))
        except (OSError, UnicodeError, ValueError):
            parser.exit(1, "Cannot inspect binding inputs.\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["status"] in ("matched-unverified", "no-mappings-declared") else 1
    if (args.artifact or args.digest) and not args.inspect_item_links:
        parser.error("--artifact and --digest are supported only with snapshot inspection and configuration modes")
    if args.inspect_ado_build and args.mode not in ("plan", "status", "save-plan"):
        parser.error("Build inspection is only available in plan and status modes")
    if args.starter_contract and not args.mode.startswith("starter-"):
        parser.error("--starter-contract is supported only with starter modes")
    if args.mode == "pbi-plan":
        if not args.pbi_mapping or args.contract or args.managed_contract or args.output or args.target_key or args.reviewed or args.replace or args.agent_image or args.python_version or args.inspect_target or args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items or args.inspect_source or args.inspect_remote or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy or args.inspect_ado_permissions:
            parser.error("pbi-plan requires --repo and --pbi-mapping, with optional --release-graph")
        from validate_powerbi import inspect
        from validate_dependencies import validate_cross_domain
        try:
            mapping = strict_loads(args.pbi_mapping.read_text(encoding="utf-8-sig"))
            source = inspect(args.repo, mapping)
            if source["status"] == "invalid":
                print(json.dumps(source, indent=2, sort_keys=True))
                return 1
            prerequisites = any(item.get("fabric_prerequisites") for item in mapping["mappings"])
            if prerequisites and not args.release_graph:
                parser.exit(1, "An explicit release graph is required for declared Fabric prerequisites.\n")
            if args.release_graph:
                graph = strict_loads(args.release_graph.read_text(encoding="utf-8-sig"))
                errors = validate_cross_domain(mapping, graph)
                if errors:
                    print(json.dumps({"status": "invalid", "errors": errors}, indent=2, sort_keys=True))
                    return 1
                domains = {node["name"]: node["domain"] for node in graph}
                prerequisites = prerequisites or any(node["domain"] == "power-bi" and any(domains[dependency] == "fabric" for dependency in node.get("depends_on", [])) for node in graph)
        except (OSError, UnicodeError, ValueError):
            parser.exit(2, "Cannot read Power BI mapping or release graph.\n")
        print(json.dumps({"status": "inputs-valid-release-unverified", "source_check": source["status"], "fabric_prerequisites_declared": bool(prerequisites), "fabric_release_verified": False if prerequisites else "not-declared", "deployment_authorized": False}, indent=2, sort_keys=True))
        return 0
    if args.release_graph:
        parser.error("--release-graph is supported only with pbi-plan")
    if args.inspect_ado_permissions and args.mode not in ("plan", "status", "save-plan"):
        parser.error("Pipeline permission inspection is only available in plan and status modes")
    if args.mode.startswith("snapshot-"):
        forbidden = (args.contract, args.managed_contract, args.pbi_mapping, args.config_dir, args.target_key, args.inspect_target, args.inspect_roles, args.inspect_lakehouse_id, args.inspect_items, args.inspect_source, args.inspect_remote, args.inspect_fabric_git, args.inspect_ado_environments, args.inspect_ado_resources, args.inspect_ado_checks, args.inspect_ado_policy, args.inspect_ado_permissions, args.inspect_ado_build, args.inspect_protected_identity, args.inspect_keyvault, args.release_evidence)
        if any(forbidden) or not args.agent_image or not args.python_version:
            parser.error("Snapshot modes require --repo, --agent-image and --python-version")
        action = args.mode.removeprefix("snapshot-")
        if (action == "save-plan") != (args.output is not None) or (action == "apply") != (args.reviewed is not None) or (args.replace and action != "apply"):
            parser.error("snapshot-save-plan requires --output; snapshot-apply requires --reviewed")
        from snapshot_bootstrap import execute
        try:
            result = execute(action, args.repo, args.agent_image, args.python_version, args.output, args.reviewed, args.replace, args.lock_source, args.include_key_vault_example)
        except (OSError, UnicodeError, ValueError, RuntimeError):
            parser.exit(1, "Cannot generate source-snapshot assets; check mapping, review and inputs.\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    if args.mode.startswith("pbi-validation-"):
        if args.contract or args.managed_contract or args.pbi_mapping or args.target_key or args.inspect_target or args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items or args.inspect_source or args.inspect_remote or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy or not args.agent_image or not args.python_version:
            parser.error("Power BI validation modes require --repo, --agent-image and --python-version")
        action = args.mode.removeprefix("pbi-validation-")
        if (action == "save-plan") != (args.output is not None) or (action == "apply") != (args.reviewed is not None) or (args.replace and action != "apply"):
            parser.error("pbi-validation-save-plan requires --output; pbi-validation-apply requires --reviewed")
        from pbi_validation_bootstrap import execute
        try:
            result = execute(action, args.repo, args.agent_image, args.python_version, args.output, args.reviewed, args.replace)
        except (OSError, UnicodeError, ValueError, RuntimeError):
            parser.exit(1, "Cannot generate Power BI validation assets; check mapping, review and inputs.\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    if args.mode == "validate-pbi":
        if not args.pbi_mapping or args.contract or args.managed_contract or args.output or args.target_key or args.reviewed or args.replace or args.agent_image or args.python_version or args.inspect_target or args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items or args.inspect_source or args.inspect_remote or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy:
            parser.error("validate-pbi requires only --repo and --pbi-mapping")
        from validate_powerbi import inspect
        try:
            result = inspect(args.repo, strict_loads(args.pbi_mapping.read_text(encoding="utf-8-sig")))
        except (OSError, UnicodeError, ValueError):
            parser.exit(2, "Cannot read Power BI mapping.\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 1 if result["status"] == "invalid" else 0
    if args.pbi_mapping:
        parser.error("--pbi-mapping is supported only with validate-pbi")
    if args.mode.startswith("starter-"):
        if not args.starter_contract or args.contract or args.managed_contract or args.target_key or args.agent_image or args.python_version or args.inspect_target or args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items or args.inspect_source or args.inspect_remote or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy:
            parser.error("Starter modes require --repo and --starter-contract")
        action = args.mode.removeprefix("starter-")
        if (action == "save-plan") != (args.output is not None) or (action == "apply") != (args.reviewed is not None) or (args.replace and action != "apply"):
            parser.error("starter-save-plan requires --output; starter-apply requires --reviewed")
        from starter_bootstrap import execute
        try:
            result = execute(action, args.repo, args.starter_contract, args.output, args.reviewed, args.replace)
        except UnicodeError:
            parser.exit(1, "Cannot read the starter mapping as UTF-8.\n")
        except ValueError as exc:
            parser.exit(1, f"Cannot apply starter plan: {exc}\n")
        except (OSError, RuntimeError):
            parser.exit(1, "Cannot apply starter plan; review inputs and replacement approvals.\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    if args.mode == "validate":
        if not args.managed_contract or args.contract or args.output or args.target_key or args.reviewed or args.replace or args.agent_image or args.python_version or args.inspect_target or args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items or args.inspect_source or args.inspect_remote or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy:
            parser.error("validate requires only --repo and --managed-contract")
        from validate_source_tree import validate_tree
        try:
            manifest = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
            result = validate_tree(args.repo, manifest)
        except (OSError, UnicodeError, ValueError):
            parser.exit(2, "Cannot read managed-item contract or repository.\n")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["status"] == "valid" else 1
    if not args.contract:
        parser.error("--contract is required for this mode")
    overlay = args.mode.startswith("overlay-")
    validation = args.mode.startswith("validation-")
    if (args.mode in ("save-plan", "overlay-save-plan", "validation-save-plan")) != (args.output is not None):
        parser.error("--output is required only with a save-plan mode")
    if overlay != bool(args.target_key) or (args.mode in ("overlay-apply", "validation-apply")) != bool(args.reviewed) or (args.replace and args.mode not in ("overlay-apply", "validation-apply")):
        parser.error("Overlay modes require --target-key; apply modes require --reviewed")
    if validation != bool(args.agent_image and args.python_version) or (not validation and (args.agent_image or args.python_version)):
        parser.error("Validation modes require --agent-image and --python-version")
    if validation and not args.managed_contract:
        parser.error("Validation modes require the managed contract in the repository")
    if (args.inspect_roles or args.inspect_lakehouse_id or args.inspect_items) and not args.inspect_target:
        parser.error("Role, Lakehouse and item inspection require --inspect-target")
    if (overlay or validation) and (args.inspect_target or args.inspect_source or args.inspect_remote is not None or args.inspect_fabric_git or args.inspect_ado_environments or args.inspect_ado_resources or args.inspect_ado_checks or args.inspect_ado_policy):
        parser.error("Inspect target and source separately before local asset generation")
    try:
        contract_bytes = args.contract.read_bytes()
        contract = strict_loads(contract_bytes.decode("utf-8"))
        managed_bytes = args.managed_contract.read_bytes() if args.managed_contract else None
        managed = strict_loads(managed_bytes.decode("utf-8")) if managed_bytes is not None else None
        ado_requirements = strict_loads(args.inspect_ado_resources.read_text(encoding="utf-8")) if args.inspect_ado_resources else None
        ado_check_requirements = strict_loads(args.inspect_ado_checks.read_text(encoding="utf-8")) if args.inspect_ado_checks else None
        ado_permission_requirements = strict_loads(args.inspect_ado_permissions.read_text(encoding="utf-8")) if args.inspect_ado_permissions else None
        ado_build_requirement = strict_loads(args.inspect_ado_build.read_text(encoding="utf-8")) if args.inspect_ado_build else None
        ado_policy_requirement = strict_loads(args.inspect_ado_policy.read_text(encoding="utf-8")) if args.inspect_ado_policy else None
        if args.inspect_ado_branch_access and args.inspect_ado_branch_access.stat().st_size > 1024 * 1024:
            raise ValueError("Branch access input is invalid")
        branch_input = strict_loads(args.inspect_ado_branch_access.read_text(encoding="utf-8")) if args.inspect_ado_branch_access else None
        if branch_input is not None and (not isinstance(branch_input, dict) or set(branch_input) != {"descriptor"} or not isinstance(branch_input["descriptor"], str)):
            raise ValueError("Branch access input is invalid")
        item_links, item_artifact = None, None
        if args.inspect_item_links:
            from release_artifact import MAX_TOTAL
            if args.inspect_item_links.stat().st_size > 1024 * 1024 or args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024:
                raise ValueError
            item_links = strict_loads(args.inspect_item_links.read_text(encoding="utf-8-sig"))
            if isinstance(item_links, dict):
                item_links = [item_links]
            if not isinstance(item_links, list) or not item_links:
                raise ValueError
            item_artifact = args.artifact.read_bytes()
        report = assess(args.repo, contract, managed, args.inspect_target, args.inspect_roles, lakehouse_id=args.inspect_lakehouse_id, inspect_items=args.inspect_items, inspect_source=args.inspect_source, inspect_git=args.inspect_fabric_git, inspect_ado=args.inspect_ado_environments, ado_requirements=ado_requirements, ado_check_requirements=ado_check_requirements, ado_policy_requirement=ado_policy_requirement, source_remote=args.inspect_remote, ado_permission_requirements=ado_permission_requirements, ado_build_requirement=ado_build_requirement, inspect_protected=args.inspect_protected_identity, inspect_keyvault=args.inspect_keyvault, ado_pipeline_id=args.inspect_ado_pipeline_id, inspect_permission_targets=args.inspect_ado_permission_targets, ado_branch_descriptor=branch_input["descriptor"] if branch_input else None, inspect_capacity=args.inspect_capacity, item_links=item_links, item_artifact=item_artifact, item_digest=args.digest if args.inspect_item_links else None)
        if args.release_evidence:
            if managed is None or args.release_evidence.stat().st_size > 1024 * 1024:
                raise ValueError
            from datetime import datetime, timezone
            from release_status import inspect as inspect_release_status
            evidence = strict_loads(args.release_evidence.read_text(encoding="utf-8-sig"))
            report["release_status"] = inspect_release_status(evidence, managed, datetime.now(timezone.utc))
            if report["release_status"]["status"] == "invalid":
                report["status"] = "invalid"
                report.setdefault("errors", []).append("Release evidence is invalid")
    except (OSError, UnicodeError, ValueError):
        parser.exit(2, "Cannot read repository or target contract.\n")
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if report["status"] in ("invalid", "blocked"):
        print(rendered, end="")
        return 1
    if validation:
        import hashlib
        from render_files import apply as apply_files, plan as plan_files
        from validation_bootstrap import desired_files
        try:
            repo = args.repo.resolve(strict=True)
            expected_manifest = repo / "cicd" / "managed-items.yml"
            if expected_manifest.is_symlink() or expected_manifest.resolve(strict=True) != args.managed_contract.resolve(strict=True) or repo not in expected_manifest.resolve(strict=True).parents:
                raise ValueError
            desired = desired_files(Path(__file__).resolve().parents[1], managed, args.agent_image, args.python_version)
            changes = plan_files(repo, desired)
            review = {"version": 1, "repository": str(repo), "agent_image": args.agent_image, "python_version": args.python_version, "manifest_sha256": hashlib.sha256(managed_bytes).hexdigest(), "target_contract_sha256": hashlib.sha256(contract_bytes).hexdigest(), "changes": changes}
            if args.mode == "validation-apply":
                saved = strict_loads(args.reviewed.read_text(encoding="utf-8"))
                if saved != review:
                    parser.exit(1, "Validation asset plan is stale; review a new plan.\n")
                completed = apply_files(repo, desired, changes, set(args.replace))
                print(json.dumps({"status": "applied", "files_changed": len(completed), "scope": "validation-only"}))
            elif args.mode == "validation-save-plan":
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(review, stream, indent=2, sort_keys=True)
                    stream.write("\n")
                print(json.dumps({"status": "saved", "scope": "validation-only"}))
            else:
                print(json.dumps(review, indent=2, sort_keys=True))
        except (OSError, UnicodeError, ValueError, RuntimeError):
            parser.exit(1, "Cannot generate validation assets; check inputs and replacement approvals.\n")
        return 0
    if overlay:
        import hashlib
        from render_files import apply as apply_files, plan as plan_files
        from target_overlay import bind_workspace, check_stale_bindings, desired_files
        try:
            binding = None
            if args.resolved_workspace_id is not None:
                bound = bind_workspace(contract, managed, args.resolved_workspace_id)
                binding = {"workspace_name": contract["target"]["workspace_name"], "workspace_id": bound["target"]["workspace_id"], "resolution": "caller-supplied-unverified"}
                contract = bound
            check_stale_bindings(args.repo, contract, args.target_key)
            desired = desired_files(contract, args.target_key)
            changes = plan_files(args.repo, desired)
            review = {"version": 1, "repository": str(args.repo.resolve(strict=True)), "contract_sha256": hashlib.sha256(contract_bytes).hexdigest(), "managed_contract_sha256": hashlib.sha256(managed_bytes).hexdigest() if managed_bytes is not None else None, "changes": changes}
            if binding is not None:
                review["workspace_binding"] = binding
            if args.mode == "overlay-apply":
                saved = strict_loads(args.reviewed.read_text(encoding="utf-8"))
                if saved != review:
                    parser.exit(1, "Target overlay plan is stale; review a new plan.\n")
                completed = apply_files(args.repo, desired, changes, set(args.replace))
                print(json.dumps({"status": "applied", "files_changed": len(completed), "target": "unverified", "verification": "pending"}))
            elif args.mode == "overlay-save-plan":
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(review, stream, indent=2, sort_keys=True)
                    stream.write("\n")
                print(json.dumps({"status": "saved", "target": "unverified"}))
            else:
                print(json.dumps(review, indent=2, sort_keys=True))
        except UnicodeError:
            parser.exit(1, "Cannot read target overlay inputs as UTF-8.\n")
        except ValueError as exc:
            parser.exit(1, f"Cannot generate overlay: {exc}\n")
        except (OSError, RuntimeError):
            parser.exit(1, "Cannot generate overlay; check inputs and explicit replacement approvals.\n")
        return 0
    if args.mode == "save-plan":
        try:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(rendered)
        except OSError:
            parser.exit(2, "Cannot create plan output; select a new writable file.\n")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

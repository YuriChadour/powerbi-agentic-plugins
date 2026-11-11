"""Review and explicitly apply one selected Fabric pipeline permission.

This adapter only handles a TEST/PROD environment or service connection.
It never changes open access, branch policy, Power BI resources or credentials.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from azure_devops_environments import _NoRedirect
from azure_devops_permission_plan import plan as permission_plan
from azure_devops_permission_targets import inspect as inspect_targets
from azure_devops_pipeline import inspect as inspect_pipeline
from scan_sources import contains_secret
from release_artifact import safe_name
from strict_json import loads as strict_loads
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_contract


def _hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _write(organization: str, project: str, requirement: dict) -> None:
    token = os.environ.get("AZURE_DEVOPS_WRITE_TOKEN", "")
    if not token or any(char.isspace() for char in token):
        raise ValueError
    kind, identifier, pipeline = requirement["resource_type"], requirement["resource_id"], requirement["pipeline_id"]
    if kind not in ("environment", "endpoint") or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", identifier) or type(pipeline) is not int or pipeline <= 0:
        raise ValueError
    url = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/pipelines/pipelinepermissions/{kind}/{identifier}?api-version=7.1-preview.1"
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "dev.azure.com" or parsed.fragment:
        raise ValueError
    body = json.dumps({"pipelines": [{"id": pipeline, "authorized": True}]}).encode()
    request = urllib.request.Request(url, data=body, headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json"}, method="PATCH")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200 or len(response.read(1024 * 1024 + 1)) > 1024 * 1024:
            raise ValueError


def plan(contract: object, managed: object, requirement: object, *, pipeline_reader=inspect_pipeline, target_reader=inspect_targets, permissions_planner=permission_plan) -> dict:
    """Read exact identities and a single resource permission; make no changes."""
    blocked = {"status": "blocked", "external_writes": False, "deployment_authorized": False}
    try:
        if validate_contract(contract) or validate_managed(managed) or not isinstance(requirement, dict) or set(requirement) != {"resource_type", "resource_id", "pipeline_id", "pipeline_yaml"}:
            raise ValueError
        if any(contains_secret(json.dumps(value, sort_keys=True, ensure_ascii=True)) for value in (contract, managed, requirement)):
            raise ValueError
        if requirement["resource_type"] not in ("environment", "endpoint") or type(requirement["pipeline_id"]) is not int or requirement["pipeline_id"] <= 0 or not isinstance(requirement["resource_id"], str) or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", requirement["resource_id"]):
            raise ValueError
        if not safe_name(requirement["pipeline_yaml"]) or not requirement["pipeline_yaml"].lower().endswith((".yml", ".yaml")) or requirement["pipeline_yaml"].split("/", 1)[0].casefold() == "pbi":
            raise ValueError
        if contract["target"]["class"] not in ("test", "prod") or contract["source"]["branch"] != managed["dev_git"]["branch"] or contract["source"]["source_root"].replace("\\", "/").strip("/") != managed["source_root"].replace("\\", "/").strip("/") or managed["dev_git"]["repository"]["provider"] != "AzureDevOps":
            raise ValueError
        deployment = contract["deployment"]
        org, project = deployment["organization"], deployment["project"]
        pipeline = pipeline_reader(org, project, requirement["pipeline_id"], deployment["pipeline"], managed["dev_git"]["repository"])
        if not isinstance(pipeline, dict) or pipeline.get("status") != "matched-unverified" or pipeline.get("pipeline_id") != requirement["pipeline_id"] or pipeline.get("yaml_path") != requirement["pipeline_yaml"]:
            raise ValueError
        repository_id, source_project_id = UUID(pipeline.get("repository_id", "")), UUID(pipeline.get("source_project_id", ""))
        if not repository_id.int or not source_project_id.int:
            raise ValueError
        access_requirement = {key: requirement[key] for key in ("resource_type", "resource_id", "pipeline_id")}
        targets = target_reader(contract, managed, [access_requirement], pipeline)
        if not isinstance(targets, dict) or targets.get("status") != "matched-unverified":
            raise ValueError
        permissions = permissions_planner(org, project, "fabric", [access_requirement])
        if not isinstance(permissions, dict) or permissions.get("status") != "planned-unverified" or not isinstance(permissions.get("changes"), list) or len(permissions["changes"]) != 1:
            raise ValueError
        change = permissions["changes"][0]
        if not isinstance(change, dict) or any(change.get(key) != value for key, value in access_requirement.items()) or change.get("action") not in ("unchanged", "authorize-selected-pipeline") or change.get("open_access") is not False:
            raise ValueError
        resource_name = deployment["environment"] if requirement["resource_type"] == "environment" else deployment["identity_reference"]
        return {"version": 1, "status": "planned-unverified", "scope": "fabric", "organization": org, "project": project, "pipeline_name": deployment["pipeline"], "pipeline_yaml": requirement["pipeline_yaml"], "resource_name": resource_name, "source_repository_id": str(repository_id), "source_project_id": str(source_project_id), "source_branch": managed["dev_git"]["branch"], "target_class": contract["target"]["class"], "workspace_id": contract["target"]["workspace_id"], "contract_sha256": _hash(contract), "managed_sha256": _hash(managed), "requirement": dict(requirement), "observed_access": change["observed_access"], "action": change["action"], "open_access": False, "checks_and_definition_protection_verified": False, "external_writes": False, "deployment_authorized": False}
    except Exception:
        return {**blocked, "reason": "Selected pipeline, target resources or permissions could not be matched"}


def apply(contract: object, managed: object, requirement: object, reviewed: object, *, confirmed: bool, planner=plan, writer=_write) -> dict:
    """Re-read before one explicitly confirmed authorization; never broaden access."""
    if confirmed is not True or not isinstance(reviewed, dict) or reviewed.get("status") != "planned-unverified":
        return {"status": "blocked", "reason": "An explicitly confirmed reviewed plan is required", "external_write_attempted": False}
    current = planner(contract, managed, requirement)
    if current != reviewed:
        return {"status": "blocked", "reason": "Permission plan is stale or no longer matches", "external_write_attempted": False}
    if current["action"] == "unchanged":
        return {"status": "unchanged", "external_write_attempted": False, "deployment_authorized": False}
    try:
        writer(current["organization"], current["project"], {key: current["requirement"][key] for key in ("resource_type", "resource_id", "pipeline_id")})
    except Exception:
        return {"status": "unknown", "reason": "Permission write could not be confirmed; inspect before retrying", "external_write_attempted": True, "deployment_authorized": False}
    try:
        after = planner(contract, managed, requirement)
        if after.get("status") != "planned-unverified" or after.get("action") != "unchanged" or any(after.get(key) != current.get(key) for key in ("organization", "project", "pipeline_name", "pipeline_yaml", "resource_name", "source_repository_id", "source_project_id", "source_branch", "target_class", "workspace_id", "contract_sha256", "managed_sha256", "requirement")) or after.get("open_access") is not False:
            raise ValueError
    except Exception:
        return {"status": "unknown", "reason": "Permission write was attempted but readback could not be verified", "external_write_attempted": True, "deployment_authorized": False}
    return {"status": "applied-readback-unverified", "external_write_attempted": True, "deployment_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or explicitly apply one protected Fabric pipeline permission")
    parser.add_argument("mode", choices=("plan", "save-plan", "apply"))
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--requirement", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reviewed", type=Path)
    parser.add_argument("--confirm", action="store_true", help="Confirm the exact reviewed external permission change")
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None) or (args.mode == "apply") != (args.reviewed is not None) or args.confirm != (args.mode == "apply"):
        parser.error("save-plan requires --output; apply requires --reviewed and --confirm")
    try:
        paths = (args.contract, args.managed_contract, args.requirement) + ((args.reviewed,) if args.reviewed else ())
        if any(path.stat().st_size > 1024 * 1024 for path in paths):
            raise ValueError
        contract, managed, requirement = (strict_loads(path.read_text(encoding="utf-8-sig")) for path in paths[:3])
        if args.mode == "apply":
            report = apply(contract, managed, requirement, strict_loads(args.reviewed.read_text(encoding="utf-8-sig")), confirmed=True)
        else:
            report = plan(contract, managed, requirement)
            if args.mode == "save-plan":
                if report["status"] != "planned-unverified":
                    raise ValueError
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(report, stream, indent=2, sort_keys=True)
                    stream.write("\n")
                print(json.dumps({"status": "saved", "external_writes": False}))
                return 0
        print(json.dumps(report, sort_keys=True))
        return 0 if report["status"] in ("planned-unverified", "unchanged", "applied-readback-unverified") else 1
    except (OSError, UnicodeError, ValueError, TypeError):
        parser.exit(1, "Cannot read or save the selected permission inputs.\n")


if __name__ == "__main__":
    raise SystemExit(main())

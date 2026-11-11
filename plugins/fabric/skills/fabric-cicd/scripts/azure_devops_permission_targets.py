"""Match selected permission resources to a protected Fabric target contract."""
from __future__ import annotations

from uuid import UUID

from azure_devops_environments import inspect as inspect_environments
from azure_devops_resources import inspect as inspect_resources
from target_guard import validate_target
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_contract


def inspect(contract: object, managed: object, requirements: object, pipeline: object, *, environment_reader=inspect_environments, resource_reader=inspect_resources) -> dict:
    """Match names, IDs and approved identity metadata without modifying access."""
    unknown = {"status": "unknown", "contract_resource_matches": False, "deployment_authorized": False}
    try:
        if validate_contract(contract) or validate_managed(managed):
            raise ValueError
        target = contract["target"]["class"]
        workspace = contract["target"].get("workspace_id")
        if target not in ("test", "prod") or not workspace or validate_target(target, workspace, {name: entry["id"] for name, entry in managed["workspaces"].items()}):
            raise ValueError
        deployment, protected = contract["deployment"], managed["protected_resources"][target]
        if any(deployment[key] != protected[key] for key in ("environment", "identity_reference", "write_guard")):
            raise ValueError
        if not isinstance(pipeline, dict) or pipeline.get("status") != "matched-unverified" or type(pipeline.get("pipeline_id")) is not int:
            raise ValueError
        if not isinstance(requirements, list) or not requirements:
            raise ValueError
        requested = {}
        for entry in requirements:
            if not isinstance(entry, dict) or set(entry) != {"resource_type", "resource_id", "pipeline_id"} or entry["resource_type"] not in ("environment", "endpoint") or entry["resource_type"] in requested or entry["pipeline_id"] != pipeline["pipeline_id"]:
                raise ValueError
            requested[entry["resource_type"]] = entry["resource_id"]
        org, project = deployment["organization"], deployment["project"]
        outcomes = []
        if "environment" in requested:
            response = environment_reader(org, project, [deployment["environment"]])
            entries = response.get("environments") if isinstance(response, dict) else None
            if not isinstance(entries, list) or len(entries) != 1 or entries[0].get("status") != "observed":
                outcomes.append({"resource_type": "environment", "status": "unknown"})
            else:
                outcomes.append({"resource_type": "environment", "status": "matched" if str(entries[0].get("environment_id")) == requested["environment"] else "mismatch"})
        if "endpoint" in requested:
            if "tenant_id" not in deployment or "client_id" not in deployment:
                outcomes.append({"resource_type": "endpoint", "status": "unknown"})
            else:
                requirement = {"kind": "service_connection", "name": deployment["identity_reference"], "tenant_id": deployment["tenant_id"], "client_id": deployment["client_id"]}
                response = resource_reader(org, project, [requirement])
                entries = response.get("resources") if isinstance(response, dict) else None
                if not isinstance(entries, list) or len(entries) != 1 or entries[0].get("status") != "observed" or entries[0].get("identity_status") != "matched-unverified" or entries[0].get("service_connection_ready") is not True:
                    outcomes.append({"resource_type": "endpoint", "status": "unknown"})
                else:
                    outcomes.append({"resource_type": "endpoint", "status": "matched" if UUID(entries[0].get("resource_id", "")) == UUID(requested["endpoint"]) else "mismatch"})
        status = "mismatch" if any(item["status"] == "mismatch" for item in outcomes) else "unknown" if any(item["status"] == "unknown" for item in outcomes) else "matched-unverified"
        return {"status": status, "contract_resource_matches": status == "matched-unverified", "resources": outcomes, "checks_and_effective_permissions_verified": False, "deployment_authorized": False}
    except Exception:
        return unknown

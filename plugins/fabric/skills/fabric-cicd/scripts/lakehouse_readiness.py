"""Read one explicitly identified Lakehouse and its SQL endpoint readiness."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from uuid import UUID

sys.dont_write_bytecode = True
from strict_json import loads as strict_loads
from validate_target_contract import validate
from workspace_resolution import _read_fabric


def inspect(workspace_id: object, lakehouse_id: object, contract: object, read_page=_read_fabric) -> dict:
    if validate(contract):
        return {"status": "invalid", "reason": "Target contract is invalid"}
    try:
        workspace = UUID(workspace_id) if isinstance(workspace_id, str) else None
        lakehouse = UUID(lakehouse_id) if isinstance(lakehouse_id, str) else None
        if workspace is None or lakehouse is None or not workspace.int or not lakehouse.int:
            raise ValueError
        selected = contract["target"].get("workspace_id")
        if selected and UUID(selected) != workspace:
            raise ValueError
        selected_lakehouse = contract["target"]["lakehouse"].get("id")
        if selected_lakehouse and UUID(selected_lakehouse) != lakehouse:
            raise ValueError
        item = read_page(f"workspaces/{workspace}/lakehouses/{lakehouse}")
        if not isinstance(item, dict) or UUID(item.get("id", "")) != lakehouse or UUID(item.get("workspaceId", "")) != workspace:
            raise ValueError
        if item.get("type") != "Lakehouse" or item.get("displayName") != contract["target"]["lakehouse"]["name"]:
            return {"status": "incompatible", "reason": "Lakehouse type or name differs from the contract"}
        props = item.get("properties")
        if not isinstance(props, dict):
            raise ValueError
        schema = props.get("defaultSchema")
        if not isinstance(schema, str) or not schema.strip():
            return {"status": "unknown", "reason": "Schema-enabled Lakehouse state is not confirmed"}
        endpoint = props.get("sqlEndpointProperties")
        if not isinstance(endpoint, dict):
            raise ValueError
        endpoint_id = UUID(endpoint.get("id", ""))
        if not endpoint_id.int:
            raise ValueError
        provisioning = endpoint.get("provisioningStatus")
        if provisioning == "Failed":
            return {"status": "incompatible", "reason": "SQL endpoint provisioning failed"}
        if provisioning != "Success":
            return {"status": "unknown", "reason": "SQL endpoint is not confirmed ready"}
        return {"status": "observed-ready", "schema_enabled": True, "endpoint_ready": True, "workspace_binding": "contract-id" if selected else "caller-resolved", "deployment_authorized": False}
    except (ValueError, TypeError, AttributeError):
        return {"status": "unknown", "reason": "Lakehouse or endpoint could not be verified"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect one Lakehouse without deploying or executing workloads")
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--lakehouse-id", required=True)
    parser.add_argument("--contract", type=Path, required=True)
    args = parser.parse_args()
    try:
        contract = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        result = inspect(args.workspace_id, args.lakehouse_id, contract)
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot inspect Lakehouse; check the non-secret target contract.\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "observed-ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())

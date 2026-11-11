"""Opt-in protected client-secret identity and target metadata preflight.

Pipeline protection and evidence provenance must be authenticated separately.
This module never falls back to interactive or developer credentials.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
from strict_json import loads as strict_loads
from uuid import UUID

sys.dont_write_bytecode = True
from target_guard import validate_target
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_target_contract


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_workspace(token: str, workspace: UUID) -> dict:
    request = urllib.request.Request(f"https://api.fabric.microsoft.com/v1/workspaces/{workspace}", headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    opener = urllib.request.build_opener(_NoRedirect())
    with opener.open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError
        return result


def _credential_inputs(contract: object, managed: object, workspace_id: object, environment=None) -> tuple[UUID, UUID, UUID, str]:
    if validate_target_contract(contract) or validate_managed(managed):
        raise ValueError("Target or managed contract is invalid")
    target = contract["target"]["class"]
    if target not in ("test", "prod"):
        raise ValueError("Protected TEST or PROD target is required")
    workspace_map = {name: entry["id"] for name, entry in managed["workspaces"].items()}
    if validate_target(target, workspace_id, workspace_map):
        raise ValueError("Resolved workspace does not match the protected target")
    deployment = contract["deployment"]
    expected = managed["protected_resources"][target]
    if any(deployment[key] != expected[key] for key in ("environment", "identity_reference", "write_guard")):
        raise ValueError("Protected resource references differ from the managed contract")
    selected = contract["target"].get("workspace_id")
    workspace = UUID(workspace_id)
    if selected and UUID(selected) != workspace:
        raise ValueError("Selected workspace differs from target")
    expected_tenant, expected_client = UUID(deployment["tenant_id"]), UUID(deployment["client_id"])
    values = os.environ if environment is None else environment
    tenant = values.get("FABRIC_TENANT_ID")
    client = values.get("FABRIC_APP_ID")
    secret = values.get("FABRIC_APP_SECRET")
    if not isinstance(secret, str) or not secret.strip() or UUID(tenant) != expected_tenant or UUID(client) != expected_client:
        raise ValueError("Protected identity is unavailable or differs from the contract")
    return workspace, expected_tenant, expected_client, secret


def inspect(contract: object, managed: object, workspace_id: object, *, environment=None, credential_factory=None, read_workspace=_read_workspace) -> dict:
    credential = None
    try:
        workspace, expected_tenant, expected_client, secret = _credential_inputs(contract, managed, workspace_id, environment)
        if credential_factory is None:
            from azure.identity import ClientSecretCredential
            credential_factory = ClientSecretCredential
        credential = credential_factory(tenant_id=str(expected_tenant), client_id=str(expected_client), client_secret=secret)
        access = credential.get_token("https://api.fabric.microsoft.com/.default")
        if not isinstance(access.token, str) or not access.token:
            raise ValueError
        item = read_workspace(access.token, workspace)
        if not isinstance(item, dict) or UUID(item.get("id", "")) != workspace or item.get("type") != "Workspace":
            raise ValueError
    except Exception:
        # Libraries and HTTP servers can include secrets in exception text.
        return {"status": "blocked", "reason": "Protected identity or workspace metadata could not be verified"}
    finally:
        if credential is not None:
            try:
                credential.close()
            except Exception:
                pass
    return {"status": "authenticated-read-unverified", "pipeline_protection_verified": False, "target_write_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Explicitly inspect a protected TEST or PROD identity without writes")
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--workspace-id", required=True)
    args = parser.parse_args()
    try:
        contract = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
        result = inspect(contract, managed, args.workspace_id)
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot read non-secret identity contracts.\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "authenticated-read-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Review and explicitly create or reuse a named rehearsal workspace."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path
from uuid import UUID

sys.dont_write_bytecode = True
from capacity_readiness import inspect as inspect_capacity
from scan_sources import contains_secret
from strict_json import loads as strict_loads
from target_guard import validate_target
from target_scope import matches as matches_scope
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_contract
from workspace_resolution import _NoRedirect, resolve_id, resolve_name, tenant_inventory


def _hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def plan(contract: object, managed: object, *, inventory_reader=tenant_inventory, capacity_reader=inspect_capacity) -> dict:
    """Resolve name and capacity without assuming limited visibility proves absence."""
    blocked = {"status": "blocked", "external_writes": False, "deployment_authorized": False}
    try:
        if validate_contract(contract) or validate_managed(managed) or any(contains_secret(json.dumps(value, sort_keys=True, ensure_ascii=True)) for value in (contract, managed)):
            raise ValueError
        target = contract["target"]
        if target["class"] != "rehearsal" or not target.get("workspace_name") or target.get("workspace_id") or not target.get("capacity_id"):
            raise ValueError
        if contract["source"]["branch"] != managed["dev_git"]["branch"] or contract["source"]["source_root"].replace("\\", "/").strip("/") != managed["source_root"].replace("\\", "/").strip("/") or not matches_scope(contract, managed):
            raise ValueError
        capacity = UUID(target["capacity_id"])
        if not capacity.int:
            raise ValueError
        capacity_state = capacity_reader(str(capacity))
        inventory = inventory_reader()
        if not isinstance(capacity_state, dict) or capacity_state.get("status") != "observed-active" or not isinstance(inventory, dict) or inventory.get("status") != "complete" or inventory.get("scope") != "tenant":
            raise ValueError
        resolution = resolve_name(inventory.get("pages"), target["workspace_name"], complete=True, scope="tenant", capacity_id=str(capacity))
        if resolution.get("status") not in ("existing", "absent"):
            raise ValueError
        workspace_id = resolution.get("workspace_id")
        if workspace_id and validate_target("rehearsal", workspace_id, {name: entry["id"] for name, entry in managed["workspaces"].items()}):
            raise ValueError
        return {"version": 1, "status": "planned-unverified", "target_class": "rehearsal", "workspace_name": target["workspace_name"], "workspace_id": workspace_id, "capacity_id": str(capacity), "write_guard": contract["deployment"]["write_guard"], "action": "reuse" if workspace_id else "create", "target_contract_sha256": _hash(contract), "managed_contract_sha256": _hash(managed), "read_identity_capacity_access_only": True, "external_writes": False, "deployment_authorized": False}
    except Exception:
        return {**blocked, "reason": "Workspace name, capacity or complete tenant inventory could not be verified"}


def _write(reviewed: dict) -> str:
    token = os.environ.get("FABRIC_WRITE_TOKEN", "")
    name, capacity = reviewed["workspace_name"], UUID(reviewed["capacity_id"])
    if not token or any(c.isspace() for c in token) or not isinstance(name, str) or not name.strip() or len(name) > 256 or not capacity.int:
        raise ValueError
    payload = json.dumps({"displayName": name, "capacityId": str(capacity)}).encode()
    request = urllib.request.Request("https://api.fabric.microsoft.com/v1/workspaces", data=payload, headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 201:
            raise ValueError
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        body = strict_loads(raw)
    if not isinstance(body, dict) or body.get("displayName") != name or body.get("type") != "Workspace":
        raise ValueError
    workspace = UUID(body.get("id", ""))
    if not workspace.int:
        raise ValueError
    return str(workspace)


def apply(contract: object, managed: object, reviewed: object, *, confirmed: bool, planner=plan, writer=_write, workspace_reader=resolve_id, environment=None) -> dict:
    if confirmed is not True or not isinstance(reviewed, dict) or reviewed.get("status") != "planned-unverified":
        return {"status": "blocked", "reason": "An explicitly confirmed reviewed plan is required", "external_write_attempted": False}
    current = planner(contract, managed)
    if current != reviewed:
        return {"status": "blocked", "reason": "Workspace plan is stale or no longer matches", "external_write_attempted": False}
    if current["action"] == "reuse":
        return {"status": "existing-unverified", "workspace_id": current["workspace_id"], "review_sha256": _hash(current), "external_write_attempted": False, "deployment_authorized": False}
    values = os.environ if environment is None else environment
    if not hasattr(values, "get") or values.get(current["write_guard"]) != "true":
        return {"status": "blocked", "reason": "Target-specific write guard is not enabled", "external_write_attempted": False}
    try:
        workspace_id = writer(current)
        workspace = UUID(workspace_id)
        if not workspace.int or validate_target("rehearsal", str(workspace), {name: entry["id"] for name, entry in managed["workspaces"].items()}):
            raise ValueError
    except Exception:
        return {"status": "unknown", "reason": "Workspace creation may have succeeded; inspect the tenant before retrying", "review_sha256": _hash(current), "external_write_attempted": True, "deployment_authorized": False}
    try:
        after = workspace_reader(str(workspace), current["capacity_id"])
        if not isinstance(after, dict) or after.get("status") != "existing" or UUID(after.get("workspace_id", "")) != workspace:
            raise ValueError
    except Exception:
        return {"status": "unknown", "reason": "Workspace was returned but capacity readback is unavailable; inspect before retrying", "workspace_id": str(workspace), "review_sha256": _hash(current), "external_write_attempted": True, "deployment_authorized": False}
    return {"status": "created-readback-unverified", "workspace_id": str(workspace), "review_sha256": _hash(current), "external_write_attempted": True, "identity_and_roles_verified": False, "deployment_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or explicitly create one named rehearsal workspace")
    parser.add_argument("mode", choices=("plan", "save-plan", "apply"))
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reviewed", type=Path)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None) or (args.mode == "apply") != (args.reviewed is not None) or args.confirm != (args.mode == "apply"):
        parser.error("save-plan requires --output; apply requires --reviewed and --confirm")
    try:
        paths = (args.contract, args.managed_contract) + ((args.reviewed,) if args.reviewed else ())
        if any(path.stat().st_size > 1024 * 1024 for path in paths):
            raise ValueError
        contract, managed = (strict_loads(path.read_text(encoding="utf-8-sig")) for path in paths[:2])
        if args.mode == "apply":
            report = apply(contract, managed, strict_loads(args.reviewed.read_text(encoding="utf-8-sig")), confirmed=True)
        else:
            report = plan(contract, managed)
            if args.mode == "save-plan":
                if report["status"] != "planned-unverified":
                    raise ValueError
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(report, stream, indent=2, sort_keys=True)
                    stream.write("\n")
                print(json.dumps({"status": "saved", "external_writes": False}))
                return 0
        print(json.dumps(report, sort_keys=True))
        return 0 if report["status"] in ("planned-unverified", "existing-unverified", "created-readback-unverified") else 1
    except (OSError, UnicodeError, ValueError, TypeError):
        parser.exit(1, "Cannot read or save the selected non-secret workspace inputs.\n")


if __name__ == "__main__":
    raise SystemExit(main())

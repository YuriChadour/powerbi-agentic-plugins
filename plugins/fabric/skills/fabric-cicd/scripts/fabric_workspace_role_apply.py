"""Review and explicitly add one approved direct workspace role assignment."""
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
from scan_sources import contains_secret
from strict_json import loads as strict_loads
from target_guard import validate_target
from target_scope import matches as matches_scope
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_contract
from workspace_resolution import _NoRedirect, resolve_id
from workspace_roles import inspect as inspect_roles
from write_guard import inspect as inspect_guard


def _hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def plan(contract: object, managed: object, workspace_id: object, identity_id: object, *, workspace_reader=resolve_id, role_reader=inspect_roles) -> dict:
    """Inspect one explicitly selected principal and target without changing them."""
    blocked = {"status": "blocked", "external_writes": False, "deployment_authorized": False}
    try:
        if validate_contract(contract) or validate_managed(managed) or any(contains_secret(json.dumps(value, sort_keys=True, ensure_ascii=True)) for value in (contract, managed)):
            raise ValueError
        workspace, principal = UUID(workspace_id), UUID(identity_id)
        if not workspace.int or not principal.int or UUID(contract["target"].get("workspace_id", "")) != workspace:
            raise ValueError
        ids = {name: value["id"] for name, value in managed["workspaces"].items()}
        target_class = contract["target"]["class"]
        if validate_target(target_class, str(workspace), ids) or contract["source"]["branch"] != managed["dev_git"]["branch"] or contract["source"]["source_root"].replace("\\", "/").strip("/") != managed["source_root"].replace("\\", "/").strip("/") or not matches_scope(contract, managed):
            raise ValueError
        if target_class in ("test", "prod") and any(contract["deployment"][key] != managed["protected_resources"][target_class][key] for key in ("environment", "identity_reference", "write_guard")):
            raise ValueError
        matches = [(index, item) for index, item in enumerate(contract["identities"], 1) if UUID(item["object_id"]) == principal]
        if len(matches) != 1:
            raise ValueError
        index, selected = matches[0]
        if selected.get("principal_type") not in ("User", "ServicePrincipal", "Group", "ServicePrincipalProfile"):
            raise ValueError
        target = workspace_reader(str(workspace), contract["target"].get("capacity_id"))
        roles = role_reader(str(workspace), contract)
        if not isinstance(target, dict) or target.get("status") != "existing" or UUID(target.get("workspace_id", "")) != workspace or not isinstance(roles, dict) or roles.get("status") != "observed" or not isinstance(roles.get("direct_assignments"), list):
            raise ValueError
        entries = [entry for entry in roles["direct_assignments"] if isinstance(entry, dict) and entry.get("identity_index") == index]
        if len(entries) != 1 or entries[0].get("status") not in ("matched", "not-directly-assigned"):
            raise ValueError
        action = "unchanged" if entries[0]["status"] == "matched" else "add-direct-assignment"
        return {"version": 1, "status": "planned-unverified", "target_class": target_class, "workspace_id": str(workspace), "principal_id": str(principal), "principal_type": selected["principal_type"], "role": selected["role"], "action": action, "target_contract_sha256": _hash(contract), "managed_contract_sha256": _hash(managed), "effective_access_verified": False, "write_guard_required": True, "external_writes": False, "deployment_authorized": False}
    except Exception:
        return {**blocked, "reason": "Selected target, direct role or principal could not be matched"}


def _write(reviewed: dict) -> None:
    token = os.environ.get("FABRIC_WRITE_TOKEN", "")
    if not token or any(c.isspace() for c in token):
        raise ValueError
    workspace, principal = UUID(reviewed["workspace_id"]), UUID(reviewed["principal_id"])
    kind, role = reviewed["principal_type"], reviewed["role"]
    if not workspace.int or not principal.int or kind not in ("User", "ServicePrincipal", "Group", "ServicePrincipalProfile") or role not in ("Admin", "Member", "Contributor", "Viewer"):
        raise ValueError
    payload = json.dumps({"principal": {"id": str(principal), "type": kind}, "role": role}).encode()
    request = urllib.request.Request(f"https://api.fabric.microsoft.com/v1/workspaces/{workspace}/roleAssignments", data=payload, headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 201:
            raise ValueError
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        body = strict_loads(raw)
    if not isinstance(body, dict) or not isinstance(body.get("principal"), dict) or UUID(body["principal"].get("id", "")) != principal or body["principal"].get("type") != kind or body.get("role") != role:
        raise ValueError


def apply(contract: object, managed: object, workspace_id: object, identity_id: object, reviewed: object, *, confirmed: bool, planner=plan, guard=inspect_guard, writer=_write) -> dict:
    if confirmed is not True or not isinstance(reviewed, dict) or reviewed.get("status") != "planned-unverified":
        return {"status": "blocked", "reason": "An explicitly confirmed reviewed plan is required", "external_write_attempted": False}
    current = planner(contract, managed, workspace_id, identity_id)
    if current != reviewed:
        return {"status": "blocked", "reason": "Direct role plan is stale or no longer matches", "external_write_attempted": False}
    if current["action"] == "unchanged":
        return {"status": "unchanged", "review_sha256": _hash(current), "external_write_attempted": False, "deployment_authorized": False}
    if guard(contract, managed, workspace_id).get("status") != "guard-present-unverified":
        return {"status": "blocked", "reason": "Target-specific write guard is missing or mismatched", "external_write_attempted": False}
    try:
        writer(current)
    except Exception:
        return {"status": "unknown", "reason": "Role write may have succeeded; inspect the workspace before retrying", "review_sha256": _hash(current), "external_write_attempted": True, "deployment_authorized": False}
    try:
        after = planner(contract, managed, workspace_id, identity_id)
        if not isinstance(after, dict) or after.get("status") != "planned-unverified" or after.get("action") != "unchanged" or any(after.get(key) != current.get(key) for key in ("target_class", "workspace_id", "principal_id", "principal_type", "role", "target_contract_sha256", "managed_contract_sha256")):
            raise ValueError
    except Exception:
        return {"status": "unknown", "reason": "Role write was attempted but exact readback could not be verified", "review_sha256": _hash(current), "external_write_attempted": True, "deployment_authorized": False}
    return {"status": "applied-readback-unverified", "review_sha256": _hash(current), "external_write_attempted": True, "effective_access_verified": False, "deployment_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or explicitly add one direct Fabric workspace role")
    parser.add_argument("mode", choices=("plan", "save-plan", "apply"))
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--identity-id", required=True)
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
            report = apply(contract, managed, args.workspace_id, args.identity_id, strict_loads(args.reviewed.read_text(encoding="utf-8-sig")), confirmed=True)
        else:
            report = plan(contract, managed, args.workspace_id, args.identity_id)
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
        parser.exit(1, "Cannot read or save the selected non-secret role inputs.\n")


if __name__ == "__main__":
    raise SystemExit(main())

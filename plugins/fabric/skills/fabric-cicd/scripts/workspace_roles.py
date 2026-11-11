"""Inspect selected direct workspace role assignments without modifying Fabric."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from strict_json import loads as strict_loads
from validate_target_contract import validate
from workspace_resolution import _read_fabric


def inspect(workspace_id: object, contract: object, read_page=_read_fabric) -> dict:
    if validate(contract):
        return {"status": "invalid", "reason": "Target contract is invalid"}
    try:
        workspace = UUID(workspace_id) if isinstance(workspace_id, str) else None
        if workspace is None or not workspace.int:
            raise ValueError
        selected_id = contract["target"].get("workspace_id")
        if selected_id and UUID(selected_id) != workspace:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "invalid", "reason": "Workspace identity is invalid or differs from the contract"}
    required = {UUID(item["object_id"]): (item["role"], item.get("principal_type")) for item in contract["identities"]}
    found = {}
    endpoint = f"workspaces/{workspace}/roleAssignments"
    seen = set()
    try:
        for _ in range(1000):
            page = read_page(endpoint)
            if not isinstance(page, dict) or not isinstance(page.get("value"), list):
                raise ValueError
            for entry in page["value"]:
                if not isinstance(entry, dict) or not isinstance(entry.get("principal"), dict):
                    raise ValueError
                principal = entry["principal"]
                if principal.get("type") == "EntireTenant":
                    continue
                identifier = UUID(principal.get("id", ""))
                if identifier in required:
                    if identifier in found or principal.get("type") not in ("User", "ServicePrincipal", "Group", "ServicePrincipalProfile") or not isinstance(entry.get("role"), str):
                        raise ValueError
                    found[identifier] = {"role": entry["role"], "principal_type": principal["type"]}
            token, uri = page.get("continuationToken"), page.get("continuationUri")
            if not token and not uri:
                checks = []
                for index, (identifier, (role, expected_type)) in enumerate(required.items(), 1):
                    item = found.get(identifier)
                    status = "not-directly-assigned" if item is None else "matched" if item["role"] == role and (expected_type is None or item["principal_type"] == expected_type) else "mismatch"
                    checks.append({"identity_index": index, "status": status, "principal_type": item["principal_type"] if item else "unknown"})
                return {"status": "observed", "direct_assignments": checks, "effective_access_verified": False}
            if not isinstance(token, str) or not token or token in seen:
                raise ValueError
            seen.add(token)
            if uri:
                if not isinstance(uri, str):
                    raise ValueError
                parsed = urlsplit(uri)
                query = parse_qs(parsed.query, keep_blank_values=True)
                if parsed.scheme != "https" or parsed.netloc.lower() != "api.fabric.microsoft.com" or parsed.path != f"/v1/workspaces/{workspace}/roleAssignments" or parsed.fragment or set(query) != {"continuationToken"} or query["continuationToken"] != [unquote(token)]:
                    raise ValueError
                endpoint = f"workspaces/{workspace}/roleAssignments?" + parsed.query
            else:
                if "%" in token:
                    raise ValueError
                endpoint = f"workspaces/{workspace}/roleAssignments?" + urlencode({"continuationToken": token})
    except (ValueError, TypeError, KeyError, AttributeError):
        return {"status": "unknown", "reason": "Direct role assignments could not be read completely"}
    return {"status": "unknown", "reason": "Direct role assignment inventory exceeded the page limit"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read direct workspace assignments for approved contract identities")
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--contract", type=Path, required=True)
    args = parser.parse_args()
    try:
        contract = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        result = inspect(args.workspace_id, contract)
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot inspect roles; check the non-secret target contract.\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "observed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

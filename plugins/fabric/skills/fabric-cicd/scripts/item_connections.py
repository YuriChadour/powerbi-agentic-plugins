"""Inspect explicit managed-item connections without exposing endpoint details."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from strict_json import loads as strict_loads
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_target
from workspace_resolution import _read_fabric


def inspect(workspace_id: object, item_id: object, logical_id: object, contract: object, managed: object, read_page=_read_fabric) -> dict:
    if validate_target(contract) or validate_managed(managed):
        return {"status": "invalid", "reason": "Target or managed contract is invalid"}
    if "connections" not in contract:
        return {"status": "unknown", "reason": "Approved connection IDs were not supplied"}
    try:
        workspace, item, logical = UUID(workspace_id), UUID(item_id), UUID(logical_id)
        if not workspace.int or not item.int or not logical.int:
            raise ValueError
        selected_workspace = contract["target"].get("workspace_id")
        if selected_workspace and UUID(selected_workspace) != workspace:
            raise ValueError
        candidates = [entry for entry in managed["managed_items"] if UUID(entry["logical_id"]) == logical]
        if len(candidates) != 1:
            raise ValueError
        candidate = candidates[0]
        target_items = [entry for entry in contract["managed_items"] if entry["path"].replace("\\", "/") == candidate["path"].replace("\\", "/") and entry["type"] == candidate["type"]]
        if len(target_items) != 1:
            raise ValueError
        actual = read_page(f"workspaces/{workspace}/items/{item}")
        if not isinstance(actual, dict) or UUID(actual.get("id", "")) != item or UUID(actual.get("workspaceId", "")) != workspace or UUID(actual.get("logicalId", "")) != logical or actual.get("type") != candidate["type"]:
            raise ValueError
        allowed = {UUID(value) for value in contract["connections"]}
        endpoint = f"workspaces/{workspace}/items/{item}/connections"
        seen_tokens, seen_ids = set(), set()
        unknown = False
        for _ in range(1000):
            page = read_page(endpoint)
            if not isinstance(page, dict) or not isinstance(page.get("value"), list):
                raise ValueError
            for entry in page["value"]:
                if not isinstance(entry, dict):
                    raise ValueError
                if not entry.get("id"):
                    unknown = True
                    continue
                identifier = UUID(entry["id"])
                if not identifier.int or identifier in seen_ids:
                    raise ValueError
                seen_ids.add(identifier)
            token, uri = page.get("continuationToken"), page.get("continuationUri")
            if not token and not uri:
                if seen_ids - allowed:
                    return {"status": "mismatch", "reason": "An observed connection is not approved", "deployment_authorized": False}
                if unknown:
                    return {"status": "unknown", "reason": "An observed connection has no resolvable ID"}
                return {"status": "observed-approved-subset", "connection_count": len(seen_ids), "complete_binding_coverage_verified": False, "deployment_authorized": False}
            if not isinstance(token, str) or not token or token in seen_tokens:
                raise ValueError
            seen_tokens.add(token)
            if uri:
                if not isinstance(uri, str):
                    raise ValueError
                parsed = urlsplit(uri)
                query = parse_qs(parsed.query, keep_blank_values=True)
                if parsed.scheme != "https" or parsed.netloc.lower() != "api.fabric.microsoft.com" or parsed.path != f"/v1/workspaces/{workspace}/items/{item}/connections" or parsed.fragment or set(query) != {"continuationToken"} or query["continuationToken"] != [unquote(token)]:
                    raise ValueError
                endpoint = f"workspaces/{workspace}/items/{item}/connections?" + parsed.query
            else:
                if "%" in token:
                    raise ValueError
                endpoint = f"workspaces/{workspace}/items/{item}/connections?" + urlencode({"continuationToken": token})
    except (ValueError, TypeError, KeyError, AttributeError):
        return {"status": "unknown", "reason": "Item identity or connections could not be verified completely"}
    return {"status": "unknown", "reason": "Item connections exceeded the page limit"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect connections for one explicitly selected managed item")
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--item-id", required=True)
    parser.add_argument("--logical-id", required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    args = parser.parse_args()
    try:
        target = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
        result = inspect(args.workspace_id, args.item_id, args.logical_id, target, managed)
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot inspect item connections; check the non-secret contracts.\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "observed-approved-subset" else 1


if __name__ == "__main__":
    raise SystemExit(main())

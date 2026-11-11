"""Find possible target collisions for one snapshot-declared managed item."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from managed_item_link import source_details
from strict_json import loads as strict_loads
from workspace_resolution import _read_fabric


def inspect(data: bytes, digest: str, target: object, managed: object, item_path: object, *, read_page=_read_fabric) -> dict:
    """List target items completely without treating an unseen name as absent."""
    result = {"absence_proven": False, "ownership_verified": False, "deployment_authorized": False}
    try:
        source = source_details(data, digest, target, managed, item_path)
        workspace = UUID(source["workspace_id"])
        logical = UUID(source["source_logical_id"])
        endpoint = f"workspaces/{workspace}/items"
        seen_tokens, ids, candidates = set(), set(), []
        for _ in range(1000):
            page = read_page(endpoint)
            if not isinstance(page, dict) or not isinstance(page.get("value"), list):
                raise ValueError
            for item in page["value"]:
                if not isinstance(item, dict) or not isinstance(item.get("displayName"), str) or not isinstance(item.get("type"), str):
                    raise ValueError
                item_id = UUID(item.get("id", ""))
                if not item_id.int or item_id in ids or UUID(item.get("workspaceId", "")) != workspace:
                    raise ValueError
                ids.add(item_id)
                if item["displayName"].casefold() == source["display_name"].casefold():
                    candidates.append(item)
            token, uri = page.get("continuationToken"), page.get("continuationUri")
            if not token and not uri:
                if len(candidates) > 1:
                    return {**result, "status": "ambiguous"}
                if not candidates:
                    return {**result, "status": "not-observed"}
                item = candidates[0]
                if item["displayName"] != source["display_name"] or item["type"] != source["item_type"] or "logicalId" not in item:
                    return {**result, "status": "conflict"}
                actual = item["logicalId"]
                if actual is not None and UUID(actual) != logical:
                    return {**result, "status": "conflict"}
                return {**result, "status": "candidate-unverified", "item_id": str(UUID(item["id"])), "logical_identity": "unassigned" if actual is None else "matched-unverified"}
            if not isinstance(token, str) or not token or token in seen_tokens:
                raise ValueError
            seen_tokens.add(token)
            if uri:
                if not isinstance(uri, str):
                    raise ValueError
                parsed = urlsplit(uri)
                query = parse_qs(parsed.query, keep_blank_values=True)
                if parsed.scheme != "https" or parsed.netloc.lower() != "api.fabric.microsoft.com" or parsed.path != f"/v1/workspaces/{workspace}/items" or parsed.fragment or set(query) != {"continuationToken"} or query["continuationToken"] != [unquote(token)]:
                    raise ValueError
                endpoint = f"workspaces/{workspace}/items?" + parsed.query
            else:
                if "%" in token:
                    raise ValueError
                endpoint = f"workspaces/{workspace}/items?" + urlencode({"continuationToken": token})
    except Exception:
        pass
    return {**result, "status": "unknown", "reason": "Source or complete target inventory could not be inspected"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read possible target item collisions without adopting or creating them")
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--item-path", required=True)
    args = parser.parse_args()
    try:
        from release_artifact import MAX_TOTAL
        if any(path.stat().st_size > 1024 * 1024 for path in (args.contract, args.managed_contract)) or args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024:
            raise ValueError
        target = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
        report = inspect(args.artifact.read_bytes(), args.digest, target, managed, args.item_path)
    except (OSError, UnicodeError, ValueError, TypeError):
        parser.exit(1, "Cannot read the selected item inspection inputs.\n")
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] in ("candidate-unverified", "not-observed") else 1


if __name__ == "__main__":
    raise System.exit(main())

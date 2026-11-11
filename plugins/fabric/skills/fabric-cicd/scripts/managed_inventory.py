"""Read managed item identities from a resolved Fabric workspace without writes."""
from __future__ import annotations

import sys
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from validate_managed_items import validate
from workspace_resolution import _read_fabric


def inspect(workspace_id: object, manifest: object, read_page=_read_fabric, *, target=None, links=None, artifact=None, digest=None) -> dict:
    if validate(manifest):
        return {"status": "invalid", "reason": "Managed-item contract is invalid"}
    try:
        workspace = UUID(workspace_id) if isinstance(workspace_id, str) else None
        if workspace is None or not workspace.int:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "invalid", "reason": "Workspace identity is invalid"}
    link_by_item, link_by_logical = {}, {}
    if links is not None:
        try:
            from managed_item_link import inspect as inspect_link
            if not isinstance(links, list) or not links or not isinstance(artifact, bytes) or not isinstance(digest, str):
                raise ValueError
            for link in links:
                if inspect_link(artifact, digest, target, manifest, link).get("status") != "consistent-unverified" or UUID(link["workspace_id"]) != workspace:
                    raise ValueError
                item_id, logical_id = UUID(link["item_id"]), UUID(link["source_logical_id"])
                if item_id in link_by_item or logical_id in link_by_logical:
                    raise ValueError
                link_by_item[item_id] = link
                link_by_logical[logical_id] = link
            normalize = lambda value: value.replace("\\", "/").strip("/")
            paths = {normalize(item["path"]) for item in target["managed_items"]}
            chosen = [item for item in manifest["managed_items"] if normalize(item["path"]) in paths]
        except (ValueError, TypeError, KeyError, AttributeError):
            return {"status": "invalid", "reason": "Explicit snapshot-bound item links are invalid", "deployment_authorized": False}
    else:
        if target is not None or artifact is not None or digest is not None:
            return {"status": "invalid", "reason": "Item-link inputs must be supplied together", "deployment_authorized": False}
        chosen = manifest["managed_items"]
    selected = {UUID(item["logical_id"]): item["type"] for item in chosen}
    observed, seen_ids, seen_tokens = {}, set(), set()
    endpoint = f"workspaces/{workspace}/items"
    try:
        for _ in range(1000):
            page = read_page(endpoint)
            if not isinstance(page, dict) or not isinstance(page.get("value"), list):
                raise ValueError
            for item in page["value"]:
                if not isinstance(item, dict) or not isinstance(item.get("type"), str):
                    raise ValueError
                item_id = UUID(item.get("id", ""))
                if not item_id.int or item_id in seen_ids or UUID(item.get("workspaceId", "")) != workspace:
                    raise ValueError
                seen_ids.add(item_id)
                raw_logical = item.get("logicalId")
                link = link_by_item.get(item_id)
                if link is not None and "logicalId" not in item:
                    raise ValueError
                if raw_logical is None:
                    if link is None:
                        continue
                    logical_id = UUID(link["source_logical_id"])
                else:
                    logical_id = UUID(raw_logical)
                    if link is not None and logical_id != UUID(link["source_logical_id"]):
                        raise ValueError
                if not logical_id.int:
                    raise ValueError
                if logical_id in selected:
                    expected_link = link_by_logical.get(logical_id)
                    if expected_link is not None and (link is None or item_id != UUID(expected_link["item_id"])):
                        raise ValueError
                    if logical_id in observed:
                        raise ValueError
                    observed[logical_id] = {"type": item["type"], "item_id": str(item_id), "link": link is not None, "name_matches": link is None or item.get("displayName") == link["display_name"]}
            token, uri = page.get("continuationToken"), page.get("continuationUri")
            if not token and not uri:
                checks = []
                for index, (identifier, kind) in enumerate(selected.items(), 1):
                    item = observed.get(identifier)
                    status = "not-observed" if item is None else "mismatch" if item["type"] != kind or not item["name_matches"] else "matched-link-unverified" if item["link"] else "matched"
                    check = {"item_index": index, "status": status}
                    if status in ("matched", "matched-link-unverified"):
                        check["item_id"] = item["item_id"]
                    checks.append(check)
                result = {"status": "observed", "managed_items": checks, "absence_proven": False, "deployment_authorized": False}
                if links is not None:
                    result["link_provenance_verified"] = False
                return result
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
    except (ValueError, TypeError, KeyError, AttributeError):
        return {"status": "unknown", "reason": "Workspace item inventory could not be read completely"}
    return {"status": "unknown", "reason": "Workspace item inventory exceeded the page limit"}

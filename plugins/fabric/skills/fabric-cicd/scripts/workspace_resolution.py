"""Fail-closed workspace selection from a complete, explicitly scoped inventory."""
from __future__ import annotations

import json
import os
import re
import urllib.request
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from uuid import UUID


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_fabric(endpoint: str) -> dict:
    """Use only a caller-supplied read token; never invoke a credential cache."""
    try:
        if not isinstance(endpoint, str) or len(endpoint) > 4096:
            raise ValueError
        parsed = urlsplit(endpoint)
        item = r"[0-9a-fA-F-]{36}"
        pattern = rf"(?:admin/workspaces|workspaces/{item}(?:/git/connection|/roleAssignments|/items(?:/{item}(?:/connections)?)?|/lakehouses/{item})?)"
        if parsed.scheme or parsed.netloc or parsed.fragment or not re.fullmatch(pattern, parsed.path):
            raise ValueError
        query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True) if parsed.query else {}
        if set(query) - {"state", "continuationToken"} or any(len(values) != 1 for values in query.values()) or ("state" in query and query["state"] != ["Active"]):
            raise ValueError
        token = os.environ.get("FABRIC_READ_TOKEN", "")
        if not token or any(char.isspace() for char in token):
            raise ValueError
        request = urllib.request.Request("https://api.fabric.microsoft.com/v1/" + endpoint, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
        with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
            if response.status != 200:
                raise ValueError
            raw = response.read(5 * 1024 * 1024 + 1)
            if len(raw) > 5 * 1024 * 1024:
                raise ValueError
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError
        return payload
    except Exception:
        raise ValueError("Fabric workspace inventory is unavailable") from None


def tenant_inventory(read_page=_read_fabric) -> dict:
    """Read all active tenant workspaces; never trust arbitrary continuation URLs."""
    endpoint = "admin/workspaces?state=Active"
    pages = []
    seen = set()
    try:
        for _ in range(1000):
            response = read_page(endpoint)
            if not isinstance(response, dict) or not isinstance(response.get("workspaces"), list):
                raise ValueError
            normalized = []
            for item in response["workspaces"]:
                if not isinstance(item, dict):
                    raise ValueError
                normalized.append({"id": item.get("id"), "displayName": item.get("name"), "type": item.get("type"), "capacityId": item.get("capacityId")})
            pages.append(normalized)
            token = response.get("continuationToken")
            uri = response.get("continuationUri")
            if not token and not uri:
                return {"status": "complete", "pages": pages, "scope": "tenant"}
            if not isinstance(token, str) or not token or token in seen:
                raise ValueError
            seen.add(token)
            if uri:
                if not isinstance(uri, str):
                    raise ValueError
                parsed = urlsplit(uri)
                query = parse_qs(parsed.query, keep_blank_values=True)
                if parsed.scheme != "https" or parsed.netloc.lower() != "api.fabric.microsoft.com" or parsed.path != "/v1/admin/workspaces" or parsed.fragment or set(query) - {"continuationToken", "state"} or query.get("continuationToken") != [unquote(token)] or ("state" in query and query["state"] != ["Active"]):
                    raise ValueError
                endpoint = "admin/workspaces?" + parsed.query
            else:
                # A percent-escaped token must be accompanied by its canonical URI.
                if "%" in token:
                    raise ValueError
                endpoint = "admin/workspaces?" + urlencode({"state": "Active", "continuationToken": token})
    except (ValueError, TypeError, KeyError):
        return {"status": "unknown", "reason": "Tenant workspace inventory could not be read completely"}
    return {"status": "unknown", "reason": "Tenant workspace inventory exceeded the page limit"}


def resolve_id(workspace_id: object, capacity_id: object = None, read_page=_read_fabric) -> dict:
    try:
        selected = UUID(workspace_id) if isinstance(workspace_id, str) else None
        if selected is None or not selected.int:
            raise ValueError
        expected_capacity = UUID(capacity_id) if capacity_id is not None else None
        if expected_capacity is not None and not expected_capacity.int:
            raise ValueError
        item = read_page(f"workspaces/{selected}")
        if not isinstance(item, dict) or UUID(item.get("id", "")) != selected:
            raise ValueError
        if item.get("type") != "Workspace":
            return {"status": "incompatible", "reason": "The selected target is not a standard workspace"}
        if expected_capacity is not None and UUID(item.get("capacityId", "")) != expected_capacity:
            return {"status": "incompatible", "reason": "The selected target is on a different capacity"}
        return {"status": "existing", "workspace_id": str(selected)}
    except (ValueError, TypeError, AttributeError):
        return {"status": "unknown", "reason": "Selected workspace or capacity could not be verified"}


def resolve_name(pages: object, name: object, *, complete: bool, scope: str, capacity_id: object = None) -> dict:
    """Resolve a name from a trusted inventory; never treats limited visibility as absence.

    `scope` is provenance supplied by the caller: `tenant` is valid only for an
    authenticated, tenant-wide authoritative enumeration. This function does
    not authenticate the inventory or call Fabric.
    """
    if not isinstance(name, str) or not name.strip() or scope not in ("tenant", "accessible") or type(complete) is not bool:
        return {"status": "invalid", "reason": "Workspace selector or inventory provenance is invalid"}
    if not isinstance(pages, list) or not pages or any(not isinstance(page, list) for page in pages):
        return {"status": "invalid", "reason": "Workspace inventory is malformed"}
    try:
        expected_capacity = UUID(capacity_id) if capacity_id is not None else None
        if expected_capacity is not None and not expected_capacity.int:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "invalid", "reason": "Capacity identity is invalid"}
    if not complete:
        return {"status": "unknown", "reason": "Workspace inventory pagination is incomplete"}
    if scope != "tenant":
        return {"status": "unknown", "reason": "Accessible workspaces do not prove tenant-wide name uniqueness or absence"}
    seen = set()
    matches = []
    for page in pages:
        for item in page:
            if not isinstance(item, dict) or not isinstance(item.get("displayName"), str) or not isinstance(item.get("id"), str):
                return {"status": "unknown", "reason": "Workspace inventory contains malformed entries"}
            try:
                identifier = UUID(item["id"])
                if not identifier.int or identifier in seen:
                    raise ValueError
            except ValueError:
                return {"status": "unknown", "reason": "Workspace inventory contains invalid or duplicate IDs"}
            seen.add(identifier)
            if item["displayName"].casefold() == name.casefold():
                matches.append((identifier, item))
    if len(matches) > 1:
        return {"status": "ambiguous", "reason": "More than one workspace matches the selected name"}
    if not matches:
        return {"status": "absent", "reason": "No matching active workspace in the complete tenant inventory"}
    identifier, item = matches[0]
    if item.get("type") != "Workspace":
        return {"status": "incompatible", "reason": "The matching item is not a standard workspace"}
    if expected_capacity is not None:
        try:
            if UUID(item.get("capacityId", "")) != expected_capacity:
                return {"status": "incompatible", "reason": "The workspace capacity does not match the approved capacity"}
        except (ValueError, TypeError, AttributeError):
            return {"status": "unknown", "reason": "The workspace capacity could not be verified"}
    return {"status": "existing", "workspace_id": str(identifier)}

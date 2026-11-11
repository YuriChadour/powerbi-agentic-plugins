"""Read a selected Fabric capacity's status without modifying the service."""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from strict_json import loads as strict_loads
from workspace_resolution import _NoRedirect


def _read(endpoint: str) -> dict:
    parsed = urlsplit(endpoint)
    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True) if parsed.query else {}
    if parsed.scheme or parsed.netloc or parsed.fragment or parsed.path != "capacities" or set(query) - {"continuationToken"} or any(len(values) != 1 for values in query.values()):
        raise ValueError
    token = os.environ.get("FABRIC_READ_TOKEN", "")
    if not token or any(c.isspace() for c in token):
        raise ValueError
    request = urllib.request.Request("https://api.fabric.microsoft.com/v1/" + endpoint, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        raw = response.read(5 * 1024 * 1024 + 1)
        if len(raw) > 5 * 1024 * 1024:
            raise ValueError
        body = strict_loads(raw)
        if not isinstance(body, dict):
            raise ValueError
        return body


def inspect(capacity_id: object, *, read_page=_read) -> dict:
    """Read all accessible capacities; the read principal is not a write identity."""
    try:
        if not isinstance(capacity_id, str):
            raise ValueError
        selected = UUID(capacity_id)
        if not selected.int:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "invalid", "reason": "An explicit capacity UUID is required", "creation_authorized": False}
    endpoint, tokens, ids, match = "capacities", set(), set(), None
    try:
        for _ in range(1000):
            page = read_page(endpoint)
            if not isinstance(page, dict) or not isinstance(page.get("value"), list):
                raise ValueError
            for item in page["value"]:
                if not isinstance(item, dict):
                    raise ValueError
                identifier = UUID(item.get("id", ""))
                if not identifier.int or identifier in ids:
                    raise ValueError
                ids.add(identifier)
                if identifier == selected:
                    match = item.get("state")
            token, uri = page.get("continuationToken"), page.get("continuationUri")
            if not token and not uri:
                status = "observed-active" if match == "Active" else "inactive" if match == "Inactive" else "unknown"
                return {"status": status, "read_principal_access_only": True, "creation_authorized": False}
            if not isinstance(token, str) or not token or token in tokens:
                raise ValueError
            tokens.add(token)
            if uri:
                if not isinstance(uri, str):
                    raise ValueError
                parsed = urlsplit(uri)
                query = parse_qs(parsed.query, keep_blank_values=True)
                if parsed.scheme != "https" or parsed.netloc.lower() != "api.fabric.microsoft.com" or parsed.path != "/v1/capacities" or parsed.fragment or set(query) != {"continuationToken"} or query["continuationToken"] != [unquote(token)]:
                    raise ValueError
                endpoint = "capacities?" + parsed.query
            else:
                if "%" in token:
                    raise ValueError
                endpoint = "capacities?" + urlencode({"continuationToken": token})
    except Exception:
        pass
    return {"status": "unknown", "reason": "Capacity inventory could not be read completely", "creation_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read one explicit Fabric capacity's status")
    parser.add_argument("--capacity-id", required=True)
    args = parser.parse_args()
    result = inspect(args.capacity_id)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "observed-active" else 1


if __name__ == "__main__":
    raise SystemExit(main())

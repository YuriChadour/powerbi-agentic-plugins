"""Read explicit Azure DevOps protected-resource check types without writes."""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from urllib.parse import parse_qs, quote, urlencode, urlsplit

sys.dont_write_bytecode = True
from azure_devops_environments import _NoRedirect, _token


def _read(url: str, token: str) -> tuple[dict, str | None]:
    parsed = urlsplit(url)
    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    if parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment or not parsed.path.endswith("/_apis/pipelines/checks/configurations") or set(query) != {"api-version", "resourceType", "resourceId"} or query.get("api-version") != ["7.1-preview.1"] or any(len(values) != 1 for values in query.values()):
        raise ValueError
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        raw = response.read(5 * 1024 * 1024 + 1)
        if len(raw) > 5 * 1024 * 1024:
            raise ValueError
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError
        return body, response.headers.get("x-ms-continuationtoken")


def inspect(organization: object, project: object, requirements: object, *, token_provider=_token, read_page=_read) -> dict:
    if not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization) or not isinstance(project, str) or not project.strip() or project != project.strip() or project in (".", "..") or len(project) > 128 or any(char in project for char in "/\\?#%") or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project):
        return {"status": "invalid", "reason": "Explicit Azure DevOps organization and project names are required"}
    if not isinstance(requirements, list) or not requirements or len(requirements) > 100:
        return {"status": "invalid", "reason": "Explicit protected-resource check requirements are required"}
    selected = []
    for requirement in requirements:
        if not isinstance(requirement, dict) or set(requirement) != {"resource_type", "resource_id", "check_types"}:
            return {"status": "invalid", "reason": "Protected-resource check requirement is invalid"}
        kind, identifier, checks = requirement["resource_type"], requirement["resource_id"], requirement["check_types"]
        if kind not in ("environment", "endpoint", "variablegroup", "queue") or not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", identifier) or not isinstance(checks, list) or not checks or any(not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,127}", name) for name in checks) or len({name.casefold() for name in checks}) != len(checks):
            return {"status": "invalid", "reason": "Protected-resource check requirement is invalid"}
        selected.append((kind, identifier, checks))
    try:
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
    except Exception:
        return {"status": "unknown", "reason": "Azure DevOps read token is unavailable"}
    base = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/pipelines/checks/configurations"
    results = []
    for index, (kind, identifier, checks) in enumerate(selected, 1):
        try:
            query = urlencode({"api-version": "7.1-preview.1", "resourceType": kind, "resourceId": identifier})
            body, continuation = read_page(base + "?" + query, token)
            if continuation or not isinstance(body, dict) or not isinstance(body.get("value"), list):
                raise ValueError
            observed = {name.casefold(): [] for name in checks}
            ids = set()
            for item in body["value"]:
                if not isinstance(item, dict) or type(item.get("id")) is not int or item["id"] <= 0 or item["id"] in ids or not isinstance(item.get("type"), dict) or not isinstance(item["type"].get("name"), str) or not isinstance(item.get("resource"), dict) or item["resource"].get("type") != kind or str(item["resource"].get("id")) != identifier:
                    raise ValueError
                ids.add(item["id"])
                name = item["type"]["name"].casefold()
                if name in observed:
                    disabled = item.get("isDisabled")
                    observed[name].append(disabled if type(disabled) is bool else None)
            statuses = []
            for check_index, name in enumerate(checks, 1):
                values = observed[name.casefold()]
                state = "not-observed" if not values else "observed-enabled" if any(value is False for value in values) else "observed-disabled" if all(value is True for value in values) else "unknown"
                statuses.append({"check_index": check_index, "status": state})
            results.append({"resource_index": index, "status": "observed", "checks": statuses})
        except Exception:
            results.append({"resource_index": index, "status": "unknown"})
    return {"status": "observed-partial" if any(item["status"] == "unknown" for item in results) else "observed", "resources": results, "settings_and_permissions_verified": False, "deployment_authorized": False}

"""Read explicit pipeline permissions for selected protected resources."""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from urllib.parse import quote, urlsplit

sys.dont_write_bytecode = True
from azure_devops_environments import _NoRedirect, _token


def _read(url: str, token: str) -> dict:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment or parsed.query != "api-version=7.1-preview.1" or not re.search(r"/_apis/pipelines/pipelinepermissions/(environment|endpoint|variablegroup|queue)/[A-Za-z0-9-]{1,64}$", parsed.path):
        raise ValueError
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200 or response.headers.get("x-ms-continuationtoken"):
            raise ValueError
        raw = response.read(5 * 1024 * 1024 + 1)
        if len(raw) > 5 * 1024 * 1024:
            raise ValueError
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError
        return body


def inspect(organization: object, project: object, requirements: object, *, token_provider=_token, read=_read) -> dict:
    if not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization) or not isinstance(project, str) or not project.strip() or project != project.strip() or project in (".", "..") or len(project) > 128 or any(char in project for char in "/\\?#%") or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project):
        return {"status": "invalid", "reason": "Explicit Azure DevOps organization and project names are required"}
    if not isinstance(requirements, list) or not requirements or len(requirements) > 100:
        return {"status": "invalid", "reason": "Explicit resource and pipeline requirements are required"}
    selected = []
    for item in requirements:
        if not isinstance(item, dict) or set(item) != {"resource_type", "resource_id", "pipeline_id"}:
            return {"status": "invalid", "reason": "Resource permission requirement is invalid"}
        kind, identifier, pipeline = item["resource_type"], item["resource_id"], item["pipeline_id"]
        if kind not in ("environment", "endpoint", "variablegroup", "queue") or not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", identifier) or type(pipeline) is not int or pipeline <= 0 or (kind, identifier, pipeline) in selected:
            return {"status": "invalid", "reason": "Resource permission requirement is invalid"}
        selected.append((kind, identifier, pipeline))
    try:
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
    except Exception:
        return {"status": "unknown", "reason": "Azure DevOps read token is unavailable"}
    base = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/pipelines/pipelinepermissions/"
    results = []
    for index, (kind, identifier, pipeline) in enumerate(selected, 1):
        try:
            body = read(base + kind + "/" + identifier + "?api-version=7.1-preview.1", token)
            resource = body.get("resource")
            entries = body.get("pipelines")
            if not isinstance(resource, dict) or resource.get("type") != kind or str(resource.get("id")) != identifier or not isinstance(entries, list):
                raise ValueError
            seen, match = set(), None
            for entry in entries:
                if not isinstance(entry, dict) or type(entry.get("id")) is not int or entry["id"] <= 0 or type(entry.get("authorized")) is not bool or entry["id"] in seen:
                    raise ValueError
                seen.add(entry["id"])
                if entry["id"] == pipeline:
                    match = entry["authorized"]
            all_pipelines = body.get("allPipelines")
            open_access = all_pipelines.get("authorized") if isinstance(all_pipelines, dict) and type(all_pipelines.get("authorized")) is bool else None
            results.append({"requirement_index": index, "status": "observed", "explicit_pipeline_access": "authorized" if match is True else "not-authorized" if match is False else "not-observed", "open_access": open_access if open_access is not None else "unknown"})
        except Exception:
            results.append({"requirement_index": index, "status": "unknown"})
    return {"status": "observed-partial" if any(item["status"] == "unknown" for item in results) else "observed", "resources": results, "checks_and_identity_verified": False, "deployment_authorized": False}

"""Inspect explicitly scoped Azure Repos build-validation policy metadata."""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from azure_devops_environments import _NoRedirect, _token

BUILD_POLICY = "0609b952-1397-4640-95ec-e00a01b2c241"


def _read(url: str, token: str) -> tuple[dict, str | None]:
    parsed = urlsplit(url)
    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    if parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment or not parsed.path.endswith("/_apis/git/policy/configurations") or set(query) - {"api-version", "repositoryId", "refName", "policyType", "continuationToken"} or query.get("api-version") != ["7.1"] or query.get("policyType") != [BUILD_POLICY] or any(len(values) != 1 for values in query.values()):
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


def inspect(organization: object, project: object, requirement: object, *, token_provider=_token, read_page=_read) -> dict:
    if not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization) or not isinstance(project, str) or not project.strip() or project != project.strip() or project in (".", "..") or len(project) > 128 or any(char in project for char in "/\\?#%") or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project):
        return {"status": "invalid", "reason": "Explicit Azure DevOps organization and project names are required"}
    if not isinstance(requirement, dict) or set(requirement) != {"repository_id", "ref_name", "build_definition_id", "path_filters"}:
        return {"status": "invalid", "reason": "Build policy requirement is incomplete"}
    try:
        repository = UUID(requirement["repository_id"])
        ref = requirement["ref_name"]
        build_id = requirement["build_definition_id"]
        filters = requirement["path_filters"]
        if not repository.int or not isinstance(ref, str) or not re.fullmatch(r"refs/heads/[A-Za-z0-9][A-Za-z0-9._/-]*", ref) or ".." in ref or "//" in ref or ref.endswith(("/", ".", ".lock")) or type(build_id) is not int or build_id <= 0:
            raise ValueError
        if not isinstance(filters, list) or not filters or any(not isinstance(path, str) or not path.startswith(("/", "!/")) or ".." in path or "\\" in path or any(ord(char) < 32 or ord(char) == 127 for char in path) for path in filters):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "invalid", "reason": "Build policy requirement is invalid"}
    try:
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
        base = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/git/policy/configurations"
        continuation, seen, candidates = None, set(), []
        for _ in range(1000):
            query = {"api-version": "7.1", "repositoryId": str(repository), "refName": ref, "policyType": BUILD_POLICY}
            if continuation is not None:
                query["continuationToken"] = continuation
            body, continuation = read_page(base + "?" + urlencode(query), token)
            if not isinstance(body, dict) or not isinstance(body.get("value"), list):
                raise ValueError
            for policy in body["value"]:
                if not isinstance(policy, dict) or not isinstance(policy.get("type"), dict) or not isinstance(policy["type"].get("id"), str):
                    raise ValueError
                if policy["type"]["id"].lower() != BUILD_POLICY:
                    continue
                settings = policy.get("settings")
                if not isinstance(settings, dict):
                    raise ValueError
                if settings.get("buildDefinitionId") == build_id:
                    candidates.append(policy)
            if not continuation:
                break
            if not isinstance(continuation, str) or continuation in seen or len(continuation) > 2048:
                raise ValueError
            seen.add(continuation)
        else:
            raise ValueError
    except Exception:
        return {"status": "unknown", "reason": "Scoped build-policy inventory could not be read completely"}
    if not candidates:
        return {"status": "not-observed", "absence_proven": False, "permissions_verified": False}
    if len(candidates) != 1:
        return {"status": "ambiguous", "permissions_verified": False}
    policy = candidates[0]
    settings = policy["settings"]
    differences = []
    if policy.get("isEnabled") is not True:
        differences.append("enabled")
    if policy.get("isBlocking") is not True:
        differences.append("blocking")
    if settings.get("manualQueueOnly") is not False:
        differences.append("automatic_queue")
    if settings.get("filenamePatterns") != filters:
        differences.append("path_filters")
    scopes = settings.get("scope")
    expected_scope = {"repositoryId": str(repository), "refName": ref, "matchKind": "exact"}
    if not isinstance(scopes, list) or len(scopes) != 1 or not isinstance(scopes[0], dict) or str(scopes[0].get("repositoryId", "")).lower() != expected_scope["repositoryId"] or scopes[0].get("refName") != ref or str(scopes[0].get("matchKind", "")).lower() != "exact":
        differences.append("scope")
    if type(policy.get("id")) is not int or policy["id"] <= 0:
        return {"status": "unknown", "reason": "Observed build policy identity is invalid"}
    return {"status": "conflict" if differences else "matched-unverified", "policy_id": policy["id"], "differing_fields": differences, "permissions_verified": False, "deployment_authorized": False}

"""Inspect one Azure Repos branch ACL entry without modifying permissions."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
from azure_devops_environments import _NoRedirect, _token
from scan_sources import contains_secret

NAMESPACE = "2e9eb7ed-3c0a-47d4-87c1-0ffdd275fd87"


def branch_token(project_id: object, repository_id: object, branch: object) -> str:
    project, repository = UUID(project_id), UUID(repository_id)
    if not project.int or not repository.int or not isinstance(branch, str) or not branch or len(branch) > 256 or branch.startswith("-") or "@{" in branch or contains_secret(branch):
        raise ValueError("Invalid branch scope")
    try:
        checked = subprocess.run(["git", "check-ref-format", "--branch", branch], capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Cannot validate branch") from exc
    if checked.returncode or branch.startswith("refs/"):
        raise ValueError("Invalid branch name")
    encoded = "/".join(part.encode("utf-16le").hex() for part in branch.split("/"))
    return f"repoV2/{project}/{repository}/refs/heads/{encoded}/"


def _read(url: str, token: str) -> dict:
    parsed = urlsplit(url)
    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    if parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment or not re.fullmatch(rf"/[A-Za-z0-9][A-Za-z0-9-]{{0,49}}/_apis/(?:securitynamespaces|accesscontrollists)/{NAMESPACE}", parsed.path) or query.get("api-version") != ["7.1"]:
        raise ValueError
    expected = {"api-version"} if "/securitynamespaces/" in parsed.path else {"api-version", "token", "descriptors", "includeExtendedInfo", "recurse"}
    if set(query) != expected or any(len(value) != 1 for value in query.values()) or ("recurse" in query and (query["recurse"] != ["false"] or query["includeExtendedInfo"] != ["true"])):
        raise ValueError
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200 or response.headers.get("x-ms-continuationtoken"):
            raise ValueError
        raw = response.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError
        return result


def inspect(organization: object, project_id: object, repository_id: object, branch: object, descriptor: object, *, token_provider=_token, read=_read) -> dict:
    """Report one identity's ACL bits; group membership and policies stay unknown."""
    unknown = {"status": "unknown", "group_membership_verified": False, "direct_push_authorized": False}
    try:
        if not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization) or not isinstance(descriptor, str) or not re.fullmatch(r"[A-Za-z0-9;._-]{1,256}", descriptor) or contains_secret(descriptor):
            raise ValueError
        scope = branch_token(project_id, repository_id, branch)
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
        base = f"https://dev.azure.com/{quote(organization, safe='')}/_apis/"
        namespace = read(base + f"securitynamespaces/{NAMESPACE}?api-version=7.1", token)
        values = namespace.get("value") if isinstance(namespace, dict) else None
        if not isinstance(values, list) or len(values) != 1 or not isinstance(values[0], dict) or values[0].get("namespaceId", "").lower() != NAMESPACE or not isinstance(values[0].get("actions"), list):
            raise ValueError
        bits = {}
        for action in values[0]["actions"]:
            if isinstance(action, dict) and action.get("name") in ("GenericContribute", "PolicyExempt"):
                bit = action.get("bit")
                if action["name"] in bits or type(bit) is not int or bit <= 0 or bit & (bit - 1):
                    raise ValueError
                bits[action["name"]] = bit
        if set(bits) != {"GenericContribute", "PolicyExempt"} or len(set(bits.values())) != 2:
            raise ValueError
        query = urlencode({"api-version": "7.1", "token": scope, "descriptors": descriptor, "includeExtendedInfo": "true", "recurse": "false"})
        acl = read(base + f"accesscontrollists/{NAMESPACE}?" + query, token)
        values = acl.get("value") if isinstance(acl, dict) else None
        if not isinstance(values, list) or len(values) != 1 or not isinstance(values[0], dict) or values[0].get("token", "").casefold() != scope.casefold() or not isinstance(values[0].get("acesDictionary"), dict):
            raise ValueError
        entry = values[0]["acesDictionary"].get(descriptor)
        if not isinstance(entry, dict) or entry.get("descriptor") != descriptor or not isinstance(entry.get("extendedInfo"), dict):
            raise ValueError
        info = entry["extendedInfo"]
        allow, deny = info.get("effectiveAllow"), info.get("effectiveDeny")
        if type(allow) is not int or type(deny) is not int or allow < 0 or deny < 0:
            raise ValueError
        def state(bit):
            return "denied" if deny & bit else "allowed" if allow & bit else "not-set"
        return {"status": "observed-unverified", "contribute": state(bits["GenericContribute"]), "bypass_policies_when_pushing": state(bits["PolicyExempt"]), "group_membership_verified": False, "branch_policies_verified": False, "direct_push_authorized": False}
    except Exception:
        return unknown

"""Explicit read-only Azure DevOps environment discovery with a supplied token."""
from __future__ import annotations

import argparse
import json
import re
import os
import urllib.request
from urllib.parse import parse_qs, quote, urlencode, urlsplit

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _token() -> str:
    token = os.environ.get("AZURE_DEVOPS_READ_TOKEN", "")
    if not token or any(char.isspace() for char in token):
        raise ValueError
    return token


def _read(url: str, token: str) -> tuple[dict, str | None]:
    parsed = urlsplit(url)
    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    if parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment or not parsed.path.endswith("/_apis/pipelines/environments") or set(query) - {"api-version", "continuationToken"} or query.get("api-version") != ["7.2-preview.1"] or any(len(values) != 1 for values in query.values()):
        raise ValueError
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        data = response.read(5 * 1024 * 1024 + 1)
        if len(data) > 5 * 1024 * 1024:
            raise ValueError
        body = json.loads(data)
        if not isinstance(body, dict):
            raise ValueError
        return body, response.headers.get("x-ms-continuationtoken")


def inspect(organization: object, project: object, names: object, *, token_provider=_token, read_page=_read) -> dict:
    if not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization) or not isinstance(project, str) or not project.strip() or project != project.strip() or project in (".", "..") or len(project) > 128 or any(char in project for char in "/\\?#%") or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project):
        return {"status": "invalid", "reason": "Explicit Azure DevOps organization and project names are required"}
    if not isinstance(names, list) or not names or any(not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,127}", name) for name in names) or len({name.casefold() for name in names}) != len(names):
        return {"status": "invalid", "reason": "Explicit distinct environment names are required"}
    matches = {name.casefold(): [] for name in names}
    seen_ids, seen_tokens = set(), set()
    base = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/pipelines/environments"
    try:
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
        continuation = None
        for _ in range(1000):
            query = {"api-version": "7.2-preview.1"}
            if continuation is not None:
                query["continuationToken"] = continuation
            body, continuation = read_page(base + "?" + urlencode(query), token)
            if not isinstance(body, dict) or not isinstance(body.get("value"), list):
                raise ValueError
            for item in body["value"]:
                if not isinstance(item, dict) or type(item.get("id")) is not int or item["id"] <= 0 or item["id"] in seen_ids or not isinstance(item.get("name"), str):
                    raise ValueError
                seen_ids.add(item["id"])
                name = item["name"].casefold()
                if name in matches:
                    matches[name].append(item["id"])
            if not continuation:
                break
            if not isinstance(continuation, str) or continuation in seen_tokens or len(continuation) > 2048:
                raise ValueError
            seen_tokens.add(continuation)
        else:
            raise ValueError
    except Exception:
        # HTTP diagnostics can contain credentials or private URLs.
        return {"status": "unknown", "reason": "Azure DevOps environment inventory could not be read completely"}
    checks = []
    for index, name in enumerate(names, 1):
        ids = matches[name.casefold()]
        result = {"environment_index": index, "status": "observed" if len(ids) == 1 else "ambiguous" if len(ids) > 1 else "not-observed"}
        if len(ids) == 1:
            result["environment_id"] = ids[0]
        checks.append(result)
    return {"status": "observed", "environments": checks, "absence_proven": False, "checks_and_permissions_verified": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read selected Azure DevOps environments using an explicitly supplied read token")
    parser.add_argument("--organization", required=True, help="Azure DevOps organization name, not a URL")
    parser.add_argument("--project", required=True)
    parser.add_argument("--environment", action="append", required=True)
    args = parser.parse_args()
    result = inspect(args.organization, args.project, args.environment)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "observed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

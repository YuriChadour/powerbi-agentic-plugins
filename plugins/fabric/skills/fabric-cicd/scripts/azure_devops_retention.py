"""Read selected build retention leases; never authorize a deployment."""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit

from azure_devops_environments import _NoRedirect, _token


def _read(url: str, token: str) -> object:
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com"
            or parsed.fragment or parsed.query != "api-version=7.1"
            or not re.search(r"/_apis/build/builds/[1-9][0-9]*/leases$", parsed.path)):
        raise ValueError("Invalid retention endpoint")
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError("Retention read failed")
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError("Retention response too large")
        body = json.loads(raw)
        if not isinstance(body, (dict, list)):
            raise ValueError("Retention response invalid")
        return body


def inspect(organization: object, project: object, build_id: object, definition_id: object, required_until: object, *, token_provider=_token, read=_read, now=None) -> dict:
    """Compare complete lease response with an explicit UTC deadline.

    API data protects a run from automated retention only; it does not prove
    artifact contents, prevent manual deletion, or authenticate approvals.
    """
    result = {"deployment_authorized": False, "artifact_provenance_verified": False}
    if (not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization)
            or not isinstance(project, str) or not project.strip() or project != project.strip()
            or project in (".", "..") or len(project) > 128
            or any(char in project for char in "/\\?#%")
            or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project)
            or type(build_id) is not int or build_id <= 0 or type(definition_id) is not int or definition_id <= 0):
        return {**result, "status": "invalid", "reason": "Explicit build and project inputs are required"}
    try:
        deadline = datetime.fromisoformat(required_until.replace("Z", "+00:00"))
        current = now if now is not None else datetime.now(timezone.utc)
        if deadline.tzinfo is None or current.tzinfo is None or deadline <= current:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {**result, "status": "invalid", "reason": "A future timezone-aware retention deadline is required"}
    try:
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
        url = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/build/builds/{build_id}/leases?api-version=7.1"
        body = read(url, token)
        if isinstance(body, list):
            leases = body
        elif isinstance(body, dict):
            leases = body.get("value")
            if not isinstance(leases, list) or type(body.get("count")) is not int or body["count"] != len(leases):
                raise ValueError
        else:
            raise ValueError
        covered = False
        for lease in leases:
            if not isinstance(lease, dict) or type(lease.get("runId")) is not int or type(lease.get("definitionId")) is not int:
                raise ValueError
            expiry = datetime.fromisoformat(lease.get("validUntil", "").replace("Z", "+00:00"))
            if expiry.tzinfo is None:
                raise ValueError
            if lease["runId"] != build_id or lease["definitionId"] != definition_id:
                raise ValueError
            covered = covered or expiry > deadline
        return {**result, "status": "covered-unverified" if covered else "insufficient", "retention_deadline": deadline.astimezone(timezone.utc).isoformat()}
    except Exception:
        return {**result, "status": "unknown", "reason": "Retention leases could not be read or verified"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read a build's retention leases without changing them")
    parser.add_argument("--organization", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--build-id", type=int, required=True)
    parser.add_argument("--definition-id", type=int, required=True)
    parser.add_argument("--required-until", required=True, help="Future timezone-aware ISO 8601 deadline")
    args = parser.parse_args()
    result = inspect(args.organization, args.project, args.build_id, args.definition_id, args.required_until)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "covered-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

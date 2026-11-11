"""Read metadata for an explicitly selected pipeline artifact, without downloading it."""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from urllib.parse import parse_qs, quote, urlencode, urlsplit

sys.dont_write_bytecode = True
from azure_devops_environments import _NoRedirect, _token
from strict_json import loads as strict_loads


def _read(url: str, token: str) -> dict:
    parsed = urlsplit(url)
    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
    if (parsed.scheme != "https" or parsed.netloc.lower() != "dev.azure.com" or parsed.fragment
            or not re.search(r"/_apis/pipelines/[1-9][0-9]*/runs/[1-9][0-9]*/artifacts$", parsed.path)
            or set(query) != {"api-version", "artifactName"} or query["api-version"] != ["7.1"]
            or len(query["artifactName"]) != 1):
        raise ValueError
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        body = strict_loads(raw)
        if not isinstance(body, dict):
            raise ValueError
        return body


def inspect(organization: object, project: object, pipeline_id: object, run_id: object, artifact_name: object, *, token_provider=_token, read=_read) -> dict:
    """Confirm only metadata existence; it does not authenticate downloaded bytes."""
    invalid = {"status": "invalid", "artifact_provenance_verified": False, "deployment_authorized": False}
    if (not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization)
            or not isinstance(project, str) or not project.strip() or project != project.strip()
            or project in (".", "..") or len(project) > 128 or any(c in project for c in "/\\?#%")
            or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in project)
            or type(pipeline_id) is not int or pipeline_id <= 0 or type(run_id) is not int or run_id <= 0
            or not isinstance(artifact_name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", artifact_name)):
        return invalid
    try:
        token = token_provider()
        if not isinstance(token, str) or not token or any(c.isspace() for c in token):
            raise ValueError
        base = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/pipelines/{pipeline_id}/runs/{run_id}/artifacts"
        body = read(base + "?" + urlencode({"artifactName": artifact_name, "api-version": "7.1"}), token)
        if not isinstance(body, dict) or body.get("name") != artifact_name:
            raise ValueError
    except Exception:
        return {"status": "unknown", "artifact_provenance_verified": False, "deployment_authorized": False}
    return {"status": "observed-unverified", "pipeline_id": pipeline_id, "run_id": run_id,
            "artifact_provenance_verified": False, "deployment_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read selected Azure DevOps pipeline artifact metadata only")
    parser.add_argument("--organization", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--pipeline-id", type=int, required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--artifact-name", required=True)
    args = parser.parse_args()
    result = inspect(args.organization, args.project, args.pipeline_id, args.run_id, args.artifact_name)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "observed-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

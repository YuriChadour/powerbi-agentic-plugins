"""Explicit, read-only Fabric item-definition comparison; never deploys."""
from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import re
import sys
import time
import urllib.request
from uuid import UUID
from pathlib import Path

sys.dont_write_bytecode = True
from fabric_definition_parts import compare, valid_expected
from target_guard import validate_target
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_contract

MAX_RESPONSE = 64 * 1024 * 1024


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _request(method: str, path: str, token: str) -> tuple[int, object, object]:
    identifier = r"[0-9a-f-]{36}"
    allowed = ((method == "GET" and re.fullmatch(rf"workspaces/{identifier}/items/{identifier}|operations/{identifier}(?:/result)?", path)) or
               (method == "POST" and re.fullmatch(rf"workspaces/{identifier}/items/{identifier}/getDefinition", path)))
    if not allowed:
        raise ValueError
    request = urllib.request.Request("https://api.fabric.microsoft.com/v1/" + path,
                                     headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method=method)
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError
        return response.status, response.headers, json.loads(raw) if raw else {}


def inspect(contract: object, managed: object, workspace_id: object, item_id: object, item_path: object, expected: object, *, token_provider=None, request=_request, monotonic=time.monotonic, sleep=time.sleep, identity_link=None, artifact=None, artifact_digest=None) -> dict:
    """Read one explicitly selected item, compare all parts, return no contents.

    This is not release evidence: the caller must authenticate expected bytes,
    preserve the target lock and establish required dependency coverage.
    """
    try:
        if validate_contract(contract) or validate_managed(managed) or not valid_expected(expected):
            raise ValueError
        normalize = lambda value: value.replace("\\", "/").strip("/")
        if normalize(contract["source"]["source_root"]) != normalize(managed["source_root"]) or contract["source"]["branch"] != managed["dev_git"]["branch"]:
            raise ValueError
        workspace, item = UUID(workspace_id), UUID(item_id)
        selected = contract["target"].get("workspace_id")
        if not workspace.int or not item.int or not selected or UUID(selected) != workspace or not isinstance(item_path, str):
            raise ValueError
        if validate_target(contract["target"]["class"], str(workspace), {name: entry["id"] for name, entry in managed["workspaces"].items()}):
            raise ValueError
        target_class = contract["target"]["class"]
        if target_class in ("test", "prod") and any(contract["deployment"][key] != managed["protected_resources"][target_class][key] for key in ("environment", "identity_reference", "write_guard")):
            raise ValueError
        target_items = [entry for entry in contract["managed_items"] if entry["path"] == item_path]
        source_items = [entry for entry in managed["managed_items"] if entry["path"] == item_path]
        if len(target_items) != 1 or len(source_items) != 1 or target_items[0]["type"] != source_items[0]["type"] or set(target_items[0]["dependencies"]) != set(source_items[0]["dependencies"]):
            raise ValueError
        if identity_link is not None:
            from managed_item_link import inspect as inspect_link
            if (inspect_link(artifact, artifact_digest, contract, managed, identity_link).get("status") != "consistent-unverified"
                    or UUID(identity_link["workspace_id"]) != workspace or UUID(identity_link["item_id"]) != item or identity_link["item_path"] != item_path):
                raise ValueError
        elif artifact is not None or artifact_digest is not None:
            raise ValueError
        if token_provider is None:
            token_provider = lambda: os.environ.get("FABRIC_READ_TOKEN", "")
        token = token_provider()
        if not isinstance(token, str) or not token or any(char.isspace() for char in token):
            raise ValueError
        status, _, item_body = request("GET", f"workspaces/{workspace}/items/{item}", token)
        if status != 200 or not isinstance(item_body, dict) or UUID(item_body.get("id", "")) != item or UUID(item_body.get("workspaceId", "")) != workspace or item_body.get("type") != source_items[0]["type"] or "logicalId" not in item_body:
            raise ValueError
        observed_logical_id = item_body["logicalId"]
        if observed_logical_id is None:
            if identity_link is None or item_body.get("displayName") != identity_link["display_name"]:
                raise ValueError
        elif UUID(observed_logical_id) != UUID(source_items[0]["logical_id"]):
            raise ValueError
        if identity_link is not None and item_body.get("displayName") != identity_link["display_name"]:
            raise ValueError
        status, headers, response = request("POST", f"workspaces/{workspace}/items/{item}/getDefinition", token)
        if status == 202:
            operation = UUID(headers.get("x-ms-operation-id", ""))
            if not operation.int:
                raise ValueError
            deadline = monotonic() + min(contract["timeout_seconds"], 300)
            retry = headers.get("Retry-After")
            while True:
                if not isinstance(retry, str) or not retry.isdigit() or int(retry) < 1 or int(retry) > 60 or monotonic() + int(retry) >= deadline:
                    raise ValueError
                sleep(int(retry))
                if monotonic() >= deadline:
                    raise ValueError
                state_status, state_headers, state = request("GET", f"operations/{operation}", token)
                if state_status != 200 or not isinstance(state, dict):
                    raise ValueError
                if state.get("status") == "Succeeded":
                    status, _, response = request("GET", f"operations/{operation}/result", token)
                    break
                if state.get("status") not in ("NotStarted", "Running"):
                    raise ValueError
                retry = state_headers.get("Retry-After")
        if status != 200:
            raise ValueError
        result = compare(response, expected)
        return {**result, "target_definition_read": True, "expected_artifact_authenticated": False, "identity_link_provenance_verified": False, "deployment_authorized": False}
    except Exception:
        # HTTP and SDK diagnostics may contain secrets or private URLs.
        return {"status": "unknown", "reason": "Target identity or definition could not be verified", "deployment_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare one target definition with explicitly supplied expected parts")
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--item-id", required=True)
    parser.add_argument("--item-path", required=True)
    parser.add_argument("--expected-parts", type=Path, required=True, help="JSON object mapping part paths to base64-encoded expected bytes")
    parser.add_argument("--identity-link", type=Path, help="Explicit reviewed source-to-target item link")
    parser.add_argument("--artifact", type=Path, help="Source snapshot required with --identity-link")
    parser.add_argument("--digest", help="Expected source snapshot digest required with --identity-link")
    args = parser.parse_args()
    if any(value is not None for value in (args.identity_link, args.artifact, args.digest)) and not all(value is not None for value in (args.identity_link, args.artifact, args.digest)):
        parser.error("--identity-link, --artifact and --digest must be supplied together")
    try:
        if any(path.stat().st_size > MAX_RESPONSE for path in (args.contract, args.managed_contract, args.expected_parts)):
            raise ValueError
        target = json.loads(args.contract.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
        managed = json.loads(args.managed_contract.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
        values = json.loads(args.expected_parts.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
        if not isinstance(values, dict) or any(not isinstance(value, str) for value in values.values()):
            raise ValueError
        expected = {path: base64.b64decode(value, validate=True) for path, value in values.items()}
        link = None
        data = None
        if args.identity_link is not None:
            from release_artifact import MAX_TOTAL
            from strict_json import loads as strict_loads
            if args.identity_link.stat().st_size > 1024 * 1024 or args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024:
                raise ValueError
            link = strict_loads(args.identity_link.read_text(encoding="utf-8-sig"))
            data = args.artifact.read_bytes()
        result = inspect(target, managed, args.workspace_id, args.item_id, args.item_path, expected, identity_link=link, artifact=data, artifact_digest=args.digest)
    except (OSError, UnicodeError, ValueError, TypeError, binascii.Error):
        parser.exit(1, "Cannot read the selected non-secret verification inputs.\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "matched-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Explicit protected-identity Key Vault secret retrieval check; no secret output."""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path
from strict_json import loads as strict_loads

sys.dont_write_bytecode = True
from protected_identity import _NoRedirect, _credential_inputs


def _read_secret(token: str, vault: str, name: str) -> bool:
    if not isinstance(vault, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{1,22}[A-Za-z0-9]", vault) or not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,127}", name):
        raise ValueError
    url = f"https://{vault}.vault.azure.net/secrets/{name}?api-version=7.4"
    request = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}, method="GET")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError
        payload = json.loads(raw)
        if not isinstance(payload, dict) or not isinstance(payload.get("value"), str) or not payload["value"]:
            raise ValueError
        attributes = payload.get("attributes", {})
        if not isinstance(attributes, dict) or attributes.get("enabled") is False:
            raise ValueError
    return True


def inspect(contract: object, managed: object, workspace_id: object, vault: object, secret_name: object, *, environment=None, credential_factory=None, read_secret=_read_secret) -> dict:
    if not isinstance(vault, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{1,22}[A-Za-z0-9]", vault) or not isinstance(secret_name, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,127}", secret_name):
        return {"status": "blocked", "reason": "Explicit valid Key Vault and secret names are required"}
    credential = None
    try:
        _, tenant, client, secret = _credential_inputs(contract, managed, workspace_id, environment)
        if contract["deployment"].get("key_vault") != {"name": vault, "secret_name": secret_name}:
            raise ValueError
        if credential_factory is None:
            from azure.identity import ClientSecretCredential
            credential_factory = ClientSecretCredential
        credential = credential_factory(tenant_id=str(tenant), client_id=str(client), client_secret=secret)
        access = credential.get_token("https://vault.azure.net/.default")
        if not isinstance(access.token, str) or not access.token or read_secret(access.token, vault, secret_name) is not True:
            raise ValueError
    except Exception:
        return {"status": "blocked", "reason": "Protected identity could not retrieve the selected Key Vault secret"}
    finally:
        if credential is not None:
            try:
                credential.close()
            except Exception:
                pass
    return {"status": "retrievable-unverified", "secret_value_returned": False, "pipeline_protection_verified": False, "deployment_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Explicitly check protected Key Vault secret retrieval without printing its value")
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--vault", required=True)
    parser.add_argument("--secret-name", required=True)
    args = parser.parse_args()
    try:
        contract = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
        result = inspect(contract, managed, args.workspace_id, args.vault, args.secret_name)
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot read non-secret identity contracts.\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "retrievable-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

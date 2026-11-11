"""Check an explicit target write guard without granting deployment authority."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import UUID

from strict_json import loads as strict_loads
from target_guard import validate_target
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_contract


def inspect(contract: object, managed: object, workspace_id: object, *, environment=None) -> dict:
    """Reject absent or mismatched target-specific guards before a future write."""
    result = {"deployment_authorized": False}
    try:
        if validate_contract(contract) or validate_managed(managed):
            raise ValueError
        target = contract["target"]["class"]
        if target not in ("test", "prod", "rehearsal"):
            raise ValueError
        ids = {name: entry["id"] for name, entry in managed["workspaces"].items()}
        if validate_target(target, workspace_id, ids):
            raise ValueError
        declared = contract["target"].get("workspace_id")
        if not declared or UUID(declared) != UUID(workspace_id):
            raise ValueError
        deployment = contract["deployment"]
        if target in ("test", "prod"):
            required = managed["protected_resources"][target]
            if any(deployment[key] != required[key] for key in ("environment", "identity_reference", "write_guard")):
                raise ValueError
        values = os.environ if environment is None else environment
        if not hasattr(values, "get") or values.get(deployment["write_guard"]) != "true":
            raise ValueError
        return {**result, "status": "guard-present-unverified", "target": target}
    except (ValueError, TypeError, AttributeError, KeyError):
        return {**result, "status": "blocked", "reason": "Target mapping or target-specific write guard is missing or mismatched"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a target guard without authorizing a deployment")
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--workspace-id", required=True)
    args = parser.parse_args()
    try:
        target = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
        result = inspect(target, managed, args.workspace_id)
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot read target or managed mapping.\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "guard-present-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

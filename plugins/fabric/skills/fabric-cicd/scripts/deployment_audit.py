"""Assemble redacted, unverified item-level deployment results without writes."""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from uuid import UUID

sys.dont_write_bytecode = True
from scan_sources import contains_secret
from target_guard import validate_target
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_contract

STATES = {"passed", "failed", "pending", "unknown"}
GLOBAL_CHECKS = {"lakehouse", "endpoint", "identities", "connections", "policy", "schedules"}
ITEM_CHECKS = {"definition", "dependencies", "bindings"}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def assemble(contract: object, managed: object, workspace_id: object, digest: object, run_id: object, recorded_at: object, checks: object, items: object, runtime: object) -> dict:
    """Validate supplied results; platform provenance remains caller-owned.

    An incomplete or failed check can never be represented as verified. This
    helper never authenticates observations, starts workloads, or permits writes.
    """
    invalid = {"status": "invalid", "deployment_authorized": False}
    try:
        if validate_contract(contract) or validate_managed(managed):
            raise ValueError
        normalize = lambda value: value.replace("\\", "/").strip("/")
        if normalize(contract["source"]["source_root"]) != normalize(managed["source_root"]) or contract["source"]["branch"] != managed["dev_git"]["branch"]:
            raise ValueError
        workspace = UUID(workspace_id)
        selected = contract["target"].get("workspace_id")
        if not workspace.int or not selected or UUID(selected) != workspace:
            raise ValueError
        if validate_target(contract["target"]["class"], str(workspace), {name: entry["id"] for name, entry in managed["workspaces"].items()}):
            raise ValueError
        target_class = contract["target"]["class"]
        if target_class in ("test", "prod") and any(contract["deployment"][key] != managed["protected_resources"][target_class][key] for key in ("environment", "identity_reference", "write_guard")):
            raise ValueError
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest) or not isinstance(run_id, str) or not re.fullmatch(r"[1-9][0-9]{0,18}", run_id):
            raise ValueError
        timestamp = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError
        if not isinstance(checks, dict) or set(checks) != GLOBAL_CHECKS or any(value not in STATES for value in checks.values()):
            raise ValueError
        paths = [item["path"] for item in contract["managed_items"]]
        if any(contains_secret(path) for path in paths):
            raise ValueError
        declared = {item["path"]: item for item in managed["managed_items"]}
        if any(path not in declared or declared[path]["type"] != item["type"] or declared[path]["dependencies"] != item["dependencies"] for path, item in zip(paths, contract["managed_items"])):
            raise ValueError
        if not isinstance(items, dict) or set(items) != set(paths) or len(paths) != len(set(paths)):
            raise ValueError
        if any(not isinstance(item, dict) or set(item) != ITEM_CHECKS or any(value not in STATES for value in item.values()) for item in items.values()):
            raise ValueError
        selected_runtime = contract["verification"]["runtime_selected"]
        if (selected_runtime and runtime not in STATES) or (not selected_runtime and runtime != "not-selected"):
            raise ValueError
        values = list(checks.values()) + [value for item in items.values() for value in item.values()]
        if selected_runtime:
            values.append(runtime)
        state = "failed" if "failed" in values else "pending" if any(value != "passed" for value in values) else "passed-unverified"
        return {"status": state, "target_class": contract["target"]["class"], "workspace_id": str(workspace), "artifact_sha256": digest, "source_revision": contract["source"]["revision"].lower(), "run_id": run_id, "recorded_at": timestamp.isoformat(), "checks": dict(sorted(checks.items())), "items": [{"path": path, "checks": dict(sorted(items[path].items()))} for path in paths], "runtime": runtime, "observations_authenticated": False, "deployment_authorized": False}
    except (ValueError, TypeError, KeyError, AttributeError):
        return invalid


def main() -> int:
    parser = argparse.ArgumentParser(description="Assemble a redacted, unverified deployment audit")
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True, help="JSON with checks, items and runtime observations")
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--recorded-at", required=True)
    args = parser.parse_args()
    try:
        if any(path.stat().st_size > 1024 * 1024 for path in (args.contract, args.managed_contract, args.results)):
            raise ValueError
        contract = json.loads(args.contract.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
        managed = json.loads(args.managed_contract.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
        results = json.loads(args.results.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
        if not isinstance(results, dict) or set(results) != {"checks", "items", "runtime"}:
            raise ValueError
        report = assemble(contract, managed, args.workspace_id, args.digest, args.run_id, args.recorded_at, results["checks"], results["items"], results["runtime"])
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot read non-secret audit inputs.\n")
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "passed-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Validate separately recorded manual results without establishing provenance."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from uuid import UUID

sys.dont_write_bytecode = True
from strict_json import loads as strict_loads
from validate_target_contract import validate
from scan_sources import contains_secret


def required_checks(contract: object) -> list[str]:
    if validate(contract):
        raise ValueError("Target contract is invalid")
    checks = ["workspace", "lakehouse", "bindings", "schedules"]
    checks.extend("item-" + hashlib.sha256(item["path"].encode("utf-8")).hexdigest() for item in contract["managed_items"])
    if len(checks) != len(set(checks)):
        raise ValueError("Managed check identifiers are not unique")
    return checks


def assess(contract: object, evidence: object, *, target_id: object, artifact_digest: object) -> dict:
    checks = required_checks(contract)
    required = {"version", "target_id", "artifact_sha256", "deployment_run", "reviewer", "recorded_at", "results"}
    if not isinstance(evidence, dict) or set(evidence) != required or type(evidence.get("version")) is not int or evidence["version"] != 1:
        return {"status": "invalid", "reason": "Manual evidence is malformed"}
    try:
        expected_target = UUID(target_id) if isinstance(target_id, str) else None
        evidence_target = UUID(evidence["target_id"]) if isinstance(evidence["target_id"], str) else None
        if expected_target is None or not expected_target.int or expected_target != evidence_target:
            raise ValueError
        if contract["target"].get("workspace_id") and UUID(contract["target"]["workspace_id"]) != expected_target:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "invalid", "reason": "Manual evidence target does not match"}
    if not isinstance(artifact_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", artifact_digest) or evidence["artifact_sha256"] != artifact_digest:
        return {"status": "invalid", "reason": "Manual evidence artifact digest does not match"}
    if any(not isinstance(evidence[key], str) or not evidence[key].strip() for key in ("deployment_run", "reviewer")):
        return {"status": "invalid", "reason": "Deployment run and reviewer are required"}
    try:
        timestamp = datetime.fromisoformat(evidence["recorded_at"].replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "invalid", "reason": "A timezone-aware recording time is required"}
    results = evidence["results"]
    if not isinstance(results, dict) or set(results) != set(checks) or any(value not in ("passed", "failed", "pending") for value in results.values()):
        return {"status": "invalid", "reason": "Manual results must cover the exact required checks"}
    if "failed" in results.values():
        return {"status": "failed", "verification_authenticated": False}
    if "pending" in results.values():
        return {"status": "pending", "verification_authenticated": False}
    return {"status": "complete-unverified", "verification_authenticated": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the shape and linkage of a manual evidence record; not a deployment gate")
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--target-id", required=True)
    parser.add_argument("--artifact-digest", required=True)
    args = parser.parse_args()
    try:
        contract = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        raw = args.evidence.read_text(encoding="utf-8")
        if contains_secret(raw):
            raise ValueError
        result = assess(contract, strict_loads(raw), target_id=args.target_id, artifact_digest=args.artifact_digest)
    except (OSError, UnicodeError, ValueError, TypeError):
        parser.exit(1, "Cannot assess manual evidence; check the non-secret inputs.\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "complete-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Summarize caller-supplied release records without authenticating them."""
from __future__ import annotations

import re
import sys
from datetime import datetime
from uuid import UUID

sys.dont_write_bytecode = True
from promotion_evidence import compare
from validate_managed_items import validate as validate_managed


def inspect(evidence: object, managed: object, now: datetime) -> dict:
    if validate_managed(managed) or not isinstance(evidence, dict) or set(evidence) != {"build", "test", "approval", "prod"}:
        return {"status": "invalid", "reason": "Release records or managed scope are invalid", "deployment_authorized": False}
    build, test, approval, prod = (evidence[key] for key in ("build", "test", "approval", "prod"))
    if not isinstance(build, dict) or not isinstance(test, dict) or not isinstance(approval, dict):
        return {"status": "invalid", "reason": "Build, TEST and approval records are required", "deployment_authorized": False}
    digest = build.get("digest")
    revision = build.get("revision")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest) or not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
        return {"status": "invalid", "reason": "Recorded artifact identity is invalid", "deployment_authorized": False}
    expected_test = managed["workspaces"]["test"]["id"]
    expected_prod = managed["workspaces"]["prod"]["id"]
    try:
        expected_test = str(UUID(expected_test))
        expected_prod = str(UUID(expected_prod))
    except (ValueError, TypeError, AttributeError):
        return {"status": "invalid", "reason": "Managed target identities are invalid", "deployment_authorized": False}
    errors = compare(build, test, approval, digest, expected_test, now)
    issues = list(errors)
    test_state = test.get("status") if test.get("status") in ("succeeded", "failed", "pending") else "unknown"
    prod_state, link = "not-recorded", "not-recorded"
    if prod is not None:
        keys = {"digest", "target", "run_id", "status", "test_run_id"}
        if not isinstance(prod, dict) or set(prod) != keys or prod.get("status") not in ("succeeded", "failed", "pending") or not isinstance(prod.get("run_id"), str) or not prod["run_id"].strip():
            return {"status": "invalid", "reason": "PROD record is invalid", "deployment_authorized": False}
        prod_state = prod["status"]
        if prod["digest"] != digest:
            issues.append("PROD artifact digest differs from the build")
        if prod["target"] != expected_prod:
            issues.append("PROD record differs from the managed target")
        if prod["test_run_id"] != test.get("run_id"):
            issues.append("PROD record does not reference the TEST run")
        link = "consistent-unverified" if not errors and prod["digest"] == digest and prod["target"] == expected_prod and prod["test_run_id"] == test.get("run_id") else "mismatch-or-incomplete"
    def recorded_id(value: object) -> str | None:
        try:
            identifier = UUID(value) if isinstance(value, str) else None
            return str(identifier) if identifier and identifier.int else None
        except (ValueError, TypeError, AttributeError):
            return None
    def recorded_digest(value: object) -> str | None:
        return value if isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) else None
    return {"status": "recorded-unverified", "artifact_sha256": digest, "source_revision": revision, "test": {"workspace_id": expected_test, "recorded_workspace_id": recorded_id(test.get("target")), "artifact_sha256": recorded_digest(test.get("digest")), "recorded_verification": test_state, "record_matches_target": test.get("target") == expected_test}, "prod": {"workspace_id": expected_prod, "recorded_workspace_id": recorded_id(prod.get("target")) if prod is not None else None, "artifact_sha256": recorded_digest(prod.get("digest")) if prod is not None else None, "recorded_verification": prod_state}, "promotion_link": link, "test_and_approval_consistent": not errors, "linkage_issues": issues, "records_authenticated": False, "deployment_authorized": False}

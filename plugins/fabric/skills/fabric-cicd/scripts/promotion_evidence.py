"""Compare release evidence fields; caller must authenticate all evidence sources."""
from __future__ import annotations

import re
from datetime import datetime, timezone


def compare(build: object, test: object, approval: object, requested_digest: object, expected_test_target: object, now: datetime) -> list[str]:
    """Check provenance linkage only, without granting authorization or performing I/O."""
    errors: list[str] = []
    def check_object(value: object, keys: set[str], label: str) -> dict:
        if not isinstance(value, dict) or set(value) != keys:
            errors.append(f"{label} evidence is missing or malformed")
            return {}
        return value
    build = check_object(build, {"digest", "revision", "producer", "run_id", "expires_at"}, "Build")
    test = check_object(test, {"digest", "producer", "build_run_id", "run_id", "target", "status"}, "TEST")
    approval = check_object(approval, {"digest", "producer", "build_run_id", "run_id", "test_run_id", "status"}, "Approval")
    digest = build.get("digest")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        errors.append("Build digest is invalid")
    if not isinstance(build.get("revision"), str) or not re.fullmatch(r"[a-f0-9]{40}", build["revision"]):
        errors.append("Build revision is invalid")
    for label, value in (("build producer", build.get("producer")), ("build run", build.get("run_id")), ("TEST run", test.get("run_id")), ("TEST target", test.get("target")), ("approval run", approval.get("run_id"))):
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{label} is missing")
    if not isinstance(requested_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", requested_digest) or any(value != digest for value in (test.get("digest"), approval.get("digest"), requested_digest)):
        errors.append("Artifact digests do not match")
    if test.get("producer") != build.get("producer") or approval.get("producer") != build.get("producer"):
        errors.append("Evidence producer does not match the build")
    if test.get("build_run_id") != build.get("run_id") or approval.get("build_run_id") != build.get("run_id"):
        errors.append("Evidence does not reference the build run")
    if approval.get("test_run_id") != test.get("run_id"):
        errors.append("Approval does not reference the TEST run")
    if not isinstance(expected_test_target, str) or not expected_test_target.strip() or test.get("target") != expected_test_target:
        errors.append("TEST evidence does not match the approved target")
    if test.get("status") != "succeeded" or approval.get("status") != "approved":
        errors.append("TEST verification or approval is incomplete")
    try:
        expires = datetime.fromisoformat(build.get("expires_at", "").replace("Z", "+00:00"))
        if expires.tzinfo is None or now.tzinfo is None or expires <= now.astimezone(timezone.utc):
            raise ValueError
    except (AttributeError, TypeError, ValueError):
        errors.append("Artifact retention is expired or invalid")
    return errors

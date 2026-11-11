"""Check immutable artifact and independently authenticated promotion evidence.

The caller must authenticate the artifact digest, expected producer and build
run, and the evidence records using the protected platform. This pure helper
cannot authenticate evidence and never authorizes or performs deployment.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime

sys.dont_write_bytecode = True
from promotion_evidence import compare
from validate_snapshot import inspect as verify


def check(data: bytes, digest: object, build: object, test: object, approval: object, *, expected_producer: object, expected_build_run: object, expected_revision: object, expected_test_target: object, now: datetime) -> dict:
    errors: list[str] = []
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        return {"status": "blocked", "errors": ["Trusted artifact digest is required"]}
    if not isinstance(expected_producer, str) or not expected_producer.strip() or not isinstance(expected_build_run, str) or not expected_build_run.strip():
        errors.append("Expected trusted producer and build run are required")
    if not isinstance(expected_revision, str) or not re.fullmatch(r"[a-f0-9]{40}", expected_revision):
        errors.append("Expected source revision is invalid")
    try:
        artifact = verify(data, digest)
    except (ValueError, TypeError):
        return {"status": "blocked", "errors": ["Artifact digest or archive integrity could not be verified"]}
    if artifact["source_revision"] != expected_revision:
        errors.append("Artifact source revision does not match the expected revision")
    if not isinstance(build, dict) or build.get("producer") != expected_producer or build.get("run_id") != expected_build_run or build.get("revision") != expected_revision:
        errors.append("Build provenance does not match the expected producer, run and revision")
    errors.extend(compare(build, test, approval, digest, expected_test_target, now))
    if errors:
        return {"status": "blocked", "errors": errors}
    return {"status": "consistent-unverified", "artifact_sha256": digest, "source_revision": artifact["source_revision"], "deployment_authorized": False}

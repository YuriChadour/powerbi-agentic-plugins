"""Validate a proposed prior artifact against caller-authenticated history.

No state is changed; a consistent record is not protected authorization.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from uuid import UUID

sys.dont_write_bytecode = True
from validate_snapshot import inspect as verify


def assess(data: bytes, digest: object, record: object, *, target: object, producer: object, now: datetime) -> dict:
    errors = []
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        return {"status": "blocked", "errors": ["A trusted artifact digest is required"]}
    if not isinstance(target, str) or not target.strip() or not isinstance(producer, str) or not producer.strip():
        return {"status": "blocked", "errors": ["Expected target and producer are required"]}
    try:
        artifact = verify(data, digest)
    except (ValueError, TypeError):
        return {"status": "blocked", "errors": ["Artifact digest or archive integrity could not be verified"]}
    required = {"digest", "source_revision", "target", "producer", "run_id", "verification", "verified_at", "expires_at"}
    if not isinstance(record, dict) or set(record) != required:
        return {"status": "blocked", "errors": ["Verification history is missing or malformed"]}
    if record["digest"] != digest or record["source_revision"] != artifact["source_revision"] or record["target"] != target or record["producer"] != producer:
        errors.append("Artifact, source, target or producer differs from verification history")
    run_id = record["run_id"]
    try:
        if not isinstance(run_id, str):
            raise ValueError
        if re.fullmatch(r"[1-9][0-9]{0,18}", run_id):
            safe_run_id = run_id
        else:
            parsed_run = UUID(run_id)
            if not parsed_run.int:
                raise ValueError
            safe_run_id = str(parsed_run)
    except (ValueError, TypeError, AttributeError):
        safe_run_id = None
    if record["verification"] != "succeeded" or safe_run_id is None:
        errors.append("A successful verification run is required")
    try:
        verified = datetime.fromisoformat(record["verified_at"].replace("Z", "+00:00"))
        expires = datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00"))
        if verified.tzinfo is None or expires.tzinfo is None or now.tzinfo is None or verified > now.astimezone(timezone.utc) or expires <= now.astimezone(timezone.utc) or verified >= expires:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        errors.append("Verification time or retention expiry is invalid")
    if errors:
        return {"status": "blocked", "errors": errors}
    return {"status": "candidate-unverified", "artifact_sha256": digest, "source_revision": artifact["source_revision"], "prior_verification": {"status": "succeeded", "run_id": safe_run_id, "verified_at": verified.isoformat(), "expires_at": expires.isoformat()}, "approval_required": True, "target_preflight_required": True, "deletions_authorized": False}

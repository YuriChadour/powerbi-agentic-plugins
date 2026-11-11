"""Compare saved intent with freshly observed state before a possible resume.

The caller authenticates all observations and holds a platform-enforced lock;
this pure comparison is not a lock, an authorization, or a write operation.
"""
from __future__ import annotations

import re
from uuid import UUID


def compare(plan: object, observed: object) -> dict:
    plan_keys = {"version", "target_id", "revision", "contract_sha256", "roles", "protected_resources", "lock_id", "run_id"}
    observed_keys = plan_keys | {"access", "lock_held"}
    if not isinstance(plan, dict) or set(plan) != plan_keys or not isinstance(observed, dict) or set(observed) != observed_keys:
        return {"status": "blocked", "reason": "Resume plan or fresh observations are incomplete"}
    if type(plan["version"]) is not int or plan["version"] != 1 or type(observed["version"]) is not int or observed["version"] != 1:
        return {"status": "blocked", "reason": "Resume record version is invalid"}
    try:
        target = UUID(plan["target_id"])
        if not target.int or target != UUID(observed["target_id"]):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "blocked", "reason": "Target identity has changed or is invalid"}
    for key, length in (("revision", 40), ("contract_sha256", 64)):
        if not isinstance(plan[key], str) or not re.fullmatch(r"[a-f0-9]{%d}" % length, plan[key]) or observed[key] != plan[key]:
            return {"status": "blocked", "reason": "Source revision or target contract has changed"}
    roles = plan["roles"]
    if not isinstance(roles, dict) or not roles or any(not isinstance(key, str) or not isinstance(value, str) or value not in ("Admin", "Member", "Contributor", "Viewer") for key, value in roles.items()):
        return {"status": "blocked", "reason": "Required roles are missing or malformed"}
    try:
        identities = [UUID(key) for key in roles]
        if any(not identity.int for identity in identities) or len(set(identities)) != len(identities):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return {"status": "blocked", "reason": "Required role identities are invalid"}
    if observed["roles"] != roles:
        return {"status": "blocked", "reason": "Required principal roles have changed"}
    protected = plan["protected_resources"]
    if not isinstance(protected, dict) or not protected or any(not isinstance(key, str) or not key.strip() or not isinstance(value, str) or not value.strip() for key, value in protected.items()) or observed["protected_resources"] != protected:
        return {"status": "blocked", "reason": "Protected resources are missing or have changed"}
    if any(not isinstance(plan[key], str) or not plan[key].strip() or observed[key] != plan[key] for key in ("lock_id", "run_id")) or observed["lock_held"] is not True or observed["access"] != "authorized":
        return {"status": "blocked", "reason": "Current lock ownership or authorization is unavailable"}
    return {"status": "consistent-unverified", "resume_authorized": False}

"""Generate pending verification tasks, separate from verification evidence."""
from __future__ import annotations

from manual_evidence import required_checks
from scan_sources import contains_secret
from validate_target_contract import validate


def build(contract: object) -> dict:
    if validate(contract):
        raise ValueError("A valid target contract is required")
    target = contract["target"]
    kind = "id" if target.get("workspace_id") else "name"
    selector = target["workspace_id"] if kind == "id" else target["workspace_name"]
    paths = [item["path"] for item in contract["managed_items"]]
    if contains_secret(selector) or any(contains_secret(path) for path in paths):
        raise ValueError("Task-list inputs contain credential-like content")
    identifiers = required_checks(contract)
    tasks = [{"id": key, "kind": key, "status": "pending"} for key in identifiers[:4]]
    tasks.extend({"id": key, "kind": "item", "item_path": path, "status": "pending"} for key, path in zip(identifiers[4:], paths))
    return {"version": 1, "status": "pending", "target_class": target["class"], "target_selector": {"kind": kind, "value": selector}, "source_revision": contract["source"]["revision"].lower(), "runtime_selected": contract["verification"]["runtime_selected"], "checks": tasks, "verification_authenticated": False}

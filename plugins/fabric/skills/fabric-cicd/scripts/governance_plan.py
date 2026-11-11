"""Compare explicit Azure DevOps resource requirements with trusted inventory.

This module does not query Azure DevOps or authorize changes. Callers must
authenticate inventory provenance and only mark a resource type complete after
reading every page within the relevant organization and project.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from scan_sources import contains_secret

KINDS = {"branch_policy", "environment", "service_connection", "variable_group", "agent_pool", "protected_check"}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._/-]{0,127}\Z")
VALUE = re.compile(r"[A-Za-z0-9/!*][A-Za-z0-9 ._/!*;-]{0,511}\Z")


def compare(required: object, inventory: object, complete_kinds: object) -> dict:
    """Return a redacted diff; unknown inventory never implies a missing resource."""
    if not isinstance(required, list) or not isinstance(inventory, list) or not isinstance(complete_kinds, list):
        raise ValueError("Governance inputs must be lists")
    if any(not isinstance(kind, str) or kind not in KINDS for kind in complete_kinds) or len(set(complete_kinds)) != len(complete_kinds):
        raise ValueError("Inventory completeness declaration is invalid")

    def index(entries: list) -> dict:
        result = {}
        for item in entries:
            if not isinstance(item, dict) or set(item) != {"kind", "name", "scope", "configuration"}:
                raise ValueError("Resource entries have missing or unsupported fields")
            kind, name, scope, config = (item[key] for key in ("kind", "name", "scope", "configuration"))
            if not isinstance(kind, str) or kind not in KINDS or not isinstance(name, str) or not NAME.fullmatch(name) or contains_secret(name) or scope not in ("fabric", "power-bi"):
                raise ValueError("Resource identity or scope is invalid")
            if not isinstance(config, dict) or any(not isinstance(k, str) or not NAME.fullmatch(k) or not isinstance(v, (str, bool)) or (isinstance(v, str) and not VALUE.fullmatch(v)) for k, v in config.items()):
                raise ValueError("Resource configuration must contain simple non-secret references")
            if any(any(word in key.casefold() for word in ("secret", "password", "token", "credential", "connectionstring")) for key in config):
                raise ValueError("Sensitive configuration fields are not accepted")
            if any(isinstance(value, str) and contains_secret(value) for value in config.values()):
                raise ValueError("Credential-like values are not accepted")
            key = (kind, name.casefold(), scope)
            if key in result:
                raise ValueError("Resource identity is duplicated")
            result[key] = item
        return result

    desired, observed = index(required), index(inventory)
    result = []
    for key, item in sorted(desired.items()):
        actual = observed.get(key)
        if actual is None:
            other_scope_exists = any(observed_key[:2] == key[:2] for observed_key in observed)
            state = "unknown" if key[0] not in complete_kinds else "conflict" if other_scope_exists else "missing"
        elif key[0] not in complete_kinds:
            state = "unknown"
        else:
            state = "matched" if actual["configuration"] == item["configuration"] else "conflict"
        result.append({"kind": item["kind"], "name": item["name"], "scope": item["scope"], "status": state})
    return {"status": "planned-unverified", "resources": result, "external_writes": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare non-secret Azure DevOps resource requirements and supplied inventory without writes")
    parser.add_argument("requirements", type=Path, help="JSON array of required resources")
    parser.add_argument("inventory", type=Path, help="JSON object with resources and caller-declared complete_kinds")
    args = parser.parse_args()
    try:
        required = json.loads(args.requirements.read_text(encoding="utf-8"))
        inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
        if not isinstance(inventory, dict) or set(inventory) != {"resources", "complete_kinds"}:
            raise ValueError
        report = compare(required, inventory["resources"], inventory["complete_kinds"])
    except (OSError, UnicodeError, ValueError, TypeError):
        parser.exit(1, "Cannot compare governance inputs; check their non-secret schema and inventory completeness.\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

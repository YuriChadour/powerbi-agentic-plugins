"""Prepare a read-only, target-specific Azure DevOps permission diff."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from azure_devops_permissions import inspect as inspect_permissions
from scan_sources import contains_secret
from strict_json import loads as strict_loads


def plan(organization: object, project: object, scope: object, requirements: object, *, reader=inspect_permissions) -> dict:
    """Report narrowly scoped changes; never configure or grant permissions."""
    invalid = {"status": "invalid", "external_writes": False}
    if (scope not in ("fabric", "power-bi") or not isinstance(organization, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization)
            or not isinstance(project, str) or not project.strip() or project != project.strip()
            or len(project) > 128 or project in (".", "..") or any(char in project for char in "/\\?#%")
            or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in project) or contains_secret(project)
            or not isinstance(requirements, list) or not requirements or len(requirements) > 100):
        return invalid
    seen = set()
    for item in requirements:
        if not isinstance(item, dict) or set(item) != {"resource_type", "resource_id", "pipeline_id"}:
            return invalid
        kind, identifier, pipeline = item["resource_type"], item["resource_id"], item["pipeline_id"]
        if kind not in ("environment", "endpoint", "variablegroup", "queue") or not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", identifier) or type(pipeline) is not int or pipeline <= 0 or (kind, identifier, pipeline) in seen:
            return invalid
        seen.add((kind, identifier, pipeline))
    try:
        observed = reader(organization, project, requirements)
        entries = observed.get("resources") if isinstance(observed, dict) else None
        if observed.get("status") not in ("observed", "observed-partial") or not isinstance(entries, list) or len(entries) != len(requirements):
            raise ValueError
        changes = []
        for index, (requested, entry) in enumerate(zip(requirements, entries), 1):
            if not isinstance(entry, dict) or entry.get("requirement_index") != index:
                raise ValueError
            access, open_access = entry.get("explicit_pipeline_access"), entry.get("open_access")
            if entry.get("status") != "observed" or open_access == "unknown" or access not in ("authorized", "not-authorized", "not-observed"):
                action = "unknown"
            elif open_access is True:
                action = "conflict-open-access"
            elif open_access is not False:
                action = "unknown"
            else:
                action = "unchanged" if access == "authorized" else "authorize-selected-pipeline"
            changes.append({**requested, "observed_access": access if access in ("authorized", "not-authorized", "not-observed") else "unknown", "open_access": open_access if type(open_access) is bool else "unknown", "action": action})
        blocked = any(item["action"] in ("unknown", "conflict-open-access") for item in changes)
        return {"status": "blocked" if blocked else "planned-unverified", "organization": organization, "project": project, "scope": scope, "changes": changes, "resource_ownership_verified": False, "checks_and_identities_verified": False, "external_writes": False, "deployment_authorized": False}
    except Exception:
        return {"status": "unknown", "reason": "Pipeline permission inventory could not be compared", "external_writes": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read and review selected pipeline permissions without changes")
    parser.add_argument("mode", choices=("plan", "save-plan"))
    parser.add_argument("--organization", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--scope", choices=("fabric", "power-bi"), required=True)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None):
        parser.error("save-plan alone requires --output")
    try:
        if args.requirements.stat().st_size > 1024 * 1024:
            raise ValueError
        requirements = strict_loads(args.requirements.read_text(encoding="utf-8-sig"))
        result = plan(args.organization, args.project, args.scope, requirements)
        if args.mode == "save-plan":
            if result["status"] != "planned-unverified":
                raise ValueError
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(result, stream, indent=2, sort_keys=True)
                stream.write("\n")
            print(json.dumps({"status": "saved", "external_writes": False}))
        else:
            print(json.dumps(result, indent=2, sort_keys=True))
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot read or save the selected permission plan.\n")
    return 0 if result["status"] == "planned-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

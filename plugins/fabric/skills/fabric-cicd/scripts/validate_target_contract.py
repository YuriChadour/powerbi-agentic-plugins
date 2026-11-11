"""Validate non-secret inputs for a target-specific bootstrap plan."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path, PurePosixPath
from uuid import UUID


def validate(value: object) -> list[str]:
    errors: list[str] = []
    def obj(data: object, required: set[str], optional: set[str], label: str) -> dict:
        if not isinstance(data, dict):
            errors.append(f"{label} must be an object")
            return {}
        if not required.issubset(data) or set(data) - required - optional:
            errors.append(f"{label} has missing or unsupported fields")
        return data
    def text(data: object, label: str) -> None:
        if not isinstance(data, str) or not data.strip():
            errors.append(f"{label} must be a nonempty string")
    def identifier(data: object, label: str) -> str | None:
        try:
            parsed = UUID(data) if isinstance(data, str) else None
            if parsed is None or parsed.int == 0:
                raise ValueError
            return str(parsed)
        except ValueError:
            errors.append(f"{label} must be a nonzero UUID")
            return None
    def relative(data: object, label: str) -> None:
        if not isinstance(data, str) or not data.strip():
            errors.append(f"{label} must be a repository-relative path")
            return
        path = PurePosixPath(data.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or ":" in data or any(ord(char) < 32 or ord(char) == 127 for char in data):
            errors.append(f"{label} must be a repository-relative path")

    root = obj(value, {"version", "source", "target", "managed_items", "identities", "deployment", "verification", "evidence", "timeout_seconds"}, {"connections", "binding_mappings"}, "contract")
    if type(root.get("version")) is not int or root.get("version") != 1:
        errors.append("version must be 1")
    source = obj(root.get("source"), {"repository", "source_root", "branch", "revision"}, set(), "source")
    text(source.get("repository"), "source.repository")
    relative(source.get("source_root"), "source.source_root")
    text(source.get("branch"), "source.branch")
    if not isinstance(source.get("revision"), str) or not re.fullmatch(r"[a-fA-F0-9]{40}", source["revision"]):
        errors.append("source.revision must be a full 40-character revision")
    target = obj(root.get("target"), {"class", "lakehouse"}, {"workspace_id", "workspace_name", "capacity_id"}, "target")
    if target.get("class") not in ("rehearsal", "test", "prod"):
        errors.append("target.class must be rehearsal, test or prod")
    workspace_id = target.get("workspace_id")
    if "workspace_id" in target:
        identifier(workspace_id, "target.workspace_id")
    if "workspace_name" in target:
        text(target.get("workspace_name"), "target.workspace_name")
    if workspace_id is None and "workspace_name" not in target:
        errors.append("target requires a workspace ID or name")
    if workspace_id is not None and "workspace_name" in target:
        errors.append("supply one workspace selector; resolve and compare additional names during preflight")
    if workspace_id is None and "capacity_id" not in target:
        errors.append("workspace creation requires an explicit capacity ID")
    if "capacity_id" in target:
        identifier(target["capacity_id"], "target.capacity_id")
    lakehouse = obj(target.get("lakehouse"), {"name"}, {"id"}, "target.lakehouse")
    text(lakehouse.get("name"), "target.lakehouse.name")
    if "id" in lakehouse:
        identifier(lakehouse["id"], "target.lakehouse.id")
    items = root.get("managed_items")
    if not isinstance(items, list) or not items:
        errors.append("managed_items must be a nonempty list")
        items = []
    names = set()
    normalized_names = set()
    dependencies = {}
    for i, entry in enumerate(items):
        label = f"managed_items[{i}]"
        item = obj(entry, {"path", "type", "dependencies"}, set(), label)
        path = item.get("path")
        relative(path, label + ".path")
        text(item.get("type"), label + ".type")
        if isinstance(item.get("type"), str) and item["type"].casefold() in ("report", "semanticmodel", "paginatedreport"):
            errors.append(label + ".type belongs to the separate Power BI deployment scope")
        deps = item.get("dependencies")
        if not isinstance(deps, list) or any(not isinstance(x, str) or not x.strip() for x in deps):
            errors.append(label + ".dependencies must be a list of item paths")
            deps = []
        if isinstance(path, str) and path:
            if path in names:
                errors.append(label + ".path is duplicated")
            normalized_path = path.replace("\\", "/").strip("/").casefold()
            if normalized_path in normalized_names:
                errors.append(label + ".path collides with another managed item")
            normalized_names.add(normalized_path)
            names.add(path)
            dependencies[path] = deps
    for path, deps in dependencies.items():
        if any(dep not in dependencies for dep in deps):
            errors.append("managed item dependencies contain an unresolved path")
    visiting, visited = set(), set()
    def cycle(node: str) -> bool:
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        found = any(cycle(dep) for dep in dependencies[node] if dep in dependencies)
        visiting.remove(node)
        visited.add(node)
        return found
    if any(cycle(node) for node in dependencies if node not in visited):
        errors.append("managed item dependencies contain a cycle")
    approved_connection_ids = set()
    if "connections" in root:
        connections = root["connections"]
        if not isinstance(connections, list):
            errors.append("connections must be a list of approved connection UUIDs")
        else:
            connection_ids = [identifier(value, f"connections[{i}]") for i, value in enumerate(connections)]
            present = [value for value in connection_ids if value]
            approved_connection_ids = set(present)
            if len(set(present)) != len(present):
                errors.append("connections contain duplicate IDs")
    if "binding_mappings" in root:
        mappings = root["binding_mappings"]
        if not isinstance(mappings, list):
            errors.append("binding_mappings must be a list when supplied")
        else:
            seen_mappings = set()
            for i, entry in enumerate(mappings):
                label = f"binding_mappings[{i}]"
                mapping = obj(entry, {"kind", "item_type", "item_path", "source_id", "target_id"}, {"expected_occurrences"}, label)
                kind, item_type = mapping.get("kind"), mapping.get("item_type")
                if kind not in ("workspace", "lakehouse", "connection") or item_type not in ("Notebook", "DataPipeline"):
                    errors.append(label + " has an unsupported kind or item type")
                elif item_type not in {item.get("type") for item in items if isinstance(item, dict) and isinstance(item.get("type"), str)}:
                    errors.append(label + " item type is outside the selected managed scope")
                item_path = mapping.get("item_path")
                relative(item_path, label + ".item_path")
                if isinstance(item_path, str) and any(char in item_path for char in "*?[]"):
                    errors.append(label + ".item_path must not contain wildcard characters")
                if isinstance(item_path, str) and isinstance(item_type, str) and not item_path.endswith("." + item_type):
                    errors.append(label + ".item_path must match the declared item type")
                if "expected_occurrences" in mapping and (type(mapping["expected_occurrences"]) is not int or not 1 <= mapping["expected_occurrences"] <= 1000):
                    errors.append(label + ".expected_occurrences must be an integer from 1 to 1000")
                selected_items = [item for item in items if isinstance(item, dict) and item.get("path") == item_path and item.get("type") == item_type]
                if len(selected_items) != 1:
                    errors.append(label + " must identify one selected item of the declared type")
                source_value = mapping.get("source_id")
                if kind == "workspace" and item_type == "DataPipeline" and isinstance(source_value, str) and source_value == "00000000-0000-0000-0000-000000000000":
                    source_id = source_value
                else:
                    source_id = identifier(source_value, label + ".source_id")
                target_id = identifier(mapping.get("target_id"), label + ".target_id")
                for field in ("source_id", "target_id"):
                    value = mapping.get(field)
                    if isinstance(value, str):
                        try:
                            if str(UUID(value)) != value.lower():
                                raise ValueError
                        except ValueError:
                            errors.append(label + "." + field + " must be a canonical UUID")
                if source_id and isinstance(item_path, str):
                    key = (item_path.replace("\\", "/").casefold(), source_id)
                    if key in seen_mappings:
                        errors.append("binding mappings contain duplicate source references for an item type")
                    seen_mappings.add(key)
                if target_id and kind == "workspace":
                    selected = workspace_id if workspace_id is not None else ""
                    if not isinstance(selected, str) or selected.lower() != target_id:
                        errors.append(label + " must target the explicitly selected workspace ID")
                if target_id and kind == "lakehouse":
                    selected = lakehouse.get("id", "")
                    if not isinstance(selected, str) or selected.lower() != target_id:
                        errors.append(label + " must target the explicitly selected Lakehouse ID")
                if target_id and kind == "connection":
                    if target_id not in approved_connection_ids:
                        errors.append(label + " must target an approved connection ID")
    identities = root.get("identities")
    if not isinstance(identities, list) or not identities:
        errors.append("identities must contain approved principal object IDs and roles")
        identities = []
    seen = set()
    for i, entry in enumerate(identities):
        identity = obj(entry, {"object_id", "role"}, {"principal_type"}, f"identities[{i}]")
        ident = identifier(identity.get("object_id"), f"identities[{i}].object_id")
        if identity.get("role") not in ("Admin", "Member", "Contributor", "Viewer"):
            errors.append(f"identities[{i}].role is invalid")
        if "principal_type" in identity and identity["principal_type"] not in ("User", "ServicePrincipal", "Group", "ServicePrincipalProfile"):
            errors.append(f"identities[{i}].principal_type is invalid")
        if ident in seen and ident:
            errors.append("identities contain duplicate principal object IDs")
        if ident:
            seen.add(ident)
    deployment = obj(root.get("deployment"), {"organization", "project", "pipeline", "environment", "identity_reference", "write_guard"}, {"tenant_id", "client_id", "key_vault"}, "deployment")
    for key in ("organization", "project", "pipeline", "environment", "identity_reference"):
        text(deployment.get(key), "deployment." + key)
    if ("tenant_id" in deployment) != ("client_id" in deployment):
        errors.append("deployment.tenant_id and deployment.client_id must be supplied together")
    for key in ("tenant_id", "client_id"):
        if key in deployment:
            identifier(deployment[key], "deployment." + key)
    if "key_vault" in deployment:
        vault = obj(deployment["key_vault"], {"name", "secret_name"}, set(), "deployment.key_vault")
        if not isinstance(vault.get("name"), str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{1,22}[A-Za-z0-9]", vault["name"]):
            errors.append("deployment.key_vault.name is invalid")
        if not isinstance(vault.get("secret_name"), str) or not re.fullmatch(r"[A-Za-z0-9-]{1,127}", vault["secret_name"]):
            errors.append("deployment.key_vault.secret_name is invalid")
    target_class = target.get("class")
    guard = deployment.get("write_guard")
    if target_class == "rehearsal":
        valid_guard = isinstance(guard, str) and re.fullmatch(r"ALLOW_FABRIC_[A-Z][A-Z0-9_]*_WRITE", guard) is not None and guard not in {"ALLOW_FABRIC_DEV_WRITE", "ALLOW_FABRIC_TEST_WRITE", "ALLOW_FABRIC_PROD_WRITE"}
    else:
        valid_guard = guard == {"test": "ALLOW_FABRIC_TEST_WRITE", "prod": "ALLOW_FABRIC_PROD_WRITE"}.get(target_class) if isinstance(target_class, str) else False
    if not valid_guard:
        errors.append("deployment.write_guard must match the target class")
    verification = obj(root.get("verification"), {"runtime_selected"}, set(), "verification")
    if type(verification.get("runtime_selected")) is not bool:
        errors.append("verification.runtime_selected must be boolean")
    evidence = obj(root.get("evidence"), {"location", "retention_days"}, set(), "evidence")
    text(evidence.get("location"), "evidence.location")
    if type(evidence.get("retention_days")) is not int or evidence["retention_days"] < 1:
        errors.append("evidence.retention_days must be a positive integer")
    if type(root.get("timeout_seconds")) is not int or root["timeout_seconds"] < 1:
        errors.append("timeout_seconds must be a positive integer")
    return errors


def main() -> int:
    from strict_json import loads as strict_loads
    parser = argparse.ArgumentParser(description="Validate a non-secret target bootstrap contract")
    parser.add_argument("contract", type=Path)
    args = parser.parse_args()
    try:
        value = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        parser.exit(2, "Cannot read target contract as JSON.\n")
    errors = validate(value)
    for error in errors:
        print(error)
    if errors:
        return 1
    print("Target inputs are structurally valid; target and permissions remain unverified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

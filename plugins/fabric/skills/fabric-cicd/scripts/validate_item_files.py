"""Validate required Fabric Git item files, without claiming schema validation."""
from __future__ import annotations

from uuid import UUID

from strict_json import loads as strict_loads


def validate(item_type: str, paths: set[str]) -> list[str]:
    required = {"Lakehouse": "lakehouse.metadata.json", "Notebook": "notebook-content.py", "DataPipeline": "pipeline-content.json"}
    if item_type not in required:
        return ["Item type is not supported"]
    if not isinstance(paths, set) or any(not isinstance(path, str) for path in paths):
        return ["Item file inventory is invalid"]
    errors = []
    if required[item_type] not in paths:
        errors.append("Item is missing its required definition file")
    current = ".platform" in paths
    legacy = {"item.metadata.json", "item.config.json"} <= paths
    if (current and ("item.metadata.json" in paths or "item.config.json" in paths)) or (not current and not legacy):
        errors.append("Item requires .platform or both legacy Git metadata files, without mixing versions")
    return errors


def validate_metadata(item_type: str, logical_id: str, files: dict[str, bytes]) -> list[str]:
    """Compare Git system metadata with the declared type and logical ID."""
    try:
        if ".platform" in files:
            platform = strict_loads(files[".platform"])
            metadata, config = platform["metadata"], platform["config"]
        else:
            metadata = strict_loads(files["item.metadata.json"])
            config = strict_loads(files["item.config.json"])
        if not isinstance(metadata, dict) or not isinstance(config, dict):
            raise ValueError
        if metadata.get("type") != item_type or not isinstance(metadata.get("displayName"), str) or not metadata["displayName"].strip():
            raise ValueError
        if UUID(config["logicalId"]) != UUID(logical_id):
            raise ValueError
    except (KeyError, TypeError, ValueError, UnicodeError, AttributeError, RecursionError):
        return ["Git metadata type, display name or logical ID does not match the contract"]
    return []


def validate_definition(item_type: str, content: bytes) -> list[str]:
    """Check basic documented JSON shapes, not workload-specific schemas."""
    if item_type == "Notebook":
        return []
    try:
        definition = strict_loads(content)
        if not isinstance(definition, dict):
            raise ValueError
        if item_type == "Lakehouse":
            if "defaultSchema" in definition and (not isinstance(definition["defaultSchema"], str) or not definition["defaultSchema"].strip()):
                raise ValueError
        elif item_type == "DataPipeline":
            properties = definition.get("properties")
            if not isinstance(properties, dict):
                raise ValueError
            activities = properties.get("activities", [])
            if not isinstance(activities, list):
                raise ValueError
            names = set()
            for activity in activities:
                if not isinstance(activity, dict) or not isinstance(activity.get("name"), str) or not activity["name"].strip() or not isinstance(activity.get("type"), str) or not activity["type"].strip() or not isinstance(activity.get("typeProperties"), dict) or activity["name"] in names:
                    raise ValueError
                names.add(activity["name"])
        else:
            raise ValueError
    except (TypeError, ValueError, UnicodeError, RecursionError):
        return ["Item definition has an invalid basic structure"]
    return []

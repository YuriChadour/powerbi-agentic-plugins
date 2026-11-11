"""Compare resolved deployment targets with explicitly configured workspaces."""
from __future__ import annotations

from uuid import UUID


def validate_target(target_class: object, target_id: object, workspaces: object) -> list[str]:
    if target_class not in ("rehearsal", "test", "prod"):
        return ["Target class is invalid"]
    if not isinstance(workspaces, dict) or set(workspaces) != {"dev", "test", "prod"}:
        return ["DEV, TEST and PROD workspace IDs are required"]
    def parsed(value: object) -> UUID:
        if not isinstance(value, str):
            raise ValueError
        result = UUID(value)
        if not result.int:
            raise ValueError
        return result
    try:
        target = parsed(target_id)
        ids = {name: parsed(value) for name, value in workspaces.items()}
    except (ValueError, AttributeError, TypeError):
        return ["Target or workspace identity is invalid"]
    if len(set(ids.values())) != 3:
        return ["DEV, TEST and PROD workspace IDs must be distinct"]
    if target == ids["dev"]:
        return ["Release targets cannot be DEV"]
    if target_class == "rehearsal" and target in ids.values():
        return ["A rehearsal target must be isolated from configured environments"]
    if target_class in ("test", "prod") and target != ids[target_class]:
        return ["Resolved target does not match the selected environment"]
    return []

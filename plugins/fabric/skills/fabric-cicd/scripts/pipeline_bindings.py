"""Check explicitly selected pipeline JSON references without executing a pipeline.

The caller must obtain an authentic target definition and enumerate all relevant
paths; a matching subset does not prove complete dependency coverage.
"""
from __future__ import annotations

import json
import re
from uuid import UUID

from reference_id import parse as parse_reference


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def assess(source: object, references: object, *, workspace_id: object, lakehouse_id: object, connection_ids: object) -> dict:
    try:
        if not isinstance(source, str) or not isinstance(references, list) or not references or not isinstance(connection_ids, list):
            raise ValueError
        workspace, lakehouse = UUID(workspace_id), UUID(lakehouse_id)
        connections = {UUID(value) for value in connection_ids}
        if not workspace.int or not lakehouse.int or any(not value.int for value in connections) or len(connections) != len(connection_ids):
            raise ValueError
        definition = json.loads(source, object_pairs_hook=_object)
        if not isinstance(definition, dict):
            raise ValueError
        seen, checks = set(), []
        for index, reference in enumerate(references, 1):
            if not isinstance(reference, dict) or set(reference) != {"path", "kind"}:
                raise ValueError
            pointer, kind = reference["path"], reference["kind"]
            if not isinstance(pointer, str) or not pointer.startswith("/") or "%" in pointer or re.search(r"~(?![01])", pointer) or kind not in ("workspace", "lakehouse", "connection") or pointer in seen:
                raise ValueError
            seen.add(pointer)
            value = definition
            try:
                for token in pointer[1:].split("/"):
                    token = token.replace("~1", "/").replace("~0", "~")
                    if isinstance(value, list):
                        if not re.fullmatch(r"0|[1-9][0-9]*", token):
                            raise KeyError
                        value = value[int(token)]
                    elif isinstance(value, dict):
                        value = value[token]
                    else:
                        raise KeyError
                identifier = parse_reference(value)
                match = identifier == workspace if kind == "workspace" else identifier == lakehouse if kind == "lakehouse" else identifier in connections
                status = "matched" if match else "mismatch"
            except (KeyError, IndexError, ValueError, UnicodeError, AttributeError, TypeError):
                status = "unknown"
            checks.append({"reference_index": index, "kind": kind, "status": status})
        overall = "mismatch" if any(check["status"] == "mismatch" for check in checks) else "unknown" if any(check["status"] == "unknown" for check in checks) else "matched-unverified"
        return {"status": overall, "checks": checks, "complete_coverage_verified": False, "deployment_authorized": False}
    except (ValueError, TypeError, AttributeError, RecursionError):
        return {"status": "unknown", "reason": "Pipeline definition or selected reference contract is invalid"}

"""Compare a Fabric Git notebook's declared default Lakehouse to a target."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from uuid import UUID

from reference_id import parse as parse_reference


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate metadata key")
        result[key] = value
    return result


def assess(source: object, workspace_id: object, lakehouse_id: object) -> dict:
    try:
        workspace = UUID(workspace_id) if isinstance(workspace_id, str) else None
        lakehouse = UUID(lakehouse_id) if isinstance(lakehouse_id, str) else None
        if workspace is None or lakehouse is None or not workspace.int or not lakehouse.int or not isinstance(source, str):
            raise ValueError
        groups, current = [], []
        for line in source.splitlines():
            match = re.match(r"^\s*#\s*META(?:\s(.*))?$", line)
            if match:
                current.append(match.group(1) or "")
            elif current:
                groups.append("\n".join(current))
                current = []
        if current:
            groups.append("\n".join(current))
        bindings = []
        for group in groups:
            try:
                metadata = json.loads(group, object_pairs_hook=_unique_object)
            except (ValueError, RecursionError):
                # Non-JSON cell metadata must not be interpreted as a binding.
                if "default_lakehouse" in group or "dependencies" in group:
                    raise ValueError
                continue
            if not isinstance(metadata, dict):
                continue
            dependencies = metadata.get("dependencies")
            if dependencies is not None and not isinstance(dependencies, dict):
                raise ValueError
            if isinstance(dependencies, dict) and "lakehouse" in dependencies:
                bindings.append(dependencies["lakehouse"])
        if len(bindings) != 1 or not isinstance(bindings[0], dict):
            return {"status": "unknown", "reason": "A unique default Lakehouse binding was not established"}
        binding = bindings[0]
        actual_workspace = parse_reference(binding.get("default_lakehouse_workspace_id", ""))
        actual_lakehouse = parse_reference(binding.get("default_lakehouse", ""))
        if actual_workspace != workspace or actual_lakehouse != lakehouse:
            return {"status": "mismatch", "reason": "Notebook default Lakehouse differs from the selected target"}
        return {"status": "matched-unverified", "deployment_authorized": False}
    except (ValueError, UnicodeError, TypeError, AttributeError):
        return {"status": "unknown", "reason": "Notebook binding could not be parsed safely"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare an explicit notebook definition with target IDs")
    parser.add_argument("--notebook", type=Path, required=True)
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--lakehouse-id", required=True)
    args = parser.parse_args()
    try:
        with args.notebook.open("rb") as stream:
            raw = stream.read(128 * 1024 * 1024 + 1)
        if len(raw) > 128 * 1024 * 1024:
            raise ValueError
        result = assess(raw.decode("utf-8-sig"), args.workspace_id, args.lakehouse_id)
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot read the notebook definition safely.\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "matched-unverified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

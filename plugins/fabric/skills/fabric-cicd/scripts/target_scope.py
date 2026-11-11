"""Compare an explicit target selection with a declared managed scope."""
from __future__ import annotations


def matches(target: dict, managed: dict) -> bool:
    try:
        normalize = lambda value: value.replace("\\", "/").strip("/")
        declared = {normalize(item["path"]): item for item in managed["managed_items"]}
        selected = {normalize(item["path"]): item for item in target["managed_items"]}
        if len(declared) != len(managed["managed_items"]) or len(selected) != len(target["managed_items"]):
            return False
        if len({path.casefold() for path in declared}) != len(declared) or len({path.casefold() for path in selected}) != len(selected):
            return False
        for path, item in selected.items():
            source = declared.get(path)
            if source is None or source["type"] != item["type"] or {normalize(dep) for dep in source["dependencies"]} != {normalize(dep) for dep in item["dependencies"]}:
                return False
        return True
    except (AttributeError, KeyError, TypeError):
        return False

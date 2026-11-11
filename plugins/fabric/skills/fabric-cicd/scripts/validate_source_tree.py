"""Secretless, read-only source checks for an explicitly declared Fabric scope."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from scan_sources import MAX_FILE_BYTES, scan
from validate_managed_items import validate
from validate_notebooks import validate_source
from validate_item_files import validate as validate_item_files, validate_metadata, validate_definition
from strict_json import loads as strict_loads


def validate_tree(repo: Path, contract: object) -> dict:
    errors = validate(contract)
    if errors:
        return {"status": "invalid", "errors": errors, "checked_files": 0}
    try:
        root = repo.resolve(strict=True)
        if not root.is_dir():
            raise ValueError
        source = (root / contract["source_root"]).resolve(strict=True)
        if root != source and root not in source.parents:
            raise ValueError
    except (OSError, RuntimeError, ValueError):
        return {"status": "invalid", "errors": ["Fabric source root is unavailable or outside the repository"], "checked_files": 0}
    files: list[Path] = []
    seen: set[Path] = set()
    for index, item in enumerate(contract["managed_items"]):
        label = f"managed item {index + 1}"
        previous_count = len(files)
        if item["type"] not in ("Lakehouse", "Notebook", "DataPipeline"):
            errors.append(f"{label} uses an item type not yet supported by this validator")
            continue
        path = source / item["path"]
        try:
            resolved = path.resolve(strict=True)
            if path.is_symlink() or not resolved.is_dir() or source not in resolved.parents or not path.name.endswith("." + item["type"]):
                raise ValueError
            selected = sorted(path.rglob("*"))
        except (OSError, RuntimeError, ValueError):
            errors.append(f"{label} source directory is missing or unsafe")
            continue
        if not selected:
            errors.append(f"{label} contains no source definitions")
        root_files = {candidate.name for candidate in selected if candidate.parent == path and candidate.is_file() and not candidate.is_symlink()}
        if validate_item_files(item["type"], root_files):
            errors.append(f"{label} is missing required Fabric definition or Git metadata files")
        else:
            try:
                names = [".platform"] if ".platform" in root_files else ["item.metadata.json", "item.config.json"]
                if any((path / name).stat().st_size > MAX_FILE_BYTES for name in names):
                    raise ValueError
                if validate_metadata(item["type"], item["logical_id"], {name: (path / name).read_bytes() for name in names}):
                    errors.append(f"{label} Git metadata does not match its declared identity")
                definition_name = {"Lakehouse": "lakehouse.metadata.json", "DataPipeline": "pipeline-content.json"}.get(item["type"])
                if definition_name:
                    definition = path / definition_name
                    if definition.stat().st_size > MAX_FILE_BYTES or validate_definition(item["type"], definition.read_bytes()):
                        errors.append(f"{label} definition has an invalid basic structure")
            except (OSError, ValueError):
                errors.append(f"{label} Git metadata cannot be read")
        for candidate in selected:
            try:
                relative = candidate.relative_to(path)
                if candidate.is_symlink():
                    errors.append(f"{label} contains a symbolic link")
                    continue
                if any(part.casefold() in ("files", "tables", "schedules", "triggers", "runhistory", "credentials") or part.casefold().endswith(".sqlendpoint") for part in relative.parts):
                    errors.append(f"{label} contains excluded data or operational state")
                    continue
                if not candidate.is_file():
                    continue
                resolved_file = candidate.resolve(strict=True)
                if resolved not in resolved_file.parents or resolved_file in seen:
                    errors.append(f"{label} contains an unsafe or overlapping file")
                    continue
                seen.add(resolved_file)
                files.append(resolved_file)
            except (OSError, RuntimeError, ValueError):
                errors.append(f"{label} contains an unreadable or unsafe file")
        if len(files) == previous_count:
            errors.append(f"{label} contains no usable source definitions")
        if item["type"] == "Notebook":
            notebook = resolved / "notebook-content.py"
            if notebook not in seen:
                errors.append(f"{label} is missing its Git-integrated notebook source")
            else:
                try:
                    if notebook.stat().st_size > MAX_FILE_BYTES:
                        errors.append(f"{label} notebook exceeds the source size limit")
                    else:
                        result = validate_source(notebook.read_text(encoding="utf-8-sig"))
                        if result["errors"] or result["unverified_cells"]:
                            errors.append(f"{label} has invalid or unverified notebook cells")
                except (OSError, UnicodeError):
                    errors.append(f"{label} notebook source cannot be read")
    if not files:
        errors.append("No managed source files were selected")
    if files:
        errors.extend(scan(root, [str(path.relative_to(root)) for path in files]))
    for file in files:
        if file.suffix.lower() in (".json", ".platform"):
            try:
                if file.stat().st_size <= MAX_FILE_BYTES:
                    strict_loads(file.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError, ValueError, RecursionError):
                errors.append("A managed definition contains invalid JSON")
    return {"status": "invalid" if errors else "valid", "errors": errors, "checked_files": len(files)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate declared Fabric files without credentials or writes")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    try:
        contract = strict_loads(args.manifest.read_text(encoding="utf-8-sig"))
        result = validate_tree(args.repo, contract)
    except (OSError, UnicodeError, ValueError):
        parser.exit(2, "Cannot read managed-item contract.\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "valid" else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Inspect explicitly mapped Power BI text sources without deploying them."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from strict_json import loads as strict_loads

sys.dont_write_bytecode = True
from scan_sources import MAX_FILE_BYTES, contains_secret, is_lfs_pointer
from validate_pbi_mapping import validate

TEXT = {".pbip", ".pbir", ".pbism", ".json", ".tmdl", ".dax", ".m"}
JSON = {".pbip", ".pbir", ".pbism", ".json"}


def inspect(repo: Path, mapping: object) -> dict:
    errors = validate(mapping)
    if errors:
        return {"status": "invalid", "errors": errors, "checked_files": 0}
    try:
        root = repo.resolve(strict=True)
        if not root.is_dir():
            raise ValueError
    except (OSError, RuntimeError, ValueError):
        return {"status": "invalid", "errors": ["Repository is unavailable"], "checked_files": 0}
    files, seen = [], set()
    for index, item in enumerate(mapping["mappings"], 1):
        label = f"mapping {index}"
        try:
            source = root / item["source"]
            if any((root.joinpath(*source.relative_to(root).parts[:i])).is_symlink() for i in range(1, len(source.relative_to(root).parts) + 1)):
                raise ValueError
            resolved = source.resolve(strict=True)
            if root not in resolved.parents:
                raise ValueError
            candidates = [source] if source.is_file() else sorted(source.rglob("*")) if source.is_dir() else []
            found = False
            for candidate in candidates:
                if candidate.is_symlink():
                    raise ValueError
                if not candidate.is_file() or (candidate.suffix.casefold() not in TEXT and candidate.name.casefold() != ".platform"):
                    continue
                path = candidate.resolve(strict=True)
                if root not in path.parents:
                    raise ValueError
                found = True
                if path not in seen:
                    seen.add(path)
                    files.append(path)
            if not found:
                errors.append(f"{label} contains no supported Power BI text sources")
        except (OSError, RuntimeError, ValueError):
            errors.append(f"{label} source is unavailable or unsafe")
    for index, path in enumerate(files, 1):
        label = f"selected file {index}"
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                raise ValueError
            raw = path.read_bytes()
            if is_lfs_pointer(raw) or b"\0" in raw or raw.startswith(b"\xef\xbb\xbf"):
                raise ValueError
            source = raw.decode("utf-8")
            if contains_secret(source):
                errors.append(f"{label} contains credential-like content")
            if path.suffix.casefold() in JSON or path.name.casefold() == ".platform":
                strict_loads(source)
        except (OSError, UnicodeError, ValueError, RecursionError):
            errors.append(f"{label} is unreadable or has invalid text or JSON")
    return {"status": "invalid" if errors else "checked-unverified", "errors": errors, "checked_files": len(files), "schema_and_model_validation": "not-performed", "deployment_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Check only explicitly approved Power BI sources without network or credentials")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--mapping", type=Path, required=True)
    args = parser.parse_args()
    try:
        mapping = strict_loads(args.mapping.read_text(encoding="utf-8-sig"))
        result = inspect(args.repo, mapping)
    except (OSError, UnicodeError, ValueError):
        parser.exit(2, "Cannot read Power BI mapping.\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result["status"] == "invalid" else 0


if __name__ == "__main__":
    raise SystemExit(main())

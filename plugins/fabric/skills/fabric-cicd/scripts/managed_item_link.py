"""Check an explicit source-to-target item link against a source snapshot."""
from __future__ import annotations

import argparse
import io
import json
import sys
import zipfile
from pathlib import Path, PurePosixPath
from uuid import UUID

sys.dont_write_bytecode = True
from strict_json import loads as strict_loads
from target_guard import validate_target
from target_scope import matches as matches_scope
from validate_managed_items import validate as validate_managed
from validate_snapshot import inspect as inspect_snapshot
from validate_target_contract import validate as validate_contract


def source_details(data: bytes, digest: str, target: object, managed: object, item_path: object) -> dict:
    """Derive one selected source identity without establishing artifact provenance."""
    if validate_contract(target) or validate_managed(managed) or not matches_scope(target, managed) or not isinstance(item_path, str):
        raise ValueError
    verified = inspect_snapshot(data, digest)
    workspace = UUID(target["target"].get("workspace_id", ""))
    if not workspace.int or validate_target(target["target"]["class"], str(workspace), {name: value["id"] for name, value in managed["workspaces"].items()}):
        raise ValueError
    if (verified["source_revision"] != target["source"]["revision"].lower() or target["source"]["branch"] != managed["dev_git"]["branch"]
            or target["source"]["source_root"].replace("\\", "/").strip("/") != managed["source_root"].replace("\\", "/").strip("/")):
        raise ValueError
    normalize = lambda value: value.replace("\\", "/").strip("/")
    selected = [entry for entry in target["managed_items"] if normalize(entry["path"]) == normalize(item_path)]
    source = [entry for entry in managed["managed_items"] if normalize(entry["path"]) == normalize(item_path)]
    if len(selected) != 1 or len(source) != 1:
        raise ValueError
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        manifest = strict_loads(archive.read("cicd/managed-items.yml"))
        original = strict_loads(archive.read("cicd/source-managed-items.yml")) if "cicd/source-managed-items.yml" in archive.namelist() else manifest
        if original != managed or not any(entry == source[0] for entry in manifest["managed_items"]):
            raise ValueError
        folder = str(PurePosixPath(managed["source_root"].replace("\\", "/")) / PurePosixPath(source[0]["path"].replace("\\", "/")))
        name = folder + "/.platform"
        metadata = strict_loads(archive.read(name))["metadata"] if name in archive.namelist() else strict_loads(archive.read(folder + "/item.metadata.json"))
        if not isinstance(metadata, dict) or not isinstance(metadata.get("displayName"), str) or metadata.get("type") != source[0]["type"]:
            raise ValueError
    return {"workspace_id": str(workspace), "item_path": source[0]["path"], "source_logical_id": str(UUID(source[0]["logical_id"])), "item_type": source[0]["type"], "display_name": metadata["displayName"], "source_revision": verified["source_revision"], "artifact_sha256": digest}


def inspect(data: bytes, digest: str, target: object, managed: object, link: object) -> dict:
    """Compare link fields and source metadata; provenance and approval are external."""
    try:
        fields = {"version", "workspace_id", "item_id", "item_path", "source_logical_id", "item_type", "display_name", "source_revision", "artifact_sha256"}
        if not isinstance(link, dict) or set(link) != fields or type(link["version"]) is not int or link["version"] != 1:
            raise ValueError
        expected = source_details(data, digest, target, managed, link["item_path"])
        item = UUID(link["item_id"])
        if not item.int or UUID(link["workspace_id"]) != UUID(expected["workspace_id"]) or UUID(link["source_logical_id"]) != UUID(expected["source_logical_id"]):
            raise ValueError
        if any(link[key] != expected[key] for key in ("item_type", "display_name", "source_revision", "artifact_sha256")):
            raise ValueError
        return {"status": "consistent-unverified", "link_provenance_verified": False, "deployment_authorized": False}
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, zipfile.BadZipFile, OSError):
        return {"status": "blocked", "link_provenance_verified": False, "deployment_authorized": False}


def build(data: bytes, digest: str, target: object, managed: object, item_path: object, item_id: object) -> dict:
    """Derive a link from source metadata and an explicitly supplied target ID."""
    try:
        if not isinstance(item_id, str):
            raise ValueError
        item = UUID(item_id)
        if not item.int:
            raise ValueError
        return {"version": 1, **source_details(data, digest, target, managed, item_path), "item_id": str(item)}
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, zipfile.BadZipFile, OSError):
        raise ValueError("Cannot derive the selected source-to-target link") from None


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or save an unverified source-to-target item link")
    parser.add_argument("mode", choices=("plan", "save-plan"))
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--digest", required=True)
    parser.add_argument("--item-path", required=True)
    parser.add_argument("--item-id", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None):
        parser.error("--output is required only for save-plan")
    try:
        from release_artifact import MAX_TOTAL
        if any(path.stat().st_size > 1024 * 1024 for path in (args.contract, args.managed_contract)) or args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024:
            raise ValueError
        target = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
        link = build(args.artifact.read_bytes(), args.digest, target, managed, args.item_path, args.item_id)
        if args.mode == "save-plan":
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(link, stream, indent=2, sort_keys=True)
                stream.write("\n")
            print(json.dumps({"status": "saved-unverified", "deployment_authorized": False}))
        else:
            print(json.dumps({"status": "planned-unverified", "link": link, "deployment_authorized": False}, indent=2, sort_keys=True))
        return 0
    except (OSError, UnicodeError, ValueError, TypeError):
        parser.exit(1, "Cannot read or save the selected source-to-target link.\n")


if __name__ == "__main__":
    raise SystemExit(main())

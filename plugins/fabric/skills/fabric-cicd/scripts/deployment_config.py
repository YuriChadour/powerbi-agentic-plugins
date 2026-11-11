"""Render a non-authorizing fabric-cicd configuration from reviewed inputs."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path, PurePosixPath

from binding_source_check import inspect as inspect_bindings
from target_guard import validate_target
from validate_snapshot import inspect as inspect_snapshot


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _is_link_or_reparse(path: Path) -> bool:
    info = path.lstat()
    return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def render(data: bytes, digest: str, contract: object, extracted: Path, parameters: Path) -> dict:
    """Check bytes, scope and bindings; caller must protect files against mutation."""
    try:
        checked = inspect_snapshot(data, digest)
        bindings = inspect_bindings(data, digest, contract)
        if bindings["status"] not in ("matched-unverified", "no-mappings-declared"):
            raise ValueError
        root = extracted.resolve(strict=True)
        if _is_link_or_reparse(extracted) or not root.is_dir():
            raise ValueError
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            manifest = json.loads(archive.read("cicd/managed-items.yml"))
            selected = {item["path"].replace("\\", "/").strip("/") for item in contract["managed_items"]}
            declared = {item["path"].replace("\\", "/").strip("/") for item in manifest["managed_items"]}
            if selected != declared:
                raise ValueError
            expected = set(archive.namelist())
            observed = set()
            for path in root.rglob("*"):
                if _is_link_or_reparse(path) or root not in path.resolve(strict=True).parents:
                    raise ValueError
                if path.is_file():
                    name = path.relative_to(root).as_posix()
                    if name not in expected or root not in path.resolve(strict=True).parents:
                        raise ValueError
                    if path.stat().st_size != archive.getinfo(name).file_size:
                        raise ValueError
                    if hashlib.sha256(path.read_bytes()).digest() != hashlib.sha256(archive.read(name)).digest():
                        raise ValueError
                    observed.add(name)
            if observed != expected:
                raise ValueError
        workspace = contract["target"].get("workspace_id")
        workspaces = {name: value["id"] for name, value in manifest["workspaces"].items()}
        if validate_target(contract["target"]["class"], workspace, workspaces):
            raise ValueError
        parameter_path = parameters.resolve(strict=True)
        if _is_link_or_reparse(parameters) or not parameter_path.is_file() or parameter_path.stat().st_size > 1024 * 1024 or root == parameter_path or root in parameter_path.parents:
            raise ValueError
        environment = contract["target"]["class"].upper()
        replacements = [{"find_value": item["source_id"], "replace_value": {environment: item["target_id"]}, "item_type": item["item_type"], "file_path": item["item_path"].replace("\\", "/") + ("/notebook-content.py" if item["item_type"] == "Notebook" else "/pipeline-content.json")} for item in contract["binding_mappings"]]
        expected_parameters = {"find_replace": replacements}
        if json.loads(parameter_path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object) != expected_parameters:
            raise ValueError
        source_root = root.joinpath(*PurePosixPath(manifest["source_root"].replace("\\", "/")).parts).resolve(strict=True)
        if root not in source_root.parents or not source_root.is_dir():
            raise ValueError
        config = {"core": {"workspace_id": {environment: workspace}, "repository_directory": str(source_root), "parameter": str(parameter_path), "item_types_in_scope": sorted({item["type"] for item in contract["managed_items"]})}, "constants": {"DEFAULT_API_ROOT_URL": "https://api.fabric.microsoft.com"}, "publish": {"skip": False}, "unpublish": {"skip": True}}
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, zipfile.BadZipFile):
        return {"status": "blocked", "reason": "Snapshot, extracted files, target or binding parameters do not match", "deployment_authorized": False}
    return {"status": "rendered-unverified", "source_revision": checked["source_revision"], "artifact_sha256": digest, "configuration": config, "target_and_permissions_verified": False, "deployment_authorized": False}

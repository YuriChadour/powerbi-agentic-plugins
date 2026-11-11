"""Validate the declared Fabric scope inside an integrity-checked snapshot."""
from __future__ import annotations

import io
import hashlib
import zipfile
from pathlib import PurePosixPath

from release_artifact import RESERVED, verify
from dependency_lock import inspect as inspect_lock
from strict_json import loads as strict_loads
from scan_sources import DATA_EXTENSIONS, contains_secret, is_lfs_pointer
from validate_item_files import validate as validate_files, validate_definition, validate_metadata
from validate_managed_items import validate as validate_manifest
from validate_notebooks import validate_source


def inspect(data: bytes, digest: str) -> dict:
    """Reject incomplete or unselected contents; never establish provenance."""
    integrity = verify(data, digest)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
            required = {"cicd/managed-items.yml", "cicd/requirements-fabric-cicd.lock"}
            if not required.issubset(names):
                raise ValueError
            manifest = strict_loads(archive.read("cicd/managed-items.yml"))
            if validate_manifest(manifest):
                raise ValueError
            selection_files = {"cicd/source-managed-items.yml", "cicd/source-selection.json"}
            if names.intersection(selection_files):
                if not selection_files.issubset(names):
                    raise ValueError
                original_bytes = archive.read("cicd/source-managed-items.yml")
                original = strict_loads(original_bytes)
                selection = strict_loads(archive.read("cicd/source-selection.json"))
                if validate_manifest(original) or not isinstance(selection, dict) or set(selection) != {"version", "source_manifest_sha256"} or type(selection["version"]) is not int or selection["version"] != 1 or selection["source_manifest_sha256"] != hashlib.sha256(original_bytes).hexdigest():
                    raise ValueError
                original_paths = {item["path"].replace("\\", "/").strip("/"): item for item in original["managed_items"]}
                selected_paths = {item["path"].replace("\\", "/").strip("/") for item in manifest["managed_items"]}
                if len(original_paths) != len(original["managed_items"]) or len({path.casefold() for path in original_paths}) != len(original_paths) or not selected_paths.issubset(original_paths):
                    raise ValueError
                expected = dict(original, managed_items=[item for item in original["managed_items"] if item["path"].replace("\\", "/").strip("/") in selected_paths])
                if manifest != expected:
                    raise ValueError
                required.update(selection_files)
            inspect_lock(archive.read("cicd/requirements-fabric-cicd.lock"))
            source_root = manifest["source_root"].replace("\\", "/").strip("/")
            covered = set(required) | RESERVED
            for item in manifest["managed_items"]:
                kind = item["type"]
                folder = str(PurePosixPath(source_root) / item["path"].replace("\\", "/"))
                if kind not in ("Lakehouse", "Notebook", "DataPipeline") or not folder.endswith("." + kind):
                    raise ValueError
                selected = {name for name in names if name.startswith(folder + "/")}
                if not selected or covered.intersection(selected):
                    raise ValueError
                covered.update(selected)
                root_files = {PurePosixPath(name).name for name in selected if str(PurePosixPath(name).parent) == folder}
                if validate_files(kind, root_files):
                    raise ValueError
                metadata_names = [".platform"] if ".platform" in root_files else ["item.metadata.json", "item.config.json"]
                if validate_metadata(kind, item["logical_id"], {name: archive.read(folder + "/" + name) for name in metadata_names}):
                    raise ValueError
                definition = {"Lakehouse": "lakehouse.metadata.json", "DataPipeline": "pipeline-content.json"}.get(kind)
                if definition and validate_definition(kind, archive.read(folder + "/" + definition)):
                    raise ValueError
                if kind == "Notebook":
                    result = validate_source(archive.read(folder + "/notebook-content.py").decode("utf-8-sig"))
                    if result["errors"] or result["unverified_cells"]:
                        raise ValueError
                for name in selected:
                    relative = PurePosixPath(name).relative_to(PurePosixPath(folder))
                    if any(part.casefold() in ("files", "tables", "schedules", "triggers", "runhistory", "credentials") for part in relative.parts) or any(part.casefold().endswith(".sqlendpoint") for part in PurePosixPath(name).parts):
                        raise ValueError
            if names != covered:
                raise ValueError
            for name in names - RESERVED:
                raw = archive.read(name)
                if PurePosixPath(name).suffix.lower() in DATA_EXTENSIONS or b"\0" in raw or is_lfs_pointer(raw):
                    raise ValueError
                source = raw.decode("utf-8-sig")
                if contains_secret(source):
                    raise ValueError
                if PurePosixPath(name).suffix.lower() in (".json", ".platform"):
                    strict_loads(source)
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, RecursionError, zipfile.BadZipFile) as exc:
        raise ValueError("Snapshot scope, source or pinned inputs are incomplete or invalid") from exc
    return {**integrity, "scope_validation": "passed", "provenance_verified": False, "deployment_authorized": False}

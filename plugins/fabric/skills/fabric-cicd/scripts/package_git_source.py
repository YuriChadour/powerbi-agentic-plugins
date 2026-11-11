"""Build a deterministic source snapshot from one Git commit, without deployment."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
from release_artifact import MAX_ENTRY, MAX_TOTAL, package, safe_name
from dependency_lock import inspect as inspect_lock
from strict_json import loads as strict_loads
from scan_sources import DATA_EXTENSIONS, contains_secret, is_lfs_pointer
from validate_managed_items import validate
from validate_notebooks import validate_source
from validate_item_files import validate as validate_item_files, validate_metadata, validate_definition


def _git(repo: Path, *args: str) -> bytes:
    try:
        result = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Git read failed") from exc
    if result.returncode:
        raise ValueError("Git object or required branch is unavailable")
    return result.stdout


def _commit_file(repo: Path, revision: str, path: str) -> bytes:
    try:
        size = int(_git(repo, "cat-file", "-s", revision + ":" + path).decode("ascii").strip())
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Required committed file has an invalid size") from exc
    if size > MAX_ENTRY:
        raise ValueError("Required committed file exceeds release size limits")
    return _git(repo, "show", revision + ":" + path)


def source_snapshot(repo: Path, revision: str, selected_paths: list[str] | None = None) -> bytes:
    """Package managed committed sources, manifest and lock; not a release approval.

    The manifest is loaded from the selected commit, not the working tree. Live
    connection, protected identity, target and release authorization must be
    verified separately before this snapshot can be used in any deployment.
    """
    if not isinstance(revision, str) or not re.fullmatch(r"[a-fA-F0-9]{40}", revision):
        raise ValueError("Source revision must be a full SHA-1 commit")
    revision = revision.lower()
    resolved = _git(repo, "rev-parse", "--verify", revision + "^{commit}").decode("ascii").strip().lower()
    if resolved != revision:
        raise ValueError("Source revision must identify the exact commit")
    manifest_bytes = _commit_file(repo, revision, "cicd/managed-items.yml")
    try:
        manifest = strict_loads(manifest_bytes)
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("Committed managed-item contract is invalid") from exc
    if validate(manifest):
        raise ValueError("Committed managed-item contract failed validation")
    original_manifest_bytes = manifest_bytes
    if selected_paths is not None:
        if not isinstance(selected_paths, list) or not selected_paths or any(not isinstance(path, str) or not path for path in selected_paths):
            raise ValueError("Selected managed paths must be a nonempty list")
        if any(path.startswith(("/", "\\")) or ":" in path or ".." in PurePosixPath(path.replace("\\", "/")).parts for path in selected_paths):
            raise ValueError("Selected managed paths must be repository-relative")
        normalized = [path.replace("\\", "/").strip("/") for path in selected_paths]
        if len(set(normalized)) != len(normalized) or len({path.casefold() for path in normalized}) != len(normalized):
            raise ValueError("Selected managed paths are duplicated")
        available = {item["path"].replace("\\", "/").strip("/"): item for item in manifest["managed_items"]}
        if len(available) != len(manifest["managed_items"]) or len({path.casefold() for path in available}) != len(available) or any(path not in available for path in normalized):
            raise ValueError("Selected paths must identify declared managed items")
        manifest = dict(manifest, managed_items=[item for item in manifest["managed_items"] if item["path"].replace("\\", "/").strip("/") in set(normalized)])
        if validate(manifest):
            raise ValueError("Selected managed scope must include all declared dependencies")
        manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("utf-8")
    branch = manifest["dev_git"]["branch"]
    _git(repo, "check-ref-format", "--branch", branch)
    _git(repo, "merge-base", "--is-ancestor", revision, f"refs/heads/{branch}")
    _git(repo, "merge-base", "--is-ancestor", manifest["dev_git"]["initial_sync"]["source_revision"], revision)
    files = {"cicd/managed-items.yml": manifest_bytes}
    total_size = len(manifest_bytes)
    if selected_paths is not None:
        files["cicd/source-managed-items.yml"] = original_manifest_bytes
        files["cicd/source-selection.json"] = (json.dumps({"version": 1, "source_manifest_sha256": hashlib.sha256(original_manifest_bytes).hexdigest()}, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        total_size += len(original_manifest_bytes) + len(files["cicd/source-selection.json"])
    required_files = ("cicd/requirements-fabric-cicd.lock",)
    for path in required_files:
        files[path] = _commit_file(repo, revision, path)
        total_size += len(files[path])
    inspect_lock(files[required_files[0]])
    source_root = manifest["source_root"].replace("\\", "/").strip("/")
    notebook_paths = set()
    for item in manifest["managed_items"]:
        if item["type"] not in ("Lakehouse", "Notebook", "DataPipeline"):
            raise ValueError("Managed item type is not supported by source validation")
        selection = str(PurePosixPath(source_root) / item["path"].replace("\\", "/"))
        if not safe_name(selection):
            raise ValueError("Managed source path is unsafe")
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", item["type"]) or not selection.endswith("." + item["type"]):
            raise ValueError("Managed source folder must match its declared Fabric item type")
        records = _git(repo, "--literal-pathspecs", "ls-tree", "-r", "-z", "--full-tree", revision, "--", selection)
        if not records:
            raise ValueError("A selected managed item has no committed files")
        if item["type"] == "Notebook":
            notebook_paths.add(selection + "/notebook-content.py")
        item_root_files = set()
        for record in records.split(b"\0"):
            if not record:
                continue
            try:
                metadata, raw_path = record.split(b"\t", 1)
                mode, kind, object_id = metadata.decode("ascii").split(" ")
                name = raw_path.decode("utf-8")
            except (ValueError, UnicodeError) as exc:
                raise ValueError("Git tree entry is invalid") from exc
            if mode not in ("100644", "100755") or kind != "blob" or not safe_name(name) or not (name == selection or name.startswith(selection + "/")):
                raise ValueError("Selected source contains an unsafe Git entry")
            relative_parts = PurePosixPath(name).relative_to(PurePosixPath(selection)).parts
            if len(relative_parts) == 1:
                item_root_files.add(relative_parts[0])
            if any(part.casefold() in ("files", "tables", "schedules", "triggers", "runhistory", "credentials") for part in relative_parts):
                raise ValueError("Data and operational-state directories are excluded from release snapshots")
            if any(part.casefold().endswith(".sqlendpoint") for part in PurePosixPath(name).parts):
                raise ValueError("Generated SQL endpoints are excluded from release snapshots")
            if name in files:
                raise ValueError("Managed item selections overlap")
            try:
                size = int(_git(repo, "cat-file", "-s", object_id).decode("ascii").strip())
            except (ValueError, UnicodeError) as exc:
                raise ValueError("Git object size is invalid") from exc
            total_size += size
            if size > MAX_ENTRY or total_size > MAX_TOTAL:
                raise ValueError("Selected source exceeds release size limits")
            files[name] = _git(repo, "cat-file", "blob", object_id)
        if validate_item_files(item["type"], item_root_files):
            raise ValueError("Selected source is missing required Fabric definition or Git metadata files")
        names = [".platform"] if ".platform" in item_root_files else ["item.metadata.json", "item.config.json"]
        if validate_metadata(item["type"], item["logical_id"], {name: files[selection + "/" + name] for name in names}):
            raise ValueError("Selected source Git metadata does not match its declared identity")
        definition_name = {"Lakehouse": "lakehouse.metadata.json", "DataPipeline": "pipeline-content.json"}.get(item["type"])
        if definition_name and validate_definition(item["type"], files[selection + "/" + definition_name]):
            raise ValueError("Selected source definition has an invalid basic structure")
    for name, content in files.items():
        if PurePosixPath(name).suffix.lower() in DATA_EXTENSIONS or b"\0" in content:
            raise ValueError("Selected source includes data, archive or binary content")
        if is_lfs_pointer(content):
            raise ValueError("Git LFS pointers are not complete source definitions")
        try:
            source = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Selected source is not UTF-8") from exc
        if contains_secret(source):
            raise ValueError("Selected source contains credential-like content")
        if PurePosixPath(name).suffix.lower() in (".json", ".platform"):
            try:
                strict_loads(source)
            except (json.JSONDecodeError, RecursionError) as exc:
                raise ValueError("Selected source contains invalid JSON") from exc
        if name in notebook_paths:
            outcome = validate_source(source)
            if outcome["errors"] or outcome["unverified_cells"]:
                raise ValueError("Selected notebook contains invalid or unverified cells")
    if not notebook_paths.issubset(files):
        raise ValueError("A selected notebook is missing its Git-integrated Python source")
    data = package(files, revision)
    # Recheck the serialized archive as a consumer will, before emitting it.
    from validate_snapshot import inspect as inspect_snapshot
    inspect_snapshot(data, hashlib.sha256(data).hexdigest())
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a source snapshot, not an authorized release")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--revision", required=True, help="Exact committed DEV revision")
    parser.add_argument("--item", action="append", help="Explicit managed item path to include; repeat for its dependencies")
    parser.add_argument("--output", type=Path, required=True, help="New snapshot file; never overwrites")
    args = parser.parse_args()
    try:
        data = source_snapshot(args.repo, args.revision, args.item)
        with args.output.open("xb") as stream:
            stream.write(data)
    except UnicodeError:
        parser.exit(1, "Cannot create source snapshot; committed source is not valid UTF-8.\n")
    except ValueError as exc:
        parser.exit(1, f"Cannot create source snapshot: {exc}\n")
    except OSError:
        parser.exit(1, "Cannot create source snapshot; check committed source, lock and new output path.\n")
    print(json.dumps({"status": "source-snapshot-only", "revision": args.revision.lower(), "sha256": hashlib.sha256(data).hexdigest(), "release_authorized": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

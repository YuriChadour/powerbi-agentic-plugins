"""Check explicit target replacement inputs against an immutable source snapshot."""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from pathlib import PurePosixPath

from validate_snapshot import inspect as inspect_snapshot
from validate_target_contract import validate as validate_contract


def inspect(data: bytes, digest: str, contract: object) -> dict:
    if validate_contract(contract):
        return {"status": "blocked", "reason": "Target contract is invalid", "deployment_authorized": False}
    mappings = contract.get("binding_mappings")
    if mappings is None:
        return {"status": "unknown", "reason": "No explicit binding mappings were supplied", "deployment_authorized": False}
    try:
        snapshot = inspect_snapshot(data, digest)
        if snapshot["source_revision"] != contract["source"]["revision"].lower():
            raise ValueError
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            manifest = json.loads(archive.read("cicd/managed-items.yml"))
            if manifest["source_root"].replace("\\", "/").strip("/") != contract["source"]["source_root"].replace("\\", "/").strip("/") or manifest["dev_git"]["branch"] != contract["source"]["branch"]:
                raise ValueError
            managed = {item["path"].replace("\\", "/").strip("/"): item for item in manifest["managed_items"]}
            for selected in contract["managed_items"]:
                path = selected["path"].replace("\\", "/").strip("/")
                item = managed.get(path)
                if item is None or item["type"] != selected["type"] or {dep.replace("\\", "/").strip("/") for dep in item["dependencies"]} != {dep.replace("\\", "/").strip("/") for dep in selected["dependencies"]}:
                    raise ValueError
            checks = []
            for index, mapping in enumerate(mappings, 1):
                folder = mapping["item_path"].replace("\\", "/").strip("/")
                suffix = "/notebook-content.py" if mapping["item_type"] == "Notebook" else "/pipeline-content.json"
                name = str(PurePosixPath(manifest["source_root"].replace("\\", "/")) / (folder + suffix))
                source = archive.read(name).decode("utf-8-sig")
                count, embedded, truncated = 0, False, False
                for match in re.finditer(re.escape(mapping["source_id"]), source):
                    count += 1
                    embedded = embedded or (match.start() > 0 and (source[match.start() - 1].isalnum() or source[match.start() - 1] in "_-")) or (match.end() < len(source) and (source[match.end()].isalnum() or source[match.end()] in "_-"))
                    if count > 1000:
                        truncated = True
                        break
                expected = mapping.get("expected_occurrences", 1)
                status = "missing" if count == 0 else "embedded-occurrence-review-required" if embedded else "observed-count-matches" if count == expected else "occurrence-count-review-required"
                checks.append({"mapping_index": index, "status": status, "occurrences": count, "occurrences_truncated": truncated, "expected_occurrences": expected})
    except (ValueError, KeyError, TypeError, UnicodeError, zipfile.BadZipFile):
        return {"status": "blocked", "reason": "Snapshot, selected source or scope could not be validated", "deployment_authorized": False}
    status = "no-mappings-declared" if not checks else "missing" if any(item["status"] == "missing" for item in checks) else "review-required" if any(item["status"] != "observed-count-matches" for item in checks) else "matched-unverified"
    return {"status": status, "mappings": checks, "artifact_sha256": hashlib.sha256(data).hexdigest(), "complete_binding_coverage_verified": False, "target_permissions_verified": False, "deployment_authorized": False}

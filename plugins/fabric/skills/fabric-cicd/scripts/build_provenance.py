"""Compare a source-build claim with a selected Azure DevOps producer run."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True
from azure_devops_build import inspect as inspect_build
from release_artifact import MAX_TOTAL
from strict_json import loads as strict_loads
from validate_managed_items import validate as validate_managed
from validate_snapshot import inspect as inspect_snapshot
from validate_target_contract import validate as validate_contract


def inspect(data: bytes, metadata: object, requirement: object, organization: object, project: object, source_repository: object, *, expected_managed=None, build_reader=inspect_build) -> dict:
    """Check selected local bytes and run metadata; artifact origin remains unverified."""
    blocked = {"status": "blocked", "artifact_provenance_verified": False, "deployment_authorized": False}
    try:
        fields = {"version", "build_id", "pipeline_id", "source_branch", "source_revision", "artifact_sha256", "provenance_authenticated"}
        if not isinstance(metadata, dict) or set(metadata) != fields or type(metadata["version"]) is not int or metadata["version"] != 1 or metadata["provenance_authenticated"] is not False:
            raise ValueError
        if not isinstance(requirement, dict) or set(requirement) != {"build_id", "definition_id", "repository_id", "branch", "revision"}:
            raise ValueError
        if type(requirement["build_id"]) is not int or type(requirement["definition_id"]) is not int or requirement["build_id"] <= 0 or requirement["definition_id"] <= 0:
            raise ValueError
        if metadata["build_id"] != str(requirement["build_id"]) or metadata["pipeline_id"] != str(requirement["definition_id"]) or metadata["source_branch"] != requirement["branch"] or metadata["source_revision"] != requirement["revision"]:
            raise ValueError
        digest = metadata["artifact_sha256"]
        if not isinstance(data, bytes) or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest) or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError
        snapshot = inspect_snapshot(data, digest)
        if snapshot["source_revision"] != requirement["revision"]:
            raise ValueError
        if expected_managed is not None:
            if validate_managed(expected_managed):
                raise ValueError
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                manifest_name = "cicd/source-managed-items.yml" if "cicd/source-managed-items.yml" in archive.namelist() else "cicd/managed-items.yml"
                if strict_loads(archive.read(manifest_name)) != expected_managed:
                    raise ValueError
        try:
            observed = build_reader(organization, project, requirement, source_repository=source_repository)
        except Exception:
            return {**blocked, "status": "unknown", "reason": "Producer run or repository could not be matched"}
        if not isinstance(observed, dict) or observed.get("status") != "matched-unverified" or observed.get("source_repository_match") != "matched-unverified":
            return {**blocked, "status": "unknown", "reason": "Producer run or repository could not be matched"}
        return {"status": "producer-match-artifact-origin-unverified", "artifact_sha256": digest, "source_revision": snapshot["source_revision"], "artifact_provenance_verified": False, "deployment_authorized": False}
    except (ValueError, TypeError, KeyError, AttributeError, zipfile.BadZipFile):
        return {**blocked, "reason": "Snapshot, metadata or producer inputs do not match"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare a snapshot with an explicitly selected Azure DevOps producer")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--inspect-artifact-name", help="Explicitly read this pipeline artifact's metadata; does not download it")
    parser.add_argument("--retention-until", help="Explicit future ISO deadline for checking this run's retention leases")
    args = parser.parse_args()
    try:
        if args.artifact.stat().st_size > MAX_TOTAL + 16 * 1024 * 1024 or any(path.stat().st_size > 1024 * 1024 for path in (args.metadata, args.build, args.contract, args.managed_contract)):
            raise ValueError
        target = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
        build = strict_loads(args.build.read_text(encoding="utf-8-sig"))
        metadata = strict_loads(args.metadata.read_text(encoding="utf-8-sig"))
        if validate_contract(target) or validate_managed(managed) or not isinstance(build, dict) or build.get("branch") != "refs/heads/" + target["source"]["branch"] or build.get("revision") != target["source"]["revision"].lower() or target["source"]["branch"] != managed["dev_git"]["branch"] or target["source"]["source_root"].replace("\\", "/").strip("/") != managed["source_root"].replace("\\", "/").strip("/"):
            raise ValueError
        if args.retention_until is not None:
            deadline = datetime.fromisoformat(args.retention_until.replace("Z", "+00:00"))
            days = target["evidence"]["retention_days"]
            if deadline.tzinfo is None or type(days) is not int or days < 1 or deadline < datetime.now(timezone.utc) + timedelta(days=days):
                raise ValueError
        deployment = target["deployment"]
        result = inspect(args.artifact.read_bytes(), metadata, build, deployment["organization"], deployment["project"], managed["dev_git"]["repository"], expected_managed=managed)
        if args.inspect_artifact_name is not None and result["status"] == "producer-match-artifact-origin-unverified":
            from azure_devops_artifact import inspect as inspect_artifact
            result["artifact_metadata"] = inspect_artifact(deployment["organization"], deployment["project"], build["definition_id"], build["build_id"], args.inspect_artifact_name)
        if args.retention_until is not None and result["status"] == "producer-match-artifact-origin-unverified":
            from azure_devops_retention import inspect as inspect_retention
            result["retention"] = inspect_retention(deployment["organization"], deployment["project"], build["build_id"], build["definition_id"], args.retention_until)
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, OverflowError):
        parser.exit(1, "Cannot read or match the selected non-secret producer inputs.\n")
    print(json.dumps(result, sort_keys=True))
    return 0 if (result["status"] == "producer-match-artifact-origin-unverified"
                 and (args.inspect_artifact_name is None or result.get("artifact_metadata", {}).get("status") == "observed-unverified")
                 and (args.retention_until is None or result.get("retention", {}).get("status") == "covered-unverified")) else 1


if __name__ == "__main__":
    raise SystemExit(main())

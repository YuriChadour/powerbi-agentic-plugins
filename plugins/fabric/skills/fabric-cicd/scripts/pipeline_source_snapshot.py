"""Build a source-only snapshot from an Azure Pipelines checkout.

Pipeline variables and the checked-out scripts are not authenticated by this
helper. Run only in an isolated agent checkout, protected from concurrent Git
writers. The result is not a protected release, approval, or deployment.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from package_git_source import source_snapshot
from strict_json import loads as strict_loads
from validate_managed_items import validate


def _git(repo: Path, *args: str, check=True) -> subprocess.CompletedProcess:
    result = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, timeout=30, check=False)
    if check and result.returncode:
        raise ValueError("Cannot inspect the selected checkout")
    return result


def build(repo: Path, output: Path, environment: object) -> dict:
    """Use the current checkout only; never fetch or execute Fabric workloads."""
    if not hasattr(environment, "get"):
        raise ValueError("Pipeline context is unavailable")
    branch, revision = environment.get("BUILD_SOURCEBRANCH"), environment.get("BUILD_SOURCEVERSION")
    if not isinstance(branch, str) or not branch.startswith("refs/heads/") or not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("An exact branch and source revision are required")
    repo = repo.resolve(strict=True)
    if not repo.is_dir() or _git(repo, "rev-parse", "HEAD").stdout.decode("ascii").strip() != revision:
        raise ValueError("Checkout HEAD does not match the selected revision")
    size = int(_git(repo, "cat-file", "-s", revision + ":cicd/managed-items.yml").stdout.decode("ascii").strip())
    if size < 1 or size > 1024 * 1024:
        raise ValueError("Committed managed-item mapping exceeds size limits")
    raw = _git(repo, "show", revision + ":cicd/managed-items.yml").stdout
    try:
        managed = strict_loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("Committed managed-item mapping is invalid") from exc
    if validate(managed) or branch != "refs/heads/" + managed["dev_git"]["branch"]:
        raise ValueError("Pipeline source branch must match the committed DEV mapping")
    _git(repo, "check-ref-format", "--branch", managed["dev_git"]["branch"])
    existing = _git(repo, "rev-parse", "--verify", branch, check=False)
    created = False
    try:
        if existing.returncode:
            _git(repo, "update-ref", branch, revision, "0" * 40)
            created = True
        else:
            existing_revision = existing.stdout.decode("ascii").strip()
            if _git(repo, "merge-base", "--is-ancestor", revision, existing_revision, check=False).returncode:
                raise ValueError("Existing DEV ref does not contain the selected revision")
        data = source_snapshot(repo, revision)
        with output.open("xb") as stream:
            stream.write(data)
    finally:
        if created:
            # Remove only the exact temporary ref created by this invocation.
            _git(repo, "update-ref", "-d", branch, revision)
    return {"status": "source-snapshot-only", "revision": revision, "sha256": hashlib.sha256(data).hexdigest(), "release_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a source-only pipeline snapshot")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, help="New source-build metadata file; not proof of provenance")
    args = parser.parse_args()
    try:
        if args.metadata is not None:
            build_id, pipeline_id = os.environ.get("BUILD_BUILDID"), os.environ.get("SYSTEM_DEFINITIONID")
            if any(not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,18}", value) for value in (build_id, pipeline_id)):
                raise ValueError
        result = build(args.repo, args.output, os.environ)
        if args.metadata is not None:
            metadata = {"version": 1, "build_id": build_id, "pipeline_id": pipeline_id, "source_branch": os.environ["BUILD_SOURCEBRANCH"], "source_revision": result["revision"], "artifact_sha256": result["sha256"], "provenance_authenticated": False}
            with args.metadata.open("x", encoding="utf-8") as stream:
                json.dump(metadata, stream, sort_keys=True)
                stream.write("\n")
        print(json.dumps(result, sort_keys=True))
    except (OSError, UnicodeError, ValueError, subprocess.TimeoutExpired):
        parser.exit(1, "Cannot create pipeline source snapshot; check the branch, revision, mapping and output path.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

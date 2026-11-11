"""Review and explicitly queue a selected source-only snapshot pipeline."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

sys.dont_write_bytecode = True
from azure_devops_pipeline import inspect as inspect_pipeline
from azure_devops_environments import _NoRedirect
from package_git_source import _commit_file, source_snapshot
from scan_sources import contains_secret
from snapshot_bootstrap import desired_files
from source_repository import inspect as inspect_repository
from source_revision import inspect as inspect_revision
from strict_json import loads as strict_loads
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_target


def _hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def plan(repo: Path, target: object, managed: object, remote: object, pipeline_id: object, pipeline_name: object, image: object, python: object, *, revision_reader=inspect_revision, repository_reader=inspect_repository, pipeline_reader=inspect_pipeline, snapshot_builder=source_snapshot, commit_reader=_commit_file, asset_builder=desired_files) -> dict:
    """Match committed source-only assets and pipeline; live queueing is separate."""
    blocked = {"status": "blocked", "queue_authorized": False, "deployment_authorized": False}
    try:
        if validate_target(target) or validate_managed(managed) or type(pipeline_id) is not int or pipeline_id <= 0 or not isinstance(pipeline_name, str) or not pipeline_name.strip() or pipeline_name != pipeline_name.strip():
            raise ValueError
        source = target["source"]
        if (source["branch"] != managed["dev_git"]["branch"] or source["source_root"].replace("\\", "/").strip("/") != managed["source_root"].replace("\\", "/").strip("/")
                or managed["dev_git"]["repository"]["provider"] != "AzureDevOps"):
            raise ValueError
        normalize = lambda value: value.replace("\\", "/").strip("/")
        selected = {normalize(item["path"]): (item["type"], {normalize(dep) for dep in item["dependencies"]}) for item in target["managed_items"]}
        declared = {normalize(item["path"]): (item["type"], {normalize(dep) for dep in item["dependencies"]}) for item in managed["managed_items"]}
        if selected != declared or len(selected) != len(target["managed_items"]) or len(declared) != len(managed["managed_items"]):
            raise ValueError
        root = Path(repo).resolve(strict=True)
        revision = source["revision"].lower()
        if revision_reader(root, target, managed).get("status") != "observed" or repository_reader(root, target, managed, remote).get("status") != "matched-unverified":
            raise ValueError
        manifest = strict_loads(commit_reader(root, revision, "cicd/managed-items.yml"))
        if manifest != managed:
            raise ValueError
        desired = asset_builder(Path(__file__).resolve().parents[1], managed, image, python)
        hashes = {}
        for path, expected in desired.items():
            actual = commit_reader(root, revision, path)
            if actual != expected:
                raise ValueError
            hashes[path] = hashlib.sha256(actual).hexdigest()
        snapshot = snapshot_builder(root, revision)
        deployment = target["deployment"]
        observed = pipeline_reader(deployment["organization"], deployment["project"], pipeline_id, pipeline_name, managed["dev_git"]["repository"])
        if not isinstance(observed, dict) or observed.get("status") != "matched-unverified" or observed.get("pipeline_id") != pipeline_id or observed.get("yaml_path") != "cicd/fabric-source-snapshot.yml":
            raise ValueError
        repo_id, project_id = UUID(observed["repository_id"]), UUID(observed["source_project_id"])
        if not repo_id.int or not project_id.int:
            raise ValueError
        result = {"version": 1, "status": "plan-unverified", "scope": "source-snapshot-only", "organization": deployment["organization"], "project": deployment["project"], "pipeline_id": pipeline_id, "pipeline_name": pipeline_name, "repository_id": str(repo_id), "source_project_id": str(project_id), "source_branch": "refs/heads/" + source["branch"], "source_revision": revision, "agent_image": image, "python_version": python, "target_contract_sha256": _hash(target), "managed_contract_sha256": _hash(managed), "snapshot_sha256": hashlib.sha256(snapshot).hexdigest(), "committed_asset_sha256": hashes, "pipeline_protection_verified": False, "queue_authorized": False, "deployment_authorized": False}
        if contains_secret(json.dumps(result, sort_keys=True)):
            raise ValueError
        return result
    except Exception:
        return blocked


def _queue(reviewed: dict) -> dict:
    """Send only the selected pipeline, branch and revision; no automatic retry."""
    organization, project = reviewed["organization"], reviewed["project"]
    pipeline, branch, revision = reviewed["pipeline_id"], reviewed["source_branch"], reviewed["source_revision"]
    if (not isinstance(organization, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", organization)
            or not isinstance(project, str) or not project.strip() or project != project.strip() or project in (".", "..") or len(project) > 128
            or any(c in project for c in "/\\?#%") or any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in project)
            or type(pipeline) is not int or pipeline <= 0 or not isinstance(branch, str) or not re.fullmatch(r"refs/heads/[A-Za-z0-9][A-Za-z0-9._/-]*", branch)
            or ".." in branch or not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision)):
        raise ValueError
    token = os.environ.get("AZURE_DEVOPS_WRITE_TOKEN", "")
    if not token or any(c.isspace() for c in token):
        raise ValueError
    url = f"https://dev.azure.com/{quote(organization, safe='')}/{quote(project, safe='')}/_apis/build/builds?api-version=7.1"
    payload = json.dumps({"definition": {"id": pipeline}, "sourceBranch": branch, "sourceVersion": revision}).encode()
    request = urllib.request.Request(url, data=payload, headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        body = strict_loads(raw)
    if (not isinstance(body, dict) or type(body.get("id")) is not int or body["id"] <= 0
            or not isinstance(body.get("definition"), dict) or type(body["definition"].get("id")) is not int or body["definition"]["id"] != pipeline
            or body.get("sourceBranch") != branch or body.get("sourceVersion") != revision
            or not isinstance(body.get("repository"), dict) or body["repository"].get("type") != "TfsGit" or UUID(body["repository"].get("id", "")) != UUID(reviewed["repository_id"])):
        raise ValueError
    return {"run_id": body["id"]}


def queue(repo: Path, target: object, managed: object, remote: object, pipeline_id: object, pipeline_name: object, image: object, python: object, reviewed: object, *, confirmed: bool, planner=plan, writer=_queue) -> dict:
    """Recheck the exact approved plan before a single source-only queue request."""
    if confirmed is not True or not isinstance(reviewed, dict) or reviewed.get("status") != "plan-unverified" or reviewed.get("scope") != "source-snapshot-only":
        return {"status": "blocked", "reason": "An explicitly confirmed reviewed plan is required", "external_write_attempted": False}
    current = planner(repo, target, managed, remote, pipeline_id, pipeline_name, image, python)
    if current != reviewed:
        return {"status": "blocked", "reason": "Snapshot queue plan is stale or no longer matches", "external_write_attempted": False}
    try:
        result = writer(current)
        if not isinstance(result, dict) or type(result.get("run_id")) is not int or result["run_id"] <= 0:
            raise ValueError
    except Exception:
        return {"status": "unknown", "reason": "Queue request may have succeeded; inspect Azure DevOps before retrying", "review_sha256": _hash(current), "external_write_attempted": True, "deployment_authorized": False}
    return {"status": "queued-unverified", "run_id": result["run_id"], "source_revision": current["source_revision"], "expected_snapshot_sha256": current["snapshot_sha256"], "review_sha256": _hash(current), "external_write_attempted": True, "artifact_provenance_verified": False, "deployment_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or explicitly queue a source snapshot pipeline run")
    parser.add_argument("mode", choices=("plan", "save-plan", "queue"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--managed-contract", type=Path, required=True)
    parser.add_argument("--remote", required=True)
    parser.add_argument("--pipeline-id", type=int, required=True)
    parser.add_argument("--pipeline-name", required=True)
    parser.add_argument("--agent-image", required=True)
    parser.add_argument("--python-version", required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reviewed", type=Path)
    parser.add_argument("--confirm", action="store_true", help="Confirm the exact reviewed external queue action")
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None) or (args.mode == "queue") != (args.reviewed is not None) or args.confirm != (args.mode == "queue"):
        parser.error("save-plan requires --output; queue requires --reviewed and --confirm")
    try:
        paths = (args.contract, args.managed_contract) + ((args.reviewed,) if args.reviewed else ())
        if any(path.stat().st_size > 1024 * 1024 for path in paths):
            raise ValueError
        target = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
        managed = strict_loads(args.managed_contract.read_text(encoding="utf-8-sig"))
        inputs = (args.repo, target, managed, args.remote, args.pipeline_id, args.pipeline_name, args.agent_image, args.python_version)
        if args.mode == "queue":
            result = queue(*inputs, strict_loads(args.reviewed.read_text(encoding="utf-8-sig")), confirmed=True)
        else:
            result = plan(*inputs)
            if args.mode == "save-plan":
                if result["status"] != "plan-unverified":
                    raise ValueError
                with args.output.open("x", encoding="utf-8") as stream:
                    json.dump(result, stream, indent=2, sort_keys=True)
                    stream.write("\n")
                print(json.dumps({"status": "saved", "external_write_attempted": False}))
                return 0
    except (OSError, UnicodeError, ValueError):
        parser.exit(1, "Cannot read source snapshot plan inputs.\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] in ("plan-unverified", "queued-unverified") else 1


if __name__ == "__main__":
    raise SystemExit(main())

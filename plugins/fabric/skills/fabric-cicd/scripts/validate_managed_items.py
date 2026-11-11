"""Validate the explicit Fabric managed-item contract without remote access."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path, PurePosixPath
from uuid import UUID


EXCLUSIONS = {"data_rows", "generated_endpoints", "schedules", "run_history", "credentials"}


def validate(contract: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["Contract must be an object"]
    def obj(value: object, fields: set[str], label: str) -> dict:
        if not isinstance(value, dict):
            errors.append(f"{label} must be an object")
            return {}
        if set(value) != fields:
            errors.append(f"{label} must contain exactly: {', '.join(sorted(fields))}")
        return value
    def nonempty(value: object, label: str) -> bool:
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{label} must be a nonempty string")
            return False
        return True
    def uuid(value: object, label: str) -> str | None:
        try:
            parsed = UUID(value) if isinstance(value, str) else None
            if parsed is None or parsed.int == 0:
                raise ValueError
            return str(parsed)
        except (ValueError, AttributeError):
            errors.append(f"{label} must be a nonzero UUID")
            return None
    def path(value: object, label: str) -> bool:
        if not nonempty(value, label):
            return False
        p = PurePosixPath(value.replace('\\', '/'))
        if p.is_absolute() or '..' in p.parts or ':' in value or any(ord(char) < 32 or ord(char) == 127 for char in value) or value.startswith(('\\\\', '//')):
            errors.append(f"{label} must be repository-relative")
            return False
        return True

    expected = {"version", "source_root", "workspaces", "dev_git", "protected_resources", "managed_items", "exclusions"}
    obj(contract, expected, "contract")
    if type(contract.get("version")) is not int or contract.get("version") != 1:
        errors.append("version must be 1")
    path(contract.get("source_root"), "source_root")
    workspaces = obj(contract.get("workspaces"), {"dev", "test", "prod"}, "workspaces")
    ids = []
    for target in ("dev", "test", "prod"):
        entry = obj(workspaces.get(target), {"id"}, f"workspaces.{target}")
        ident = uuid(entry.get("id"), f"workspaces.{target}.id")
        if ident:
            ids.append(ident)
    if len(ids) != len(set(ids)):
        errors.append("DEV, TEST and PROD workspaces must be distinct")
    git = obj(contract.get("dev_git"), {"workspace_id", "branch", "directory", "repository", "initial_sync"}, "dev_git")
    git_id = uuid(git.get("workspace_id"), "dev_git.workspace_id")
    dev_id = workspaces.get("dev", {}).get("id") if isinstance(workspaces.get("dev"), dict) else None
    if git_id and isinstance(dev_id, str):
        try:
            if git_id != str(UUID(dev_id)):
                errors.append("DEV Git workspace does not match DEV mapping")
        except ValueError:
            pass
    nonempty(git.get("branch"), "dev_git.branch")
    path(git.get("directory"), "dev_git.directory")
    repository = git.get("repository")
    if isinstance(repository, dict) and repository.get("provider") == "GitHub":
        repository = obj(repository, {"provider", "repository", "owner"}, "dev_git.repository")
        for key in ("repository", "owner"):
            nonempty(repository.get(key), f"dev_git.repository.{key}")
    elif isinstance(repository, dict) and repository.get("provider") == "AzureDevOps":
        repository = obj(repository, {"provider", "repository", "organization", "project"}, "dev_git.repository")
        for key in ("repository", "organization", "project"):
            nonempty(repository.get(key), f"dev_git.repository.{key}")
    else:
        errors.append("dev_git.repository.provider must be GitHub or AzureDevOps")
    if isinstance(git.get("directory"), str) and isinstance(contract.get("source_root"), str) and git["directory"].replace('\\', '/').strip('/') != contract["source_root"].replace('\\', '/').strip('/'):
        errors.append("DEV Git directory must match source_root")
    sync = obj(git.get("initial_sync"), {"direction", "result", "source_revision"}, "dev_git.initial_sync")
    if sync.get("direction") not in ("git-to-workspace", "workspace-to-git"):
        errors.append("initial_sync.direction is invalid")
    if sync.get("result") != "succeeded":
        errors.append("initial_sync.result must be succeeded")
    if not isinstance(sync.get("source_revision"), str) or not re.fullmatch(r"[a-fA-F0-9]{40}", sync["source_revision"]):
        errors.append("initial_sync.source_revision must be a full 40-character revision")
    protected = obj(contract.get("protected_resources"), {"test", "prod"}, "protected_resources")
    for target in ("test", "prod"):
        entry = obj(protected.get(target), {"environment", "identity_reference", "write_guard"}, f"protected_resources.{target}")
        for key in ("environment", "identity_reference"):
            nonempty(entry.get(key), f"protected_resources.{target}.{key}")
        if entry.get("write_guard") != f"ALLOW_FABRIC_{target.upper()}_WRITE":
            errors.append(f"protected_resources.{target}.write_guard is invalid")
    items = contract.get("managed_items")
    graph: dict[str, list[str]] = {}
    logical_ids = set()
    if not isinstance(items, list) or not items:
        errors.append("managed_items must be a nonempty list")
        items = []
    for index, value in enumerate(items):
        label = f"managed_items[{index}]"
        item = obj(value, {"path", "type", "logical_id", "dependencies"}, label)
        item_path = item.get("path")
        good_path = path(item_path, label + ".path")
        if not nonempty(item.get("type"), label + ".type"):
            pass
        elif item["type"].casefold() in ("report", "semanticmodel", "paginatedreport"):
            errors.append(f"{label}.type belongs to the separate Power BI deployment scope")
        ident = uuid(item.get("logical_id"), label + ".logical_id")
        if ident in logical_ids and ident is not None:
            errors.append(f"{label}.logical_id is duplicated")
        if ident:
            logical_ids.add(ident)
        deps = item.get("dependencies")
        if not isinstance(deps, list) or any(not isinstance(x, str) or not x.strip() for x in deps):
            errors.append(f"{label}.dependencies must be a list of paths")
            deps = []
        if good_path:
            if item_path in graph:
                errors.append(f"{label}.path is duplicated")
            graph[item_path] = deps
    for name, deps in graph.items():
        if any(dep not in graph for dep in deps):
            errors.append("A managed item has an unresolved dependency")
    visiting, visited = set(), set()
    def cycle(name: str) -> bool:
        if name in visiting:
            return True
        if name in visited:
            return False
        visiting.add(name)
        found = any(cycle(dep) for dep in graph[name] if dep in graph)
        visiting.remove(name)
        visited.add(name)
        return found
    if any(cycle(name) for name in graph if name not in visited):
        errors.append("managed item dependencies contain a cycle")
    exclusions = contract.get("exclusions")
    if not isinstance(exclusions, list) or any(not isinstance(x, str) for x in exclusions) or not EXCLUSIONS.issubset(set(exclusions)):
        errors.append("exclusions must include data_rows, generated_endpoints, schedules, run_history and credentials")
    return errors


def validate_git_baseline(contract: dict, repo: Path) -> list[str]:
    """Check recorded baseline against local Git objects, without fetching."""
    if validate(contract):
        return ["Fix contract errors before validating the Git baseline"]
    branch = contract["dev_git"]["branch"]
    revision = contract["dev_git"]["initial_sync"]["source_revision"]
    try:
        branch_check = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(repo), "check-ref-format", "--branch", branch],
            capture_output=True, timeout=15, check=False,
        )
        if branch_check.returncode:
            return ["DEV branch is not a valid local branch name"]
        result = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(repo), "merge-base", "--is-ancestor", revision, f"refs/heads/{branch}"],
            capture_output=True, timeout=15, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ["Unable to inspect the local Git baseline"]
    if result.returncode:
        return ["Baseline revision or DEV branch is absent, or revision is not an ancestor of DEV"]
    return []


def validate_live_baseline(contract: dict, observed: dict, repo: Path) -> list[str]:
    """Compare a fresh Fabric Git connection read with the approved baseline."""
    errors = validate_git_baseline(contract, repo)
    if errors:
        return errors
    if observed.get("status") != "observed" or observed.get("connection_state") != "ConnectedAndInitialized":
        return ["DEV workspace Git connection is unavailable or not initialized"]
    git = contract["dev_git"]
    try:
        if str(UUID(git["workspace_id"])) != str(UUID(observed.get("workspace_id", ""))):
            return ["Observed DEV workspace does not match the contract"]
    except (ValueError, TypeError, AttributeError):
        return ["Observed DEV workspace identity is invalid"]
    provider = observed.get("provider")
    if not isinstance(provider, dict):
        return ["Observed Git provider details are missing"]
    expected = git["repository"]
    checks = {"gitProviderType": expected["provider"], "repositoryName": expected["repository"], "branchName": git["branch"]}
    if expected["provider"] == "GitHub":
        checks["ownerName"] = expected["owner"]
    else:
        checks.update({"organizationName": expected["organization"], "projectName": expected["project"]})
    if any(provider.get(key) != value for key, value in checks.items()):
        return ["Observed Git provider, repository or branch differs from the contract"]
    if not isinstance(provider.get("directoryName"), str) or provider["directoryName"].strip("/") != git["directory"].strip("/"):
        return ["Observed Git directory differs from the contract"]
    sync = observed.get("sync")
    head = sync.get("head") if isinstance(sync, dict) else None
    if not isinstance(head, str) or not re.fullmatch(r"[a-fA-F0-9]{40}", head):
        return ["Observed workspace sync head is missing or invalid"]
    try:
        for left, right in ((git["initial_sync"]["source_revision"], head), (head, f"refs/heads/{git['branch']}")):
            result = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), "merge-base", "--is-ancestor", left, right], capture_output=True, timeout=15, check=False)
            if result.returncode:
                return ["Recorded baseline, workspace sync head and local DEV branch are not consistent"]
    except (OSError, subprocess.TimeoutExpired):
        return ["Unable to compare workspace sync head with local Git"]
    return []


def main() -> int:
    from strict_json import loads as strict_loads
    parser = argparse.ArgumentParser(description="Validate a JSON-formatted YAML managed item contract")
    parser.add_argument("contract", type=Path)
    parser.add_argument("--repo", type=Path, required=True, help="Repository containing the local DEV branch")
    parser.add_argument("--verify-live", action="store_true", help="Read and compare the DEV workspace Git connection with FABRIC_READ_TOKEN")
    args = parser.parse_args()
    try:
        contract = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        parser.exit(2, "Cannot read contract as JSON-formatted YAML.\n")
    errors = validate(contract)
    if not errors:
        errors = validate_git_baseline(contract, args.repo)
    if not errors and args.verify_live:
        from discover import get_fabric_git_connection
        errors = validate_live_baseline(contract, get_fabric_git_connection(contract["dev_git"]["workspace_id"]), args.repo)
    for error in errors:
        print(error)
    if errors:
        return 1
    if args.verify_live:
        print("Contract, local baseline and observed DEV Git connection are consistent; deployment access remains unverified.")
    else:
        print("Contract and local Git baseline are valid; live connection and access remain unverified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

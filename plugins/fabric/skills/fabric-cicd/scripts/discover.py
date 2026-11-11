"""Read-only repository discovery for the Fabric CI/CD lifecycle."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from uuid import UUID

sys.dont_write_bytecode = True
from workspace_resolution import _read_fabric


def git_lines(root: Path, *args: str) -> dict:
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), *args], capture_output=True,
            text=True, timeout=15, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "unknown", "values": [], "reason": type(exc).__name__}
    if result.returncode:
        return {"status": "unknown", "values": [], "reason": "git command failed"}
    return {"status": "known", "values": sorted(line for line in result.stdout.splitlines() if line)}


def get_fabric_git_connection(workspace_id: str) -> dict:
    """Read a selected workspace's connection, exposing only non-secret fields."""
    try:
        workspace = UUID(workspace_id)
        if workspace.int == 0:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Workspace ID must be a nonzero UUID") from None
    try:
        response = _read_fabric(f"workspaces/{workspace}/git/connection")
        if not isinstance(response, dict):
            raise ValueError
    except (OSError, ValueError):
        return {"status": "unknown", "reason": "Fabric connection response unavailable or invalid"}
    state = response.get("gitConnectionState")
    if state not in ("NotConnected", "Connected", "ConnectedAndInitialized"):
        return {"status": "unknown", "reason": "Unsupported Fabric connection state"}
    details = response.get("gitProviderDetails")
    sync = response.get("gitSyncDetails")
    safe = {"status": "observed", "workspace_id": str(workspace), "connection_state": state}
    if isinstance(details, dict):
        # These values identify the selected Git mapping; never return credentials.
        safe["provider"] = {key: details[key] for key in ("gitProviderType", "branchName", "directoryName", "repositoryName", "ownerName", "organizationName", "projectName") if isinstance(details.get(key), str)}
    if isinstance(sync, dict):
        safe["sync"] = {key: sync[key] for key in ("head", "lastSyncTime") if isinstance(sync.get(key), str)}
    return safe


def discover(root: Path, evidence: object = None, workspace_id: str | None = None) -> dict:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Repository path must be a directory")
    fabric = (root / "fabric").is_dir()
    pbi = (root / "pbi").is_dir()
    scope = "mixed" if fabric and pbi else "fabric-only" if fabric else "power-bi-only" if pbi else "unconfigured"
    cicd = root / "cicd"
    assets = sorted(str(path.relative_to(root)).replace("\\", "/") for path in cicd.rglob("*") if path.is_file() and "__pycache__" not in path.parts) if cicd.is_dir() else []
    if evidence is not None and not isinstance(evidence, dict):
        raise ValueError("Discovery evidence must be a JSON object")
    evidence = evidence or {}
    allowed = {"target_branches", "fabric_git_connection", "initial_sync_evidence"}
    if set(evidence) - allowed:
        raise ValueError("Discovery evidence contains unsupported fields")
    def supplied(key: str, required: set[str], optional: set[str] = frozenset()) -> dict:
        value = evidence.get(key)
        if value is None:
            return {"status": "unknown", "reason": "Requires explicit adopter evidence"}
        if not isinstance(value, dict) or not required.issubset(value) or set(value) - required - optional or any(not isinstance(v, str) or not v.strip() for v in value.values()):
            raise ValueError(f"Invalid {key} evidence")
        return {"status": "provided-unverified", **value}

    connection = supplied("fabric_git_connection", {"workspace_id", "branch", "directory"})
    sync = supplied("initial_sync_evidence", {"direction", "result", "source_revision"})
    branches = supplied("target_branches", {"dev"}, {"test", "prod"})
    if connection["status"] == "provided-unverified":
        try:
            if UUID(connection["workspace_id"]).int == 0:
                raise ValueError
        except ValueError:
            raise ValueError("Invalid fabric_git_connection workspace ID") from None
    if sync["status"] == "provided-unverified":
        if sync["direction"] not in ("git-to-workspace", "workspace-to-git") or sync["result"] not in ("succeeded", "failed", "unknown"):
            raise ValueError("Invalid initial_sync_evidence direction or result")
    if workspace_id:
        live_connection = get_fabric_git_connection(workspace_id)
        if connection["status"] == "provided-unverified":
            provider = live_connection.get("provider", {})
            if live_connection.get("status") != "observed":
                comparison = "unknown"
            else:
                same = (
                    str(UUID(connection["workspace_id"])) == live_connection.get("workspace_id")
                    and isinstance(provider.get("branchName"), str)
                    and isinstance(provider.get("directoryName"), str)
                    and connection["branch"] == provider.get("branchName")
                    and connection["directory"].strip("/") == provider["directoryName"].strip("/")
                )
                comparison = "matches" if same else "mismatch"
            connection = {"status": "compared", "comparison": comparison, "provided": connection, "observed": live_connection}
        else:
            connection = live_connection

    # Folder presence and user-supplied evidence are never authorization.
    return {
        "schema_version": 1,
        "repository": str(root),
        "scope_candidates": scope,
        "scope_approved": False,
        "source_roots": {"fabric": fabric, "power_bi": pbi},
        "existing_cicd_files": assets,
        "git_remotes": git_lines(root, "remote"),
        "local_branches": git_lines(root, "for-each-ref", "--format=%(refname:short)", "refs/heads"),
        "fabric_git_connection": connection,
        "initial_sync_evidence": sync,
        "target_branches": branches,
        "next_action": "Review scope and supply target and synchronization evidence before bootstrap.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Discover candidate CI/CD assets without writes or credentials")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Repository root to inspect")
    parser.add_argument("--evidence", type=Path, help="Optional non-secret JSON evidence; reported as unverified")
    parser.add_argument("--workspace-id", help="Explicit workspace UUID for read-only Fabric Git connection lookup")
    args = parser.parse_args()
    try:
        evidence = json.loads(args.evidence.read_text(encoding="utf-8")) if args.evidence else None
        report = discover(args.repo, evidence, args.workspace_id)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(2, f"Discovery failed: {exc}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

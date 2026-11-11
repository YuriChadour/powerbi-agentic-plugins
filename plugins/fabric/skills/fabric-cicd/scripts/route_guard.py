"""Pass resolved Jira intake to the existing branch guard; never create branches."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path


def route(repo: Path, guard: Path, *, scope: object, work_type: object, ticket: object, dev_branch: object = None) -> dict:
    if scope not in ("fabric-data-engineering-only", "power-bi", "other", "mixed", "unknown") or work_type not in ("bug", "feature", "story") or not isinstance(ticket, str) or not re.fullmatch(r"[A-Z]+-[0-9]+", ticket):
        return {"status": "blocked", "reason": "Resolved scope, work type and user-provided Jira key are required"}
    if scope == "fabric-data-engineering-only" and (not isinstance(dev_branch, str) or not dev_branch.strip()):
        return {"status": "blocked", "reason": "The configured DEV branch is required for exclusive Fabric data engineering"}
    if scope != "fabric-data-engineering-only" and dev_branch is not None:
        return {"status": "blocked", "reason": "DEV branch context is permitted only for exclusive Fabric data engineering"}
    try:
        repo = repo.resolve(strict=True)
        guard = guard.resolve(strict=True)
        if not repo.is_dir() or not guard.is_file() or guard.name.casefold() != "check_git_branch_guard.ps1":
            raise ValueError
        command = ["powershell", "-NoProfile", "-File", str(guard), "-Scope", scope, "-WorkType", work_type, "-Ticket", ticket]
        if scope == "fabric-data-engineering-only":
            command.extend(["-DevBranch", dev_branch])
        result = subprocess.run(command, cwd=repo, capture_output=True, timeout=30, check=False)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {"status": "blocked", "reason": "The installed branch guard could not be run"}
    return {"status": "allowed" if result.returncode == 0 else "blocked", "branch_validated": result.returncode == 0}


def main() -> int:
    parser = argparse.ArgumentParser(description="Pass resolved intake to the installed Git branch guard")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--guard", type=Path, required=True, help="Path to the installed check_git_branch_guard.ps1")
    parser.add_argument("--scope", required=True)
    parser.add_argument("--work-type", required=True)
    parser.add_argument("--ticket", required=True)
    parser.add_argument("--dev-branch")
    args = parser.parse_args()
    result = route(args.repo, args.guard, scope=args.scope, work_type=args.work_type, ticket=args.ticket, dev_branch=args.dev_branch)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "allowed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

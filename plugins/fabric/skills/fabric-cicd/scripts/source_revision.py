"""Inspect selected local Git revision and baseline without fetching or writes."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_target


def inspect(repo: Path, contract: dict, managed: dict) -> dict:
    if validate_target(contract) or validate_managed(managed):
        return {"status": "unknown", "reason": "Source or managed contract is invalid"}
    if contract["source"]["branch"] != managed["dev_git"]["branch"]:
        return {"status": "unknown", "reason": "Target and managed DEV branches differ"}
    revision = contract["source"]["revision"].lower()
    branch = managed["dev_git"]["branch"]
    baseline = managed["dev_git"]["initial_sync"]["source_revision"]
    def run(*args):
        result = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, timeout=30, check=False)
        if result.returncode:
            raise ValueError
        return result.stdout
    try:
        run("check-ref-format", "--branch", branch)
        actual = run("rev-parse", "--verify", revision + "^{commit}").decode("ascii").strip().lower()
        if actual != revision:
            raise ValueError
        run("merge-base", "--is-ancestor", revision, "refs/heads/" + branch)
        run("merge-base", "--is-ancestor", baseline, revision)
    except (OSError, ValueError, UnicodeError, subprocess.TimeoutExpired):
        return {"status": "unknown", "reason": "Selected commit, DEV branch or recorded baseline could not be verified locally"}
    return {"status": "observed", "repository_identity_verified": False, "live_git_integration_verified": False, "release_authorized": False}

"""Render secretless Fabric source-validation assets, not a release pipeline."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
from render_files import apply, plan
from strict_json import loads as strict_loads
from validate_managed_items import validate


def desired_files(skill_root: Path, manifest: object, agent_image: str, python_version: str) -> dict[str, bytes]:
    errors = validate(manifest)
    if errors:
        raise ValueError("Managed-item contract must be valid before rendering: " + "; ".join(errors))
    if not isinstance(agent_image, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", agent_image):
        raise ValueError("Agent image must be an explicit simple image name")
    if not isinstance(python_version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", python_version):
        raise ValueError("Python version must be an exact major.minor.patch version")
    source_root = PurePosixPath(manifest["source_root"].replace("\\", "/")).as_posix()
    if source_root == "." or not re.fullmatch(r"[A-Za-z0-9._ -]+(?:/[A-Za-z0-9._ -]+)*", source_root):
        raise ValueError("Source root cannot be safely represented as a path-scoped policy filter")
    if source_root.casefold() == "pbi" or source_root.casefold().startswith("pbi/"):
        raise ValueError("Fabric validation cannot use the separate Power BI source root")
    assets: dict[str, bytes] = {}
    templates = skill_root / "assets" / "templates"
    for name in ("fabric-validation.yml", "validation-steps.yml"):
        content = (templates / name).read_text(encoding="utf-8")
        content = content.replace("default: ''", "default: '" + agent_image + "'")
        content = content.replace("default: '3.11.4'", "default: '" + python_version + "'")
        assets["cicd/" + name] = content.encode("utf-8")
    for name in ("scan_sources.py", "strict_json.py", "validate_managed_items.py", "validate_notebooks.py", "validate_item_files.py", "validate_source_tree.py"):
        assets["cicd/" + name] = (skill_root / "scripts" / name).read_bytes()
    policy_paths = ["/" + source_root + "/*", "/cicd/managed-items.yml"]
    policy_paths.extend("/" + path for path in sorted(assets))
    policy = (
        "# Fabric source validation policy\n\n"
        "Register `cicd/fabric-validation.yml` as a secretless Azure Repos build validation pipeline. "
        "On each explicitly selected protected target branch, configure a path-scoped build policy "
        "with the following filter, after reviewing existing policy and permissions:\n\n"
        "```text\n" + ";".join(policy_paths) + "\n```\n\n"
        "Use a clean, ephemeral hosted agent without pre-existing Fabric credentials. "
        "Keep Power BI policy and credentials separate. Do not attach Fabric deployment identities, "
        "protected variable groups or service connections to this validation pipeline. "
        "Confirm actual path-filter semantics and required checks for your Azure DevOps version. "
        "This document does not create or modify any Azure DevOps resource.\n\n"
        "Reference: https://learn.microsoft.com/en-us/azure/devops/repos/git/branch-policies#use-path-filters-with-branch-policies\n"
    )
    assets["cicd/validation-policy.md"] = policy.encode("utf-8")
    return assets


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan or apply reviewed validation-only assets")
    parser.add_argument("mode", choices=("plan", "save-plan", "apply"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--agent-image", required=True)
    parser.add_argument("--python-version", required=True)
    parser.add_argument("--output", type=Path, help="New review file, only for save-plan")
    parser.add_argument("--reviewed", type=Path, help="Saved reviewed plan, required for apply")
    parser.add_argument("--replace", action="append", default=[], help="Explicitly approved existing path to replace")
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None) or (args.mode == "apply") != (args.reviewed is not None):
        parser.error("save-plan requires --output; apply requires --reviewed")
    if args.mode != "apply" and args.replace:
        parser.error("--replace is valid only with apply")
    try:
        repo = args.repo.resolve(strict=True)
        manifest_path = repo / "cicd" / "managed-items.yml"
        if manifest_path.is_symlink() or repo not in manifest_path.resolve(strict=True).parents:
            raise ValueError("Managed-item contract path is unsafe")
        manifest_bytes = manifest_path.read_bytes()
        manifest = strict_loads(manifest_bytes.decode("utf-8-sig"))
        desired = desired_files(Path(__file__).resolve().parents[1], manifest, args.agent_image, args.python_version)
        changes = plan(repo, desired)
        review = {"version": 1, "repository": str(repo), "agent_image": args.agent_image, "python_version": args.python_version, "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(), "changes": changes}
        if args.mode == "apply":
            saved = strict_loads(args.reviewed.read_text(encoding="utf-8"))
            if saved != review:
                raise ValueError("Saved validation plan is stale; review a new plan")
            completed = apply(repo, desired, changes, set(args.replace))
            print(json.dumps({"status": "applied", "changed_files": len(completed), "scope": "validation-only"}))
        elif args.mode == "save-plan":
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(review, stream, indent=2, sort_keys=True)
                stream.write("\n")
            print(json.dumps({"status": "saved", "scope": "validation-only"}))
        else:
            print(json.dumps(review, indent=2, sort_keys=True))
    except (ValueError, RuntimeError) as exc:
        parser.exit(1, f"Validation asset operation failed: {exc}\n")
    except (OSError, UnicodeError):
        parser.exit(1, "Validation asset operation failed; check file paths and permissions.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

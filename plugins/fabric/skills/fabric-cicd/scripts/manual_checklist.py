"""Build a target-specific manual checklist without deploying or recording success."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from scan_sources import contains_secret
from render_files import apply, plan
from validate_target_contract import validate
from manual_evidence import required_checks
from strict_json import loads as strict_loads


def checklist(contract: object) -> str:
    if validate(contract):
        raise ValueError("A valid target contract is required")
    target = contract["target"]
    selector = target.get("workspace_id", target.get("workspace_name"))
    values = [selector, target["lakehouse"]["name"], contract["source"]["revision"]]
    values.extend(item["path"] for item in contract["managed_items"])
    # JSON strings keep newlines and Markdown syntax from changing the checklist.
    encoded = [json.dumps(value, ensure_ascii=True) for value in values]
    if any(contains_secret(value) for value in encoded):
        raise ValueError("Checklist input contains credential-like content")
    check_ids = required_checks(contract)
    lines = [
        "# Manual Fabric target verification", "",
        "Status: PENDING. This checklist is not evidence of a successful deployment.", "",
        "Target class: " + target["class"], "Workspace selector: `" + encoded[0].replace('`', '\\u0060') + "`",
        "Source revision: `" + encoded[2] + "`", "",
        "Record the resolved workspace ID, deployed artifact digest, run ID, reviewer, timestamp, and results in the approved evidence location. Do not record secrets.", "",
        "- [ ] `workspace`: Confirm the workspace ID, capacity and approved identities match the target contract.",
        "- [ ] `lakehouse`: Confirm the schema-enabled Lakehouse and its SQL endpoint are ready: `" + encoded[1].replace('`', '\\u0060') + "`.",
        "- [ ] `bindings`: Confirm connections and managed dependencies are bound to this target.",
    ]
    for check_id, item in zip(check_ids[4:], encoded[3:]):
        lines.append("- [ ] `" + check_id + "`: Verify deployed definition and bindings for `" + item.replace('`', '\\u0060') + "`.")
    lines.extend([
        "- [ ] `schedules`: Confirm schedules remain disabled and no unapproved workloads ran.",
        "- [ ] Record each result and any residual items in the approved evidence location.", "",
        "Runtime checks that write data require explicit selection and separate authorization. A pending or failed check is not a successful verification.", "",
    ])
    return "\n".join(lines)


def output_path(target_key: str) -> str:
    if not isinstance(target_key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", target_key):
        raise ValueError("Target key must contain only lowercase letters, digits and hyphens")
    return f"cicd/targets/{target_key}/manual-verification.md"


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview, plan or apply a target-specific manual verification checklist")
    parser.add_argument("contract", type=Path)
    parser.add_argument("--repo", type=Path, help="Existing adopter repository for a reviewable file plan")
    parser.add_argument("--target-key", help="Explicit target-specific output folder")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--save-plan", type=Path, help="Save the review plan to a new file")
    action.add_argument("--reviewed", type=Path, help="Apply an unchanged previously saved review plan")
    parser.add_argument("--replace", action="append", default=[], help="Explicitly approve replacement of this relative path")
    args = parser.parse_args()
    if bool(args.repo) != bool(args.target_key) or ((args.save_plan or args.reviewed or args.replace) and not args.repo):
        parser.error("--repo and --target-key are required together for file planning")
    if args.replace and not args.reviewed:
        parser.error("--replace requires --reviewed")
    try:
        contract_bytes = args.contract.read_bytes()
        contract = strict_loads(contract_bytes.decode("utf-8"))
        content = checklist(contract)
        if not args.repo:
            print(content, end="")
            return 0
        desired = {output_path(args.target_key): content.encode("utf-8")}
        changes = plan(args.repo, desired)
        review = {"version": 1, "repository": str(args.repo.resolve(strict=True)), "contract_sha256": hashlib.sha256(contract_bytes).hexdigest(), "changes": changes}
        if args.reviewed:
            saved = strict_loads(args.reviewed.read_text(encoding="utf-8"))
            if saved != review:
                parser.exit(1, "Saved checklist plan is stale; review a new plan.\n")
            if any(change["action"] == "replace" and change["path"] not in args.replace for change in changes):
                parser.exit(1, "Existing checklist requires explicit --replace approval.\n")
            completed = apply(args.repo, desired, changes, set(args.replace))
            print(json.dumps({"status": "applied", "changed_files": len(completed), "verification": "pending"}))
        elif args.save_plan:
            with args.save_plan.open("x", encoding="utf-8") as stream:
                json.dump(review, stream, indent=2, sort_keys=True)
                stream.write("\n")
            print(json.dumps({"status": "saved", "verification": "pending"}))
        else:
            print(json.dumps(review, indent=2, sort_keys=True))
    except (OSError, UnicodeError, ValueError, RuntimeError):
        parser.exit(1, "Cannot generate checklist; check the non-secret target contract.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

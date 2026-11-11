"""Review and generate an isolated, non-secret target contract and checklist.

This offline generator does not inspect a workspace or authorize deployment.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path
from uuid import UUID

sys.dont_write_bytecode = True
from manual_checklist import checklist, output_path
from manual_evidence import required_checks
from manual_tasklist import build as build_tasklist
from render_files import apply, plan
from strict_json import loads as strict_loads
from target_guard import validate_target
from target_scope import matches as matches_scope
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate


def desired_files(contract: object, target_key: str) -> dict[str, bytes]:
    if validate(contract):
        raise ValueError("Target contract is invalid")
    checklist_path = output_path(target_key)
    contract_path = checklist_path.rsplit("/", 1)[0] + "/target.json"
    target = (json.dumps(contract, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode("utf-8")
    template = {"version": 1, "target_id": contract["target"].get("workspace_id", ""), "artifact_sha256": "", "deployment_run": "", "reviewer": "", "recorded_at": "", "results": {key: "pending" for key in required_checks(contract)}}
    template_path = checklist_path.rsplit("/", 1)[0] + "/manual-evidence-template.json"
    tasklist_path = checklist_path.rsplit("/", 1)[0] + "/manual-tasklist.json"
    setup_path = checklist_path.rsplit("/", 1)[0] + "/SETUP.md"
    setup = (Path(__file__).resolve().parents[1] / "assets" / "templates" / "SETUP.md").read_bytes()
    files = {contract_path: target, checklist_path: checklist(contract).encode("utf-8"), tasklist_path: (json.dumps(build_tasklist(contract), indent=2, sort_keys=True) + "\n").encode("utf-8"), template_path: (json.dumps(template, indent=2, sort_keys=True) + "\n").encode("utf-8"), setup_path: setup}
    if "binding_mappings" in contract:
        environment = contract["target"]["class"].upper()
        replacements = [{"find_value": mapping["source_id"], "replace_value": {environment: mapping["target_id"]}, "item_type": mapping["item_type"], "file_path": mapping["item_path"].replace("\\", "/") + ("/notebook-content.py" if mapping["item_type"] == "Notebook" else "/pipeline-content.json")} for mapping in contract["binding_mappings"]]
        parameter_path = checklist_path.rsplit("/", 1)[0] + "/binding-parameters.yml"
        files[parameter_path] = (json.dumps({"find_replace": replacements}, indent=2, sort_keys=True) + "\n").encode("utf-8")
    return files


def bind_workspace(contract: object, managed: object, workspace_id: object) -> dict:
    """Bind a caller-selected ID into a new rehearsal contract, without cloud reads."""
    if validate(contract) or validate_managed(managed) or not matches_scope(contract, managed):
        raise ValueError("Target and managed scope must be valid and consistent")
    target = contract["target"]
    try:
        workspace = UUID(workspace_id) if isinstance(workspace_id, str) else None
        if (target["class"] != "rehearsal" or not target.get("workspace_name") or target.get("workspace_id")
                or workspace is None or not workspace.int
                or validate_target("rehearsal", str(workspace), {name: item["id"] for name, item in managed["workspaces"].items()})
                or contract["source"]["branch"] != managed["dev_git"]["branch"]
                or contract["source"]["source_root"].replace("\\", "/").strip("/") != managed["source_root"].replace("\\", "/").strip("/")):
            raise ValueError
        result = copy.deepcopy(contract)
        result["target"].pop("workspace_name")
        result["target"]["workspace_id"] = str(workspace)
        if validate(result):
            raise ValueError
        return result
    except (TypeError, ValueError, KeyError, AttributeError):
        raise ValueError("Selected workspace ID or rehearsal target is invalid") from None


def check_stale_bindings(repo: Path, contract: object, target_key: str) -> None:
    """Never leave an older generated binding file silently associated with a target."""
    if isinstance(contract, dict) and "binding_mappings" not in contract:
        relative = output_path(target_key).rsplit("/", 1)[0] + "/binding-parameters.yml"
        path = repo.joinpath(*relative.split("/"))
        if path.exists() or path.is_symlink():
            raise ValueError("A prior binding parameter file requires explicit review before removing mappings")


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or apply target-specific offline configuration")
    parser.add_argument("mode", choices=("plan", "save-plan", "apply"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--target-key", required=True)
    parser.add_argument("--managed-contract", type=Path, help="Required to bind a selected workspace ID")
    parser.add_argument("--resolved-workspace-id", help="Caller-selected rehearsal workspace UUID; independently verify it before protected use")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reviewed", type=Path)
    parser.add_argument("--replace", action="append", default=[])
    args = parser.parse_args()
    if (args.mode == "save-plan") != bool(args.output) or (args.mode == "apply") != bool(args.reviewed) or (args.mode != "apply" and args.replace):
        parser.error("save-plan requires --output; apply requires --reviewed and optionally --replace")
    if (args.resolved_workspace_id is None) != (args.managed_contract is None):
        parser.error("Workspace binding requires both --managed-contract and --resolved-workspace-id")
    try:
        raw = args.contract.read_bytes()
        contract = strict_loads(raw.decode("utf-8"))
        binding = None
        if args.resolved_workspace_id is not None:
            managed_raw = args.managed_contract.read_bytes()
            bound = bind_workspace(contract, strict_loads(managed_raw.decode("utf-8-sig")), args.resolved_workspace_id)
            binding = {"workspace_name": contract["target"]["workspace_name"], "workspace_id": bound["target"]["workspace_id"], "managed_contract_sha256": hashlib.sha256(managed_raw).hexdigest(), "resolution": "caller-supplied-unverified"}
            contract = bound
        check_stale_bindings(args.repo, contract, args.target_key)
        desired = desired_files(contract, args.target_key)
        changes = plan(args.repo, desired)
        review = {"version": 1, "repository": str(args.repo.resolve(strict=True)), "contract_sha256": hashlib.sha256(raw).hexdigest(), "changes": changes}
        if binding is not None:
            review["workspace_binding"] = binding
        if args.mode == "apply":
            saved = strict_loads(args.reviewed.read_text(encoding="utf-8"))
            if saved != review:
                parser.exit(1, "Target overlay review is stale; generate a new plan.\n")
            completed = apply(args.repo, desired, changes, set(args.replace))
            print(json.dumps({"status": "applied", "files_changed": len(completed), "target": "unverified", "verification": "pending"}))
        elif args.mode == "save-plan":
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(review, stream, indent=2, sort_keys=True)
                stream.write("\n")
            print(json.dumps({"status": "saved", "target": "unverified"}))
        else:
            print(json.dumps(review, indent=2, sort_keys=True))
    except UnicodeError:
        parser.exit(1, "Cannot read target contract as UTF-8.\n")
    except ValueError as exc:
        parser.exit(1, f"Cannot generate target overlay: {exc}\n")
    except (OSError, RuntimeError):
        parser.exit(1, "Cannot generate target overlay; check the non-secret inputs and replacement approvals.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Read-only target plan and separately requested local plan persistence."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from strict_json import loads as strict_loads
from validate_target_contract import validate


def plan(contract: object) -> dict:
    errors = validate(contract)
    if errors:
        return {"version": 1, "status": "invalid", "errors": errors}
    return {
        "version": 1,
        "status": "inputs-valid-target-unverified",
        "source_revision": contract["source"]["revision"].lower(),
        "target_class": contract["target"]["class"],
        "target_selector": "id" if contract["target"].get("workspace_id") else "name",
        "workspace_creation_requires_resolution": not bool(contract["target"].get("workspace_id")),
        "managed_item_count": len(contract["managed_items"]),
        "identity_count": len(contract["identities"]),
        "runtime_selected": contract["verification"]["runtime_selected"],
        "retention_days": contract["evidence"]["retention_days"],
        "next_action": "Resolve target, scope, protected resources and permissions before requesting approval.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect a target contract or explicitly save a redacted plan")
    parser.add_argument("mode", choices=("plan", "status", "save-plan"))
    parser.add_argument("contract", type=Path)
    parser.add_argument("--output", type=Path, help="New output file; required only for save-plan")
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None):
        parser.error("--output is required only with save-plan")
    try:
        contract = strict_loads(args.contract.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        parser.exit(2, "Cannot read target contract as JSON.\n")
    report = plan(contract)
    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if report["status"] == "invalid":
        print(rendered, end="")
        return 1
    if args.mode == "save-plan":
        try:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(rendered)
        except OSError:
            parser.exit(2, "Cannot create plan output; select a new writable file.\n")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

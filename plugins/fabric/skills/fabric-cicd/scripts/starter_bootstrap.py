"""Review and create a minimal offline Fabric lifecycle starter."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from render_files import apply, plan
from strict_json import loads as strict_loads
from validate_managed_items import validate


def desired_files(skill_root: Path, contract: bytes) -> dict[str, bytes]:
    """Render only an explicitly supplied, valid workspace and item mapping."""
    data = strict_loads(contract.decode("utf-8-sig"))
    errors = validate(data)
    if errors:
        raise ValueError("Supply a valid managed-item mapping: " + "; ".join(errors))
    templates = skill_root / "assets" / "templates"
    return {
        "cicd/managed-items.yml": contract,
        "cicd/SETUP.md": (templates / "SETUP.md").read_bytes(),
    }


def execute(mode: str, repo: Path, contract: Path, output: Path | None, reviewed: Path | None, replacements: list[str]) -> dict:
    desired = desired_files(Path(__file__).resolve().parents[1], contract.read_bytes())
    changes = plan(repo, desired)
    review = {"version": 1, "scope": "offline-starter", "repository": str(repo.resolve(strict=True)), "changes": changes}
    if mode == "apply":
        if strict_loads(reviewed.read_text(encoding="utf-8")) != review:
            raise ValueError("Saved starter plan is stale; review a new plan")
        completed = apply(repo, desired, changes, set(replacements))
        return {"status": "applied", "changed_files": len(completed), "contract": "supplied-unverified"}
    if mode == "save-plan":
        with output.open("x", encoding="utf-8") as stream:
            json.dump(review, stream, indent=2, sort_keys=True)
            stream.write("\n")
        return {"status": "saved", "scope": "offline-starter"}
    return review


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or create an offline Fabric starter")
    parser.add_argument("mode", choices=("plan", "save-plan", "apply"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--input-contract", type=Path, required=True, help="Explicit managed-item mapping to review")
    parser.add_argument("--output", type=Path, help="New review file, only for save-plan")
    parser.add_argument("--reviewed", type=Path, help="Saved reviewed plan, required for apply")
    parser.add_argument("--replace", action="append", default=[], help="Explicitly approved existing path to replace")
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None) or (args.mode == "apply") != (args.reviewed is not None):
        parser.error("save-plan requires --output; apply requires --reviewed")
    if args.mode != "apply" and args.replace:
        parser.error("--replace is valid only with apply")
    try:
        print(json.dumps(execute(args.mode, args.repo, args.input_contract, args.output, args.reviewed, args.replace), indent=2, sort_keys=True))
    except UnicodeError:
        parser.exit(1, "Starter mapping must be UTF-8.\n")
    except (ValueError, RuntimeError) as exc:
        parser.exit(1, f"Starter operation failed: {exc}\n")
    except OSError:
        parser.exit(1, "Starter operation failed; check file paths and permissions.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

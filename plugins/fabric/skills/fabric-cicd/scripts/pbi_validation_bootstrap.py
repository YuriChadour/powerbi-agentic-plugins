"""Generate only the opt-in, secretless Power BI source check."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from strict_json import loads as strict_loads

sys.dont_write_bytecode = True
from render_files import apply, plan
from validate_pbi_mapping import validate


def desired_files(skill: Path, mapping: object, image: str, python: str) -> dict[str, bytes]:
    errors = validate(mapping)
    if errors:
        raise ValueError("Approved Power BI mapping required: " + "; ".join(errors))
    if not isinstance(image, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", image):
        raise ValueError("An explicit simple agent image is required")
    if not isinstance(python, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", python):
        raise ValueError("An exact Python version is required")
    template = (skill / "assets" / "templates" / "powerbi-validation.yml").read_text(encoding="utf-8")
    template = template.replace("default: ''", "default: '" + image + "'").replace("default: '3.11.4'", "default: '" + python + "'")
    files = {"cicd/powerbi-validation.yml": template.encode("utf-8")}
    for name in ("scan_sources.py", "strict_json.py", "validate_pbi_mapping.py", "validate_powerbi.py"):
        files["cicd/powerbi/" + name] = (skill / "scripts" / name).read_bytes()
    return files


def execute(mode: str, repo_path: Path, image: str, python: str, output: Path | None, reviewed: Path | None, replacements: list[str]) -> dict:
    repo = repo_path.resolve(strict=True)
    mapping_file = repo / "cicd" / "pbi-assets.yml"
    if mapping_file.is_symlink() or repo not in mapping_file.resolve(strict=True).parents:
        raise ValueError("Power BI mapping path is unsafe")
    raw = mapping_file.read_bytes()
    mapping = strict_loads(raw.decode("utf-8-sig"))
    desired = desired_files(Path(__file__).resolve().parents[1], mapping, image, python)
    changes = plan(repo, desired)
    review = {"version": 1, "repository": str(repo), "mapping_sha256": hashlib.sha256(raw).hexdigest(), "agent_image": image, "python_version": python, "changes": changes}
    if mode == "apply":
        if strict_loads(reviewed.read_text(encoding="utf-8-sig")) != review:
            raise ValueError("Saved Power BI validation plan is stale")
        completed = apply(repo, desired, changes, set(replacements))
        return {"status": "applied", "changed_files": len(completed), "scope": "power-bi-validation-only"}
    if mode == "save-plan":
        with output.open("x", encoding="utf-8") as stream:
            json.dump(review, stream, indent=2, sort_keys=True)
            stream.write("\n")
        return {"status": "saved", "scope": "power-bi-validation-only"}
    return review


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or create opt-in Power BI validation assets")
    parser.add_argument("mode", choices=("plan", "save-plan", "apply"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--agent-image", required=True)
    parser.add_argument("--python-version", required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reviewed", type=Path)
    parser.add_argument("--replace", action="append", default=[])
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None) or (args.mode == "apply") != (args.reviewed is not None) or (args.replace and args.mode != "apply"):
        parser.error("save-plan requires --output; apply requires --reviewed")
    try:
        result = execute(args.mode, args.repo, args.agent_image, args.python_version, args.output, args.reviewed, args.replace)
        print(json.dumps(result, indent=2, sort_keys=True))
    except (OSError, UnicodeError, ValueError, RuntimeError):
        parser.exit(1, "Cannot generate Power BI validation assets; check mapping, review and inputs.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

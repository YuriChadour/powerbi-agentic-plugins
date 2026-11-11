"""Review and render an offline source-snapshot pipeline, without deploying."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from render_files import apply, plan
from dependency_lock import inspect as inspect_lock
from strict_json import loads as strict_loads
from validate_managed_items import validate

SCRIPTS = ("pipeline_source_snapshot.py", "package_git_source.py", "release_artifact.py", "strict_json.py", "dependency_lock.py", "scan_sources.py", "validate_managed_items.py", "validate_notebooks.py", "validate_item_files.py", "validate_snapshot.py")


def desired_files(skill_root: Path, manifest: object, agent_image: str, python_version: str, lock_bytes: bytes | None = None, include_key_vault_example: bool = False) -> dict[str, bytes]:
    if validate(manifest):
        raise ValueError("A valid managed-item contract is required")
    if not isinstance(agent_image, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", agent_image):
        raise ValueError("An explicit simple agent image is required")
    if not isinstance(python_version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", python_version):
        raise ValueError("An exact Python version is required")
    if type(include_key_vault_example) is not bool:
        raise ValueError("Key Vault example selection must be explicit")
    template = (skill_root / "assets" / "templates" / "fabric-source-snapshot.yml").read_text(encoding="utf-8")
    template = template.replace("default: ''", "default: '" + agent_image + "'").replace("default: '3.11.4'", "default: '" + python_version + "'")
    files = {"cicd/fabric-source-snapshot.yml": template.encode()}
    files.update({"cicd/" + name: (skill_root / "scripts" / name).read_bytes() for name in SCRIPTS})
    if lock_bytes is not None:
        inspect_lock(lock_bytes)
        files["cicd/requirements-fabric-cicd.lock"] = lock_bytes
    if include_key_vault_example:
        files["cicd/key-vault-preflight.example.yml"] = (skill_root / "assets" / "templates" / "key-vault-preflight.example.yml").read_bytes()
    return files


def execute(mode: str, repo: Path, agent_image: str, python_version: str, output: Path | None, reviewed: Path | None, replacements: list[str], lock_source: Path | None = None, include_key_vault_example: bool = False) -> dict:
    root = repo.resolve(strict=True)
    manifest_path = root / "cicd" / "managed-items.yml"
    if manifest_path.is_symlink() or root not in manifest_path.resolve(strict=True).parents:
        raise ValueError("Managed-item mapping path is unsafe")
    raw = manifest_path.read_bytes()
    lock_bytes = None
    if lock_source is not None:
        with lock_source.open("rb") as stream:
            lock_bytes = stream.read(8 * 1024 * 1024 + 1)
        if len(lock_bytes) > 8 * 1024 * 1024:
            raise ValueError("Selected dependency lock exceeds size limits")
    desired = desired_files(Path(__file__).resolve().parents[1], strict_loads(raw.decode("utf-8-sig")), agent_image, python_version, lock_bytes, include_key_vault_example)
    changes = plan(root, desired)
    review = {"version": 1, "scope": "source-snapshot-only", "repository": str(root), "agent_image": agent_image, "python_version": python_version, "include_key_vault_example": include_key_vault_example, "manifest_sha256": hashlib.sha256(raw).hexdigest(), "changes": changes}
    if mode == "apply":
        if strict_loads(reviewed.read_text(encoding="utf-8")) != review:
            raise ValueError("Saved snapshot plan is stale; review a new plan")
        completed = apply(root, desired, changes, set(replacements))
        return {"status": "applied", "changed_files": len(completed), "release_authorized": False}
    if mode == "save-plan":
        with output.open("x", encoding="utf-8") as stream:
            json.dump(review, stream, indent=2, sort_keys=True)
            stream.write("\n")
        return {"status": "saved", "scope": "source-snapshot-only"}
    return review


def main() -> int:
    parser = argparse.ArgumentParser(description="Review or render a source-only snapshot pipeline")
    parser.add_argument("mode", choices=("plan", "save-plan", "apply"))
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--agent-image", required=True)
    parser.add_argument("--python-version", required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reviewed", type=Path)
    parser.add_argument("--replace", action="append", default=[])
    parser.add_argument("--lock-source", type=Path, help="Explicit reviewed dependency lock to include in the generated files")
    parser.add_argument("--include-key-vault-example", action="store_true", help="Include the separate protected-job Key Vault example")
    args = parser.parse_args()
    if (args.mode == "save-plan") != (args.output is not None) or (args.mode == "apply") != (args.reviewed is not None) or (args.mode != "apply" and args.replace):
        parser.error("save-plan requires --output; apply requires --reviewed and permits --replace")
    try:
        print(json.dumps(execute(args.mode, args.repo, args.agent_image, args.python_version, args.output, args.reviewed, args.replace, args.lock_source, args.include_key_vault_example), indent=2, sort_keys=True))
    except (ValueError, RuntimeError) as exc:
        parser.exit(1, f"Snapshot asset operation failed: {exc}\n")
    except (OSError, UnicodeError):
        parser.exit(1, "Snapshot asset operation failed; check paths and permissions.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

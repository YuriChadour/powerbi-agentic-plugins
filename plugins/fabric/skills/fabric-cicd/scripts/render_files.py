"""Plan and apply explicitly approved repository file changes without network access."""
from __future__ import annotations

import difflib
import hashlib
import os
import stat
import tempfile
from pathlib import Path

from release_artifact import safe_name
from scan_sources import contains_secret


def _target(root: Path, name: str) -> Path:
    if not safe_name(name):
        raise ValueError("A requested output path is unsafe")
    candidate = root.joinpath(*name.split("/"))
    current = root
    parts = name.split("/")
    for index, component in enumerate(parts):
        current = current / component
        if current.is_symlink():
            raise ValueError("A requested output traverses a symbolic link")
        if index < len(parts) - 1 and current.exists() and not current.is_dir():
            raise ValueError("A requested output parent is not a directory")
    if root not in candidate.resolve().parents:
        raise ValueError("A requested output escapes the repository")
    return candidate


def plan(root: Path, desired: dict[str, bytes]) -> list[dict]:
    root = root.resolve(strict=True)
    if not root.is_dir() or not isinstance(desired, dict) or not desired:
        raise ValueError("An existing repository and output files are required")
    if any(not isinstance(name, str) for name in desired) or len({name.casefold() for name in desired}) != len(desired):
        raise ValueError("Output paths collide")
    changes = []
    for name, new in sorted(desired.items()):
        path = _target(root, name)
        if not isinstance(new, bytes):
            raise ValueError("Output content must be bytes")
        try:
            before = path.read_bytes() if path.exists() else None
            old_text = before.decode("utf-8-sig") if before is not None else ""
            new_text = new.decode("utf-8-sig")
        except (OSError, UnicodeError) as exc:
            raise ValueError("Output is not a readable UTF-8 file") from exc
        if contains_secret(old_text) or contains_secret(new_text):
            raise ValueError("A proposed diff contains credential-like content; review it outside the renderer")
        action = "create" if before is None else "unchanged" if before == new else "replace"
        diff = "" if action == "unchanged" else "".join(difflib.unified_diff(old_text.splitlines(keepends=True), new_text.splitlines(keepends=True), fromfile="existing/" + name, tofile="proposed/" + name))
        changes.append({"path": name, "action": action, "before_sha256": hashlib.sha256(before).hexdigest() if before is not None else None, "after_sha256": hashlib.sha256(new).hexdigest(), "diff": diff})
    return changes


def apply(root: Path, desired: dict[str, bytes], reviewed: list[dict], approved_replacements: set[str]) -> list[str]:
    """Apply only the reviewed plan; report partial progress on an I/O failure."""
    root = root.resolve(strict=True)
    current = plan(root, desired)
    if current != reviewed:
        raise ValueError("The output plan is stale; review the new diff")
    replacements = {entry["path"] for entry in current if entry["action"] == "replace"}
    if not replacements.issubset(approved_replacements):
        raise ValueError("Existing files require explicit replacement approval")
    completed = []
    try:
        for entry in current:
            if entry["action"] == "unchanged":
                continue
            name = entry["path"]
            path = _target(root, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path = _target(root, name)
            if entry["action"] == "create":
                with path.open("xb") as stream:
                    stream.write(desired[name])
            else:
                if hashlib.sha256(path.read_bytes()).hexdigest() != entry["before_sha256"]:
                    raise ValueError("An existing output changed after review")
                mode = stat.S_IMODE(path.stat().st_mode)
                temp_path = None
                try:
                    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".fabric-cicd-", delete=False) as stream:
                        temp_path = Path(stream.name)
                        stream.write(desired[name])
                    os.chmod(temp_path, mode)
                    os.replace(temp_path, path)
                finally:
                    if temp_path is not None and temp_path.exists():
                        temp_path.unlink()
            completed.append(name)
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"File application stopped after {len(completed)} completed change(s); review and replan") from exc
    return completed

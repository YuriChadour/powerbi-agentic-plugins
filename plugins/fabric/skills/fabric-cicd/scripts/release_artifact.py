"""Deterministic release archive primitives; this module does not authorize deployment."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import stat
import zipfile
import zlib
from pathlib import Path, PurePosixPath, PureWindowsPath

from strict_json import loads as strict_loads

MAX_ENTRY = 128 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024
MAX_FILES = 10000
RESERVED = {"release-metadata.json", "content-hashes.json"}


def safe_name(name: object) -> bool:
    if not isinstance(name, str) or not name or "\\" in name or ":" in name or any(ord(char) < 32 or ord(char) == 127 for char in name):
        return False
    path = PurePosixPath(name)
    reserved = re.compile(r"^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?$", re.I)
    return not path.is_absolute() and not PureWindowsPath(name).drive and ".." not in path.parts and name == str(path) and name not in (".", "") and not any(part.endswith((".", " ")) or reserved.fullmatch(part) for part in path.parts)


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("utf-8")


def _prefix_collision(names: set[str]) -> bool:
    folded = {name.casefold() for name in names}
    return any(str(parent).casefold() in folded for name in names for parent in PurePosixPath(name).parents if str(parent) != ".")


def package(files: dict[str, bytes], revision: str) -> bytes:
    if not isinstance(revision, str) or not re.fullmatch(r"[a-fA-F0-9]{40}", revision):
        raise ValueError("Revision must be a full SHA-1 commit")
    if not isinstance(files, dict) or not files or len(files) > MAX_FILES - len(RESERVED):
        raise ValueError("At least one source file is required")
    if any(not safe_name(name) or name in RESERVED or not isinstance(content, bytes) for name, content in files.items()):
        raise ValueError("Source files include an unsafe name or invalid content")
    if len({name.casefold() for name in files} | {name.casefold() for name in RESERVED}) != len(files) + len(RESERVED):
        raise ValueError("Source paths collide on a case-insensitive filesystem")
    if _prefix_collision(set(files) | RESERVED):
        raise ValueError("Source contains file and directory path collisions")
    if any(len(content) > MAX_ENTRY for content in files.values()) or sum(map(len, files.values())) > MAX_TOTAL:
        raise ValueError("Source files exceed archive size limits")
    payload = dict(files)
    payload["release-metadata.json"] = _canonical({"version": 1, "source_revision": revision.lower()})
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in sorted(payload.items())}
    payload["content-hashes.json"] = _canonical(hashes)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, content in sorted(payload.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, content)
    return output.getvalue()


def verify(data: bytes, expected_digest: str | None = None) -> dict:
    """Check content integrity; trusted provenance requires an externally supplied digest."""
    digest = hashlib.sha256(data).hexdigest()
    if expected_digest is not None and (not isinstance(expected_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", expected_digest) or digest != expected_digest):
        raise ValueError("Artifact digest differs from trusted evidence")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_FILES:
                raise ValueError("Archive contains too many members")
            names = [info.filename for info in infos]
            if len(names) != len(set(names)) or not RESERVED.issubset(names):
                raise ValueError("Archive has duplicate members or missing metadata")
            if len({name.casefold() for name in names}) != len(names):
                raise ValueError("Archive paths collide on a case-insensitive filesystem")
            if _prefix_collision(set(names)):
                raise ValueError("Archive contains file and directory path collisions")
            if any(not safe_name(info.filename) or info.is_dir() or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG) or info.file_size > MAX_ENTRY for info in infos):
                raise ValueError("Archive contains an unsafe member")
            if sum(info.file_size for info in infos) > MAX_TOTAL:
                raise ValueError("Archive exceeds size limit")
            hashes = strict_loads(archive.read("content-hashes.json"))
            if not isinstance(hashes, dict) or set(hashes) != set(names) - {"content-hashes.json"}:
                raise ValueError("Content hash manifest does not match archive members")
            for name, expected in hashes.items():
                if not isinstance(expected, str) or hashlib.sha256(archive.read(name)).hexdigest() != expected:
                    raise ValueError("Archive content hash mismatch")
            metadata = strict_loads(archive.read("release-metadata.json"))
            if not isinstance(metadata, dict) or set(metadata) != {"version", "source_revision"} or type(metadata["version"]) is not int or metadata["version"] != 1 or not isinstance(metadata["source_revision"], str) or not re.fullmatch(r"[a-f0-9]{40}", metadata["source_revision"]):
                raise ValueError("Invalid release metadata")
            return {"source_revision": metadata["source_revision"], "artifact_sha256": digest, "member_count": len(names), "trusted_digest_compared": expected_digest is not None}
    except (zipfile.BadZipFile, KeyError, UnicodeError, json.JSONDecodeError, RuntimeError, NotImplementedError, EOFError, OverflowError, RecursionError, zlib.error) as exc:
        raise ValueError("Invalid release archive") from exc


def extract_verified(data: bytes, expected_digest: str, destination: Path) -> dict:
    """Verify an externally trusted digest before creating a new extraction root.

    The selected output directory must not exist. The caller must protect the
    parent directory from concurrent untrusted writers. A failed extraction may
    leave a partial directory; it must never be treated as verified output.
    """
    report = verify(data, expected_digest)
    if not report["trusted_digest_compared"]:
        raise ValueError("A trusted digest is required before extraction")
    destination = Path(destination)
    try:
        destination.mkdir(mode=0o700, parents=False, exist_ok=False)
        root = destination.resolve(strict=True)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in archive.infolist():
                path = root.joinpath(*PurePosixPath(info.filename).parts)
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                if root not in path.resolve().parents or any(parent.is_symlink() for parent in (path, *path.parents) if parent != root and root in parent.parents):
                    raise ValueError("Extraction path is unsafe")
                with path.open("xb") as stream:
                    stream.write(archive.read(info))
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise ValueError("Artifact extraction failed; discard or inspect the partial output") from exc
    return {**report, "status": "integrity-verified", "deployment_authorized": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify or extract an artifact against a trusted digest")
    parser.add_argument("mode", choices=("verify", "extract"))
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--digest", required=True, help="Digest from independently authenticated evidence")
    parser.add_argument("--output", type=Path, help="New directory for extract only")
    args = parser.parse_args()
    if (args.mode == "extract") != (args.output is not None):
        parser.error("--output is required only for extract")
    try:
        limit = MAX_TOTAL + 16 * 1024 * 1024
        with args.artifact.open("rb") as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError
        if not re.fullmatch(r"[a-f0-9]{64}", args.digest):
            raise ValueError
        result = extract_verified(data, args.digest, args.output) if args.mode == "extract" else {**verify(data, args.digest), "status": "integrity-verified", "deployment_authorized": False}
    except (OSError, ValueError, TypeError):
        parser.exit(1, "Artifact verification or extraction failed; check the trusted digest and output path.\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

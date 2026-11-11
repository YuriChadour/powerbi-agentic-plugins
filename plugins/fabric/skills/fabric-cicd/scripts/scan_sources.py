"""Read-only credential and data-export checks for explicitly selected files."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

DATA_EXTENSIONS = {".parquet", ".csv", ".delta", ".xlsx", ".zip", ".bak", ".db", ".sqlite", ".pbix"}
MAX_FILE_BYTES = 128 * 1024 * 1024
TOKENS = (
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b", re.I),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b", re.I),
    re.compile(r"\beyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_.-]+", re.I),
    re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----", re.I),
    re.compile(r"\bhttps?://[^\s/@:]+:[^\s/@]+@", re.I),
    re.compile(r"[?&](?:sig|token|access_token|api[_-]?key|password|secret)=[^&#\s]+", re.I),
)
ASSIGNMENT = re.compile(r"(?im)(?:^\s*|[,;{]\s*)['\"]?[A-Za-z0-9_.-]*(?:password|pwd|secret|token|api[_-]?key|account[_-]?key|shared[_-]?access[_-]?(?:key|signature)|connection[_-]?string)(?:[_-](?:value|key|secret|token)|[0-9]+)?['\"]?\s*[:=]\s*['\"]?([^\s'\"#,;}]+)")
PLACEHOLDER = re.compile(r"^(?:\$\([A-Za-z0-9_. -]+\)|\$\{[^}]+\}|<[^>]+>)$")
ENV_REFERENCE = re.compile(r"^os\.environ(?:\.get\(|\[)")


def is_lfs_pointer(content: bytes) -> bool:
    return content.partition(b"\n")[0].rstrip(b"\r") == b"version https://git-lfs.github.com/spec/v1"


def contains_secret(value: str) -> bool:
    if any(pattern.search(value) for pattern in TOKENS):
        return True
    # AzureKeyVault@2's filter is a Key Vault object name, not its value.
    value = re.sub(r"(?im)^\s*SecretsFilter\s*:\s*[A-Za-z0-9][A-Za-z0-9-]{0,127}\s*$", "", value)
    return any(not PLACEHOLDER.fullmatch(match) and not ENV_REFERENCE.match(match) for match in ASSIGNMENT.findall(value))


def scan(root: Path, paths: list[str]) -> list[str]:
    """Report indexed findings, never file names or values from untrusted input."""
    root = root.resolve(strict=True)
    findings = []
    if not paths:
        return ["No source files selected"]
    for index, name in enumerate(paths):
        label = f"selected file {index + 1}"
        candidate = Path(name)
        if candidate.is_absolute() or ".." in candidate.parts:
            findings.append(f"{label} is not repository-relative")
            continue
        try:
            resolved = (root / candidate).resolve(strict=True)
            if root not in resolved.parents or not resolved.is_file():
                findings.append(f"{label} is not an in-repository file")
            elif resolved.suffix.lower() in DATA_EXTENSIONS:
                findings.append(f"{label} is an excluded data or archive file")
            elif resolved.stat().st_size > MAX_FILE_BYTES:
                findings.append(f"{label} exceeds the source scan size limit")
            else:
                raw = resolved.read_bytes()
                if is_lfs_pointer(raw):
                    findings.append(f"{label} is a Git LFS pointer rather than source content")
                elif b"\0" in raw:
                    findings.append(f"{label} is binary content")
                else:
                    try:
                        decoded = raw.decode("utf-8-sig")
                    except UnicodeDecodeError:
                        findings.append(f"{label} is not UTF-8 text")
                    else:
                        if contains_secret(decoded):
                            findings.append(f"{label} contains credential-like content")
        except (OSError, RuntimeError):
            findings.append(f"{label} cannot be safely read")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Check explicit source files without printing contents")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("paths", nargs="+")
    args = parser.parse_args()
    try:
        findings = scan(args.root, args.paths)
    except OSError:
        parser.exit(2, "Cannot read source root.\n")
    for finding in findings:
        print(finding)
    if findings:
        return 1
    print("Selected source checks passed; additional source and dependency validation is still required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

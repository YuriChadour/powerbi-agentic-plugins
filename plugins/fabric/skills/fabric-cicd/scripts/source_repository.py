"""Compare an explicitly selected local Git remote with the managed provider."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.dont_write_bytecode = True
from validate_managed_items import validate as validate_managed
from validate_target_contract import validate as validate_target


def _identity(url: str) -> tuple[str, tuple[str, ...]] | None:
    if url.startswith("git@github.com:"):
        provider, path = "GitHub", url[len("git@github.com:"):]
    elif url.startswith("git@ssh.dev.azure.com:v3/"):
        provider, path = "AzureDevOps", url[len("git@ssh.dev.azure.com:v3/"):]
    else:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.username is not None or parsed.password is not None or parsed.port not in (None, 443) or parsed.query or parsed.fragment or "%2f" in parsed.path.casefold() or "%5c" in parsed.path.casefold():
            return None
        host = (parsed.hostname or "").casefold()
        path = unquote(parsed.path).strip("/")
        if host == "github.com":
            provider = "GitHub"
        elif host == "dev.azure.com":
            provider = "AzureDevOps"
            parts = path.split("/")
            if len(parts) != 4 or parts[2] != "_git":
                return None
            path = "/".join((parts[0], parts[1], parts[3]))
        else:
            return None
    if path.endswith(".git"):
        path = path[:-4]
    parts = tuple(path.split("/"))
    if len(parts) != (2 if provider == "GitHub" else 3) or any(not part or part in (".", "..") or any(ord(char) < 32 or ord(char) == 127 for char in part) for part in parts):
        return None
    return provider, tuple(part.casefold() for part in parts)


def inspect(repo: Path, contract: object, managed: object, remote: object) -> dict:
    if validate_target(contract) or validate_managed(managed):
        return {"status": "unknown", "reason": "Source or managed contract is invalid"}
    if not isinstance(remote, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", remote):
        return {"status": "unknown", "reason": "An explicit valid Git remote name is required"}
    expected = managed["dev_git"]["repository"]
    expected_parts = (expected["owner"], expected["repository"]) if expected["provider"] == "GitHub" else (expected["organization"], expected["project"], expected["repository"])
    try:
        result = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), "remote", "get-url", "--", remote], capture_output=True, text=True, timeout=30, check=False)
        if result.returncode or len(result.stdout) > 4096 or len(result.stdout.splitlines()) != 1:
            raise ValueError
        observed = _identity(result.stdout.strip())
        if observed is None:
            return {"status": "unknown", "reason": "Remote provider or URL could not be safely resolved"}
        if observed != (expected["provider"], tuple(part.casefold() for part in expected_parts)):
            return {"status": "mismatch", "reason": "Remote differs from the managed Git provider or repository"}
        selected = contract["source"]["repository"]
        accepted = {expected["repository"].casefold(), "/".join(expected_parts).casefold()}
        if selected.casefold() not in accepted:
            return {"status": "unknown", "reason": "Target repository selector could not be matched to the managed repository"}
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        return {"status": "unknown", "reason": "Local Git remote could not be inspected"}
    return {"status": "matched-unverified", "live_git_integration_verified": False, "release_authorized": False}

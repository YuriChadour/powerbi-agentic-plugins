"""Validate a deliberately narrow, non-executable requirements lock format."""
from __future__ import annotations

import re

PIN = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9.!+_-]*)\Z")
HASH = re.compile(r"--hash=sha256:([a-f0-9]{64})\Z")


def inspect(data: bytes) -> dict:
    """Accept plain exact pins, or exact pins each followed by SHA-256 hashes.

    No markers, URLs, index options, editable installs or requirements includes
    are accepted. Hash coverage says nothing about platform compatibility or
    whether all transitive dependencies were actually resolved.
    """
    try:
        lines = data.decode("utf-8-sig").splitlines()
        entries = []
        pending = None
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                if pending is not None:
                    raise ValueError
                continue
            continued = stripped.endswith("\\")
            part = stripped[:-1].rstrip() if continued else stripped
            match = PIN.fullmatch(part)
            hashed = HASH.fullmatch(part)
            if match:
                if pending is not None:
                    raise ValueError
                pending = {"name": re.sub(r"[-_.]+", "-", match.group(1)).casefold(), "hashes": set()}
            elif hashed and pending is not None:
                if hashed.group(1) in pending["hashes"]:
                    raise ValueError
                pending["hashes"].add(hashed.group(1))
            else:
                raise ValueError
            if not continued:
                entries.append(pending)
                pending = None
        if pending is not None or not entries or len({entry["name"] for entry in entries}) != len(entries):
            raise ValueError
        if any(entry["hashes"] for entry in entries) and not all(entry["hashes"] for entry in entries):
            raise ValueError
        return {"pin_count": len(entries), "all_hashed": all(bool(entry["hashes"]) for entry in entries)}
    except (AttributeError, UnicodeError, ValueError, TypeError):
        raise ValueError("Dependency lock must contain distinct exact pins, optionally all with SHA-256 hashes") from None

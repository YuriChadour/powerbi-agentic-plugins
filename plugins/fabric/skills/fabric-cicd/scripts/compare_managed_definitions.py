"""Compare caller-normalized definition digests; never changes target state.

The caller must authenticate the artifact, inventory, and definition reads and
must use the same normalization for expected and observed definitions. This
helper does not prove dependencies, provenance, or live deployment success.
"""
from __future__ import annotations

import re
import sys

sys.dont_write_bytecode = True
from release_artifact import safe_name
from scan_sources import contains_secret


def compare(expected: object, observed: object, owned: object) -> dict:
    if not isinstance(expected, dict) or not isinstance(observed, dict) or not isinstance(owned, list):
        raise ValueError("Definition inventory is invalid")
    def valid_name(name: object) -> bool:
        return safe_name(name) and not contains_secret(name)
    if any(not valid_name(name) for name in owned) or len(set(owned)) != len(owned):
        raise ValueError("Managed ownership inventory is invalid")
    ownership = set(owned)
    for definitions in (expected, observed):
        if any(not valid_name(name) or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest) for name, digest in definitions.items()):
            raise ValueError("Definition names or digests are invalid")
        if len({name.casefold() for name in definitions}) != len(definitions):
            raise ValueError("Definition names collide")
    if len({name.casefold() for name in owned}) != len(owned) or not set(expected).issubset(ownership):
        raise ValueError("Expected definitions must belong to the managed inventory")
    if len({name.casefold() for name in ownership | set(observed)}) != len(ownership | set(observed)):
        raise ValueError("Observed and managed item names collide")
    missing = sorted(set(expected) - set(observed))
    changed = sorted(name for name in expected.keys() & observed.keys() if expected[name] != observed[name])
    residual = sorted((ownership & set(observed)) - set(expected))
    unchanged = sorted(name for name in expected.keys() & observed.keys() if expected[name] == observed[name])
    return {"status": "differences" if missing or changed or residual else "matched-unverified", "missing": missing, "changed": changed, "residual_managed": residual, "matched": unchanged, "unmanaged_count": len(set(observed) - ownership), "deletions_authorized": False}

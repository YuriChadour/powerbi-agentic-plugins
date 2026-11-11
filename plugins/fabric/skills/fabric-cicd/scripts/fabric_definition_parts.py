"""Compare a supplied Fabric getDefinition response with explicit expected parts.

The caller must authenticate the response and obtain expected target-rendered
bytes from the trusted artifact. This function performs no network access,
normalization, deployment, workload execution or authorization.
"""
from __future__ import annotations

import base64
import binascii
import hashlib

from release_artifact import MAX_ENTRY, MAX_FILES, MAX_TOTAL, safe_name


def valid_expected(expected: object) -> bool:
    return (isinstance(expected, dict) and bool(expected) and len(expected) <= MAX_FILES
            and all(safe_name(path) and isinstance(value, bytes) and len(value) <= MAX_ENTRY for path, value in expected.items())
            and sum(map(len, expected.values())) <= MAX_TOTAL
            and len({path.casefold() for path in expected}) == len(expected))


def compare(response: object, expected: object) -> dict:
    try:
        if not isinstance(response, dict) or not isinstance(response.get("definition"), dict):
            raise ValueError
        parts = response["definition"].get("parts")
        if not isinstance(parts, list) or not parts or len(parts) > MAX_FILES or not valid_expected(expected):
            raise ValueError
        actual, seen = {}, set()
        total = 0
        for part in parts:
            if not isinstance(part, dict) or part.get("payloadType") != "InlineBase64" or not safe_name(part.get("path")) or not isinstance(part.get("payload"), str):
                raise ValueError
            name, payload = part["path"], part["payload"]
            if len(payload) > ((MAX_ENTRY + 2) // 3) * 4 or name.casefold() in seen:
                raise ValueError
            seen.add(name.casefold())
            if len(payload) % 4 == 1:
                raise ValueError
            content = base64.b64decode(payload + "=" * (-len(payload) % 4), validate=True)
            if base64.b64encode(content).decode("ascii").rstrip("=") != payload.rstrip("="):
                raise ValueError
            total += len(content)
            if len(content) > MAX_ENTRY or total > MAX_TOTAL:
                raise ValueError
            actual[name] = hashlib.sha256(content).digest()
        expected_hashes = {name: hashlib.sha256(value).digest() for name, value in expected.items()}
        if set(actual) != set(expected_hashes):
            return {"status": "mismatch", "reason": "Definition part names differ", "deployment_authorized": False}
        if actual != expected_hashes:
            return {"status": "mismatch", "reason": "Definition part content differs", "deployment_authorized": False}
        return {"status": "matched-unverified", "part_count": len(actual), "response_authenticated": False, "deployment_authorized": False}
    except (ValueError, TypeError, AttributeError, binascii.Error, RecursionError):
        return {"status": "unknown", "reason": "Definition parts could not be compared safely", "deployment_authorized": False}

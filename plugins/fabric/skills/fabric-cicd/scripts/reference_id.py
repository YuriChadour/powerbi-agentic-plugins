"""Parse an explicit UUID reference, allowing one percent-encoded layer."""
import re
from urllib.parse import unquote_to_bytes
from uuid import UUID


def parse(value: object) -> UUID:
    if not isinstance(value, str):
        raise ValueError("Reference is not a string")
    if "%" in value:
        if re.search(r"%(?![0-9a-fA-F]{2})", value):
            raise ValueError("Reference has invalid encoding")
        value = unquote_to_bytes(value).decode("ascii")
        if "%" in value:
            raise ValueError("Repeated encoding is ambiguous")
    identifier = UUID(value)
    if not identifier.int:
        raise ValueError("Zero UUID is not a target reference")
    return identifier

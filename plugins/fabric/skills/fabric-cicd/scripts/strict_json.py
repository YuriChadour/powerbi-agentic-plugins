"""Reject ambiguous duplicate JSON object keys in security-sensitive inputs."""
import json


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        result[key] = value
    return result


def _invalid_constant(_value):
    raise ValueError("Non-finite JSON number")


def loads(value):
    return json.loads(value, object_pairs_hook=_unique, parse_constant=_invalid_constant)

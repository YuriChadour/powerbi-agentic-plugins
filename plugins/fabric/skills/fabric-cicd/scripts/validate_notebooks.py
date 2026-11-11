"""Inspect Git-integrated notebook Python cells without executing code."""
from __future__ import annotations

import ast
import re

CELL = re.compile(r"^\s*# CELL \*+\s*$")
RUN = re.compile(r'^%run\s+"[^"\r\n]+"\s*$')


def validate_source(source: str) -> dict:
    """Return structured, value-free diagnostics and explicitly unverified cells."""
    if not isinstance(source, str):
        return {"errors": ["Notebook source must be text"], "unverified_cells": []}
    cells: list[tuple[int, list[str]]] = []
    current: list[str] = []
    start = 1
    for line_number, line in enumerate(source.splitlines(), 1):
        if CELL.fullmatch(line):
            if current:
                cells.append((start, current))
            current, start = [], line_number + 1
        else:
            current.append(line)
    if current:
        cells.append((start, current))
    errors: list[str] = []
    unverified: list[dict] = []
    for start, lines in cells:
        meaningful = [(i, line.strip()) for i, line in enumerate(lines) if line.strip() and not line.lstrip().startswith("#")]
        if not meaningful:
            continue
        first_index, first = meaningful[0]
        if first.startswith("%%"):
            # Non-Python cells cannot be certified by the Python parser.
            unverified.append({"line": start + first_index, "reason": "Non-Python cell requires workload-specific validation"})
            continue
        filtered = []
        for offset, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith("%"):
                if not RUN.fullmatch(stripped):
                    errors.append(f"Line {start + offset}: unsupported or invalid notebook magic")
                filtered.append("# notebook magic")
            elif stripped.startswith("!"):
                errors.append(f"Line {start + offset}: shell escape requires explicit review")
                filtered.append("# shell escape")
            else:
                filtered.append(line)
        try:
            ast.parse("\n".join(filtered), filename="notebook")
        except (SyntaxError, ValueError, RecursionError) as exc:
            line = start + (getattr(exc, "lineno", None) or 1) - 1
            errors.append(f"Line {line}: invalid Python syntax")
    return {"errors": errors, "unverified_cells": unverified}

"""Validate cross-domain release dependency graphs without credentials."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def validate_graph(nodes: object) -> list[str]:
    if not isinstance(nodes, list):
        return ["Release dependencies must be a list"]
    errors, graph, domains = [], {}, {}
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(f"nodes[{index}] must be an object")
            continue
        name, domain, deps = node.get("name"), node.get("domain"), node.get("depends_on", [])
        if set(node) - {"name", "domain", "depends_on"}:
            errors.append(f"nodes[{index}] contains unsupported fields; credentials are not permitted")
        if not isinstance(name, str) or not name.strip() or name in graph:
            errors.append(f"nodes[{index}].name must be nonempty and unique")
            continue
        if domain not in ("fabric", "power-bi"):
            errors.append(f"nodes[{index}].domain must be fabric or power-bi")
        if not isinstance(deps, list) or any(not isinstance(dep, str) or not dep.strip() for dep in deps):
            errors.append(f"nodes[{index}].depends_on must contain names")
            deps = []
        graph[name] = deps
        domains[name] = domain
    for name, deps in graph.items():
        for dep in deps:
            if dep not in graph:
                errors.append("A release references a missing dependency")
            elif domains[name] == "fabric" and domains[dep] == "power-bi":
                errors.append("A Fabric release cannot depend on a Power BI release")
    visited, visiting = set(), set()
    def walk(name):
        if name in visiting:
            return True
        if name in visited:
            return False
        visiting.add(name)
        cyclic = any(walk(dep) for dep in graph[name] if dep in graph)
        visiting.remove(name)
        visited.add(name)
        return cyclic
    if any(walk(name) for name in graph if name not in visited):
        errors.append("Release dependencies contain a cycle")
    return errors


def validate_cross_domain(pbi: object, nodes: object) -> list[str]:
    """Require each explicit Power BI prerequisite to reference a Fabric node."""
    from validate_pbi_mapping import validate as validate_mapping
    errors = validate_mapping(pbi) + validate_graph(nodes)
    if errors:
        return errors
    by_name = {node["name"]: node for node in nodes}
    for mapping in pbi["mappings"]:
        release = by_name.get(mapping["name"])
        if not release or release["domain"] != "power-bi":
            errors.append("A mapping requires a matching Power BI release node")
            continue
        for dep in mapping.get("fabric_prerequisites", []):
            if dep not in by_name or by_name[dep]["domain"] != "fabric":
                errors.append("A mapping references a missing Fabric release")
            elif dep not in release.get("depends_on", []):
                errors.append("A mapping requires an explicit Fabric prerequisite edge in the graph")
    return errors


def main() -> int:
    from strict_json import loads as strict_loads
    parser = argparse.ArgumentParser(description="Validate Power BI and Fabric release dependencies without credentials")
    parser.add_argument("mapping", type=Path, help="Approved Power BI mapping (JSON-formatted YAML)")
    parser.add_argument("graph", type=Path, help="JSON array of release dependency nodes")
    args = parser.parse_args()
    try:
        mapping = strict_loads(args.mapping.read_text(encoding="utf-8-sig"))
        nodes = strict_loads(args.graph.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        parser.exit(2, "Cannot read mapping or release graph as JSON.\n")
    errors = validate_cross_domain(mapping, nodes)
    for error in errors:
        print(error)
    if errors:
        return 1
    print("Release dependency graph is valid; no release was authorized or executed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

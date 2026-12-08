#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check a small knowledge graph against its own schema.

Usage:
    uv run scripts/check_graph.py references/example-graph.json

The input is one JSON file with four keys: "schema", "entities",
"relationships", and optionally "questions". See references/example-graph.json.
The script prints one line per problem and exits with status 1 when it finds
any, so it can run in CI on every build.
"""
import json
import re
import sys
from collections import Counter


def check(graph):
    schema = graph["schema"]
    entities = graph["entities"]
    relationships = graph["relationships"]
    problems = []

    # Entity cards: unique IDs, required fields, ID shape, no hand-copied lists.
    ids = Counter(e.get("id") for e in entities)
    for entity_id, count in ids.items():
        if count > 1:
            problems.append(f"duplicate entity id: {entity_id}")
    by_id = {e["id"]: e for e in entities if "id" in e}
    for e in entities:
        label = e.get("id", "<missing id>")
        type_rules = schema["entity_types"].get(e.get("type"))
        if type_rules is None:
            problems.append(f"{label}: unknown type {e.get('type')!r}")
            continue
        for field in type_rules.get("required", []):
            if field not in e:
                problems.append(f"{label}: missing required field {field!r}")
        for field in type_rules.get("derived_only", []):
            if field in e:
                problems.append(
                    f"{label}: {field!r} must be generated from edges, not stored"
                )
        prefix = label.split(":", 1)[0]
        pattern = schema.get("id_patterns", {}).get(prefix)
        if pattern and not re.fullmatch(pattern, label):
            problems.append(f"{label}: does not match the {prefix} ID pattern")

    # Relationship cards: endpoints exist, types allowed, provenance present.
    for r in relationships:
        label = f"{r.get('subject')} --{r.get('predicate')}--> {r.get('object')}"
        rule = schema["relationships"].get(r.get("predicate"))
        if rule is None:
            problems.append(f"{label}: unknown predicate")
            continue
        for end in ("subject", "object"):
            if r.get(end) not in by_id:
                problems.append(f"{label}: {end} is not an entity in the graph")
        subject_type = by_id.get(r.get("subject"), {}).get("type")
        object_type = by_id.get(r.get("object"), {}).get("type")
        if subject_type and subject_type not in rule["subject"]:
            problems.append(f"{label}: subject type {subject_type!r} not allowed")
        if object_type and object_type not in rule["object"]:
            problems.append(f"{label}: object type {object_type!r} not allowed")
        for field in schema.get("edge_required", []) + rule.get("required", []):
            if not r.get(field):
                problems.append(f"{label}: missing {field!r}")
        span = r.get("time_range")
        if span and span.get("start") and span.get("end") and span["start"] > span["end"]:
            problems.append(f"{label}: time_range starts after it ends")

    # Competency questions kept as tests: each names a predicate and the
    # object IDs that must be reachable from a subject.
    for q in graph.get("questions", []):
        found = {
            r["object"]
            for r in relationships
            if r["subject"] == q["subject"] and r["predicate"] == q["predicate"]
        }
        missing = set(q["expect"]) - found
        if missing:
            problems.append(f"question failed: {q['text']} (missing {sorted(missing)})")
    return problems


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: uv run scripts/check_graph.py graph.json")
    with open(sys.argv[1]) as handle:
        found = check(json.load(handle))
    for line in found:
        print(line)
    print(f"{len(found)} problem(s)")
    sys.exit(1 if found else 0)

#!/usr/bin/env python3
"""Validate CAS Asset DNA 2.0 using its bundled, self-contained schema.

Only the JSON Schema keywords used in this contract are supported; unsupported
keywords fail closed. No dependency or remote schema retrieval is required.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "assets/schemas/asset-dna.schema.json"
KINDS = ("character", "creature", "equipment", "vehicle", "environment", "prop", "vfx", "sprite")
DESIGN_STATES = {"design-locked", "production-test", "production-approved"}
KEYWORDS = {"$schema", "title", "$defs", "$ref", "type", "properties", "required",
            "additionalProperties", "const", "enum", "pattern", "minLength",
            "items", "minItems", "maxItems", "minimum", "maximum", "oneOf"}


def schema_errors(value, schema, root, path="$"):
    unsupported = set(schema) - KEYWORDS
    if unsupported:
        raise ValueError(f"Unsupported schema keywords: {sorted(unsupported)}")
    if "$ref" in schema:
        ref = schema["$ref"]
        if not ref.startswith("#/$defs/") or ref.count("/") != 2:
            raise ValueError(f"Unsupported schema reference: {ref}")
        return schema_errors(value, root["$defs"][ref.split("/")[-1]], root, path)
    types = {"object": lambda v: isinstance(v, dict),
             "array": lambda v: isinstance(v, list),
             "string": lambda v: isinstance(v, str),
             "boolean": lambda v: type(v) is bool,
             "number": lambda v: type(v) is int or (type(v) is float and math.isfinite(v))}
    if "type" in schema and not types[schema["type"]](value):
        return [f"{path}: expected {schema['type']}"]
    errors = []
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: expected one of {schema['enum']}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path}: string is too short")
        pattern = schema.get("pattern")
        if pattern and not (re.fullmatch(pattern, value) if pattern.startswith("^") else re.search(pattern, value)):
            errors.append(f"{path}: invalid format")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}.{key}: required")
        for key, item in value.items():
            if key in properties:
                errors += schema_errors(item, properties[key], root, f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}.{key}: unexpected field")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", math.inf):
            errors.append(f"{path}: invalid item count")
        if "items" in schema:
            for i, item in enumerate(value):
                errors += schema_errors(item, schema["items"], root, f"{path}[{i}]")
    if type(value) in (int, float):
        if value < schema.get("minimum", -math.inf) or value > schema.get("maximum", math.inf):
            errors.append(f"{path}: out of range")
    if "oneOf" in schema:
        branches = [schema_errors(value, branch, root, path) for branch in schema["oneOf"]]
        if sum(not branch for branch in branches) != 1:
            # Prefer the relevant domain's detailed errors over unrelated kind mismatches.
            kind = value.get("kind") if isinstance(value, dict) else None
            matching = [result for branch, result in zip(schema["oneOf"], branches)
                        if branch.get("properties", {}).get("kind", {}).get("const") == kind]
            errors += matching[0] if matching and matching[0] else [f"{path}: must match exactly one domain"]
    return errors


def approval_digest(data):
    """Bind final approval to the complete spec, excluding its receipt."""
    payload = {k: v for k, v in data.items() if k != "approval"}
    # Archival preserves the historical final receipt; it never reopens production.
    if payload.get("status")=="archived":
        payload["status"]="production-approved"
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def validate(data, ready=False, final=False):
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = schema_errors(data, schema, schema)
    if errors:
        return errors
    approval = data["approval"]
    status = data["status"]
    if approval["productionLock"] and not approval["designLock"]:
        errors.append("production lock requires design lock")
    if status in DESIGN_STATES or ready or final or approval["designLock"]:
        if status not in DESIGN_STATES and status != "archived":
            errors.append("asset status is not design locked")
        if not approval["designLock"]:
            errors.append("approval.designLock must be true")
        for name, state in data["locks"].items():
            if state != "locked":
                errors.append(f"locks.{name} must be locked")
        if "physicalProperties" in data and data["locks"].get("physicalProperties") != "locked":
            errors.append("physicalProperties must be locked when present")
    if status == "production-approved" or final or approval["productionLock"]:
        if status not in ("production-approved", "archived") or not approval["productionLock"]:
            errors.append("final approval requires production-approved status and productionLock")
        receipt = approval.get("receipt", {})
        if receipt.get("sha256") != approval_digest(data):
            errors.append("production approval receipt missing or does not match spec content")
    if (ready or final) and status == "archived":
        errors.append("archived asset cannot enter production")
    for index, ref in enumerate(data["references"]):
        if ("assetId" in ref) != ("version" in ref) or (ref["role"] in ("master", "spec") and "assetId" not in ref):
            errors.append(f"references[{index}]: master/spec needs exact assetId and version; provide them together")
    return errors


def compare_variant(master, variant):
    errors = validate(master, ready=True) + validate(variant, ready=True)
    if errors:
        return errors
    for name in ("assetId", "kind", "version"):
        if master[name] != variant[name]:
            errors.append(f"{name}: variant must reference the exact master identity/version")
    for name, state in master["locks"].items():
        if state == "locked" and (master.get(name) != variant.get(name) or variant["locks"].get(name) != "locked"):
            errors.append(f"{name}: locked master field changed")
    if master.get("physicalProperties") != variant.get("physicalProperties"):
        errors.append("physicalProperties: master physical properties changed")
    if master["references"] != variant["references"]:
        errors.append("references: master provenance changed")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--ready", action="store_true")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--master", type=Path, help="compare variant with a locked master")
    parser.add_argument("--approval-digest", action="store_true", help="print proposed final spec digest; does not approve it")
    args = parser.parse_args()
    try:
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
        if args.approval_digest:
            print(json.dumps({"sha256":approval_digest(data)}))
            return 0
        issues = validate(data, ready=args.ready, final=args.final)
        if args.master:
            issues += compare_variant(json.loads(args.master.read_text(encoding="utf-8")), data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        issues = [str(exc)]
    print(json.dumps({"valid": not issues, "issues": issues}, indent=2))
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())

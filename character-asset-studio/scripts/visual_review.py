#!/usr/bin/env python3
"""Validate a host-authored, image-bound visual inspection; never infer semantics."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from asset_dna import schema_errors
from mask_cutout import file_hash, load_source

SCHEMAS = Path(__file__).resolve().parents[1] / "assets/schemas"
BASE_CHECKS = {"identity", "geometry", "requested-change", "style", "physics"}
STATUSES = {"pass", "defect", "uncertain"}


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))


def validate_schema(data, name):
    schema = read_json(SCHEMAS / name)
    errors = schema_errors(data, schema, schema)
    if errors:
        raise ValueError("; ".join(errors))


def exact_ids(rows, label):
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate {label} id")
    return set(ids)


def check_box(box, size):
    if len(box) != 4 or not all(type(x) is int for x in box):
        raise ValueError("region must be four integer pixel coordinates")
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= size[0] and 0 <= y0 < y1 <= size[1]):
        raise ValueError("region is empty or outside candidate canvas")


def inspect(contract_path, report_path, master, dna, candidate):
    contract, report = read_json(contract_path), read_json(report_path)
    validate_schema(contract, "visual-contract.schema.json")
    validate_schema(report, "visual-findings.schema.json")
    if contract["masterSha256"] != file_hash(master) or contract["dnaSha256"] != file_hash(dna):
        raise ValueError("contract master/DNA hash mismatch")
    if report["contractSha256"] != file_hash(contract_path) or report["candidateSha256"] != file_hash(candidate):
        raise ValueError("stale contract or candidate hash")
    size = load_source(candidate).size
    if any(type(v) is not int for v in report["canvas"]) or report["canvas"] != list(size):
        raise ValueError("candidate canvas mismatch")
    checks = set(contract["checks"])
    if not BASE_CHECKS <= checks or len(checks) != len(contract["checks"]):
        raise ValueError("missing/duplicate baseline checks")
    components = exact_ids(contract["components"], "component")
    if checks & components:
        raise ValueError("component and check IDs must be distinct")
    for component in contract["components"]:
        if type(component["quantity"]) is not int:
            raise ValueError("component quantity must be integer")
        if component["relativeTo"] and (component["relativeTo"] not in components or
                                        component["relativeTo"] == component["id"]):
            raise ValueError("invalid component relationship")
    # Prevent self-consistent but circular placement descriptions.
    parent = {c["id"]: c["relativeTo"] for c in contract["components"]}
    for component in components:
        seen = set()
        node = component
        while node:
            if node in seen:
                raise ValueError("cyclic component relationship")
            seen.add(node)
            node = parent[node]
    rows = report["findings"]
    if exact_ids(rows, "finding") != checks | components:
        raise ValueError("each declared check/component needs exactly one finding")
    visibility = {c["id"]: c["visibility"] for c in contract["components"]}
    quantity = {c["id"]: c["quantity"] for c in contract["components"]}
    blocked = []
    for row in rows:
        if "region" in row:
            check_box(row["region"], size)
        status = row["status"]
        if status == "defect" and "region" not in row:
            raise ValueError("defect requires a localized region")
        if status == "occluded":
            if visibility.get(row["id"]) != "allow-occlusion":
                raise ValueError("occlusion not pre-authorized for this component")
        elif status not in STATUSES:
            raise ValueError("invalid status")
        if "observedQuantity" in row and type(row["observedQuantity"]) is not int:
            raise ValueError("observed quantity must be integer")
        if row["id"] in components and status == "pass" and row.get("observedQuantity") != quantity[row["id"]]:
            raise ValueError("visible component count must match its lock")
        if status in ("defect", "uncertain"):
            blocked.append(row["id"])
    return {"status": "review" if blocked else "inspection-pass",
            "blocked": blocked, "candidateSha256": report["candidateSha256"],
            "contractSha256": report["contractSha256"],
            "findingsSha256": file_hash(report_path),
            "note": "Host-authored observations, not machine-detected semantics or production approval."}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("contract", type=Path)
    p.add_argument("findings", type=Path)
    for name in ("master", "dna", "candidate"):
        p.add_argument("--" + name, required=True, type=Path)
    args = p.parse_args(argv)
    try:
        result = inspect(args.contract, args.findings, args.master, args.dna, args.candidate)
        print(json.dumps(result, indent=2))
        return 1 if result["blocked"] else 0
    except (OSError, ValueError) as e:
        p.exit(2, f"Invalid inspection: {e}\n")


if __name__ == "__main__":
    raise SystemExit(main())

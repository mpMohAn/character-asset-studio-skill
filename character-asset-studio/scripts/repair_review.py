#!/usr/bin/env python3
"""Revalidate a bounded repair and optionally retain a local, labeled evidence bundle."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from asset_qa import inspect as structural_qa
from mask_cutout import file_hash, load_source, load_mask, publish
from repair_patch import verify_patch
from visual_review import inspect, read_json, validate_contract


def review(contract, before_report, after_report, master, dna, before, patch,
           frozen_sha, defect, output, decision="pending", feedback=""):
    spec = validate_contract(contract, master, dna)
    pre = inspect(contract, before_report, master, dna, before, frozen_sha)
    after = patch / "repair.png"
    mask_path = patch / "mask.png"
    receipt_path = patch / "receipt.json"
    post = inspect(contract, after_report, master, dna, after, frozen_sha)
    row = next((r for r in read_json(before_report)["findings"]
                if r["id"] == defect and r["status"] == "defect"), None)
    if row is None:
        raise ValueError("target must be a recorded pre-repair defect")
    receipt = read_json(receipt_path)
    expected = {"sourceSha256": file_hash(before), "sha256": file_hash(after),
                "maskSha256": file_hash(mask_path), "region": row["region"]}
    if any(receipt.get(k) != v for k, v in expected.items()):
        raise ValueError("repair receipt does not match source, mask, region or output")
    binding = receipt.get("inspection") or {}
    if any(binding.get(k) != v for k, v in {**pre, "defectId": defect}.items()):
        raise ValueError("repair receipt is not bound to this inspection")
    base, fixed, mask = load_source(before), load_source(after), load_mask(mask_path)
    bounds = mask.getbbox()
    x0, y0, x1, y1 = row["region"]
    if not bounds or not (x0 <= bounds[0] < bounds[2] <= x1 and y0 <= bounds[1] < bounds[3] <= y1):
        raise ValueError("repair mask exceeds reviewed defect region")
    metrics = verify_patch(base, fixed, mask)
    if not metrics["changedPixels"]:
        raise ValueError("repair made no pixel changes")
    if base.info.get("icc_profile") != fixed.info.get("icc_profile"):
        raise ValueError("repair color profile changed")
    profile = spec["output"]
    qa = structural_qa(after, argparse.Namespace(expected_width=profile["width"],
        expected_height=profile["height"], min_padding=profile["minPadding"],
        background=profile["background"]))
    target = next(r for r in read_json(after_report)["findings"] if r["id"] == defect)
    eligible = post["status"] == "inspection-pass" and qa["status"] == "pass" and target["status"] == "pass"
    if decision not in ("pending", "accepted", "rejected"):
        raise ValueError("unknown feedback decision")
    if decision != "pending" and not feedback.strip():
        raise ValueError("explicit feedback required for acceptance/rejection")
    if decision == "accepted" and not eligible:
        raise ValueError("cannot accept unresolved post-repair semantic or structural QA")
    # Bundle is opt-in, local, immutable-by-workflow and never training by itself.
    evidence = {"master": master, "dna.json": dna, "contract.json": contract,
                "before": before, "before-findings.json": before_report,
                "after.png": after, "after-findings.json": after_report,
                "mask.png": mask_path, "patch-receipt.json": receipt_path}
    def operation(stage):
        hashes = {}
        for name, path in evidence.items():
            if name in ("master", "before"):
                name += path.suffix.lower()
            shutil.copyfile(path, stage / name)
            hashes[name] = file_hash(stage / name)
        return {"schemaVersion": "1.0", "status": "eligible-for-review" if eligible else "review",
                "decision": decision, "feedback": feedback, "defectId": defect,
                "targetStatus": target["status"], "preInspection": pre,
                "postInspection": post, "structuralQA": qa, "pixelMetrics": metrics,
                "files": hashes, "note": "Explicit feedback label; not a model prediction, training run or production approval."}
    return publish(output, operation)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("contract", "before-report", "after-report", "master", "dna", "before", "patch", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--frozen-sha", required=True)
    p.add_argument("--defect", required=True)
    p.add_argument("--decision", choices=("pending", "accepted", "rejected"), default="pending")
    p.add_argument("--feedback", default="")
    a = p.parse_args(argv)
    try:
        result = review(a.contract, a.before_report, a.after_report, a.master, a.dna,
                        a.before, a.patch, a.frozen_sha, a.defect, a.output, a.decision, a.feedback)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] == "eligible-for-review" else 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.exit(2, f"Invalid repair review: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Composite an aligned host repair; prove unchanged RGBA outside the mask."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageChops
from mask_cutout import load_mask, load_source, file_hash, publish
from visual_review import check_box, inspect, read_json


def verify_patch(base, repaired, mask):
    if base.size != repaired.size or mask.size != base.size:
        raise ValueError("exact source, candidate and mask dimensions required")
    outside = mask.point(lambda v: 255 if v == 0 else 0)
    diff = ImageChops.difference(base, repaired)
    # Check all four channels individually: RGBA getbbox can ignore RGB-only changes.
    if any(ImageChops.multiply(channel, outside).getbbox() for channel in diff.split()):
        raise ValueError("outside-mask RGBA changed")
    return {"outsidePixels": outside.histogram()[255], "outsideChangedPixels": 0,
            "changedPixels": sum(ImageChops.lighter(
                ImageChops.lighter(diff.getchannel("R"), diff.getchannel("G")),
                ImageChops.lighter(diff.getchannel("B"), diff.getchannel("A"))).histogram()[1:])}


def repair(source, candidate, mask_path, output, box, max_fraction=0.35, inspection=None):
    if not math.isfinite(max_fraction) or not 0 < max_fraction < 1:
        raise ValueError("max fraction must be between 0 and 1")
    base, edit, mask = load_source(source), load_source(candidate), load_mask(mask_path)
    check_box(box, base.size)
    if edit.size != base.size or mask.size != base.size:
        raise ValueError("exact source, candidate and mask dimensions required")
    if base.info.get("icc_profile") != edit.info.get("icc_profile"):
        raise ValueError("source and candidate ICC profiles differ")
    bounds = mask.getbbox()
    if not bounds:
        raise ValueError("empty repair mask")
    if not (box[0] <= bounds[0] < bounds[2] <= box[2] and box[1] <= bounds[1] < bounds[3] <= box[3]):
        raise ValueError("mask extends outside the reviewed region")
    coverage = sum(mask.histogram()[1:]) / (base.width * base.height)
    if coverage > max_fraction:
        raise ValueError("repair exceeds area budget; split or explicitly widen local region")
    result = Image.composite(edit, base, mask)
    metrics = verify_patch(base, result, mask)
    if not metrics["changedPixels"]:
        raise ValueError("repair made no pixel changes")
    def operation(stage):
        target = stage / "repair.png"
        icc = base.info.get("icc_profile")
        result.save(target, format="PNG", **({"icc_profile": icc} if icc else {}))
        mask.save(stage / "mask.png", format="PNG")
        # Verify on the actual exported PNG, not only the in-memory image.
        verify_patch(base, load_source(target), mask)
        return {"status": "review", "sourceSha256": file_hash(source),
                "candidateSha256": file_hash(candidate), "inputMaskSha256": file_hash(mask_path),
                "maskSha256": file_hash(stage / "mask.png"), "sha256": file_hash(target),
                "region": list(box), "maskCoverage": coverage, **metrics,
                "inspection": inspection, "file": target.name, "note": "Pixel preservation only; rerun semantic and structural QA."}
    return publish(output, operation)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "candidate", "mask", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--box", nargs=4, type=int, metavar=("X0", "Y0", "X1", "Y1"))
    p.add_argument("--max-fraction", type=float, default=0.35)
    for name in ("contract", "findings", "master", "dna"):
        p.add_argument("--" + name, type=Path)
    p.add_argument("--defect")
    p.add_argument("--frozen-sha")
    a = p.parse_args(argv)
    try:
        context = (a.contract, a.findings, a.master, a.dna, a.defect, a.frozen_sha)
        receipt = None
        if any(context):
            if not all(context):
                raise ValueError("all inspection binding arguments are required")
            receipt = inspect(a.contract, a.findings, a.master, a.dna, a.source, a.frozen_sha)
            rows = read_json(a.findings)["findings"]
            finding = next((row for row in rows if row["id"] == a.defect and row["status"] == "defect"), None)
            if finding is None:
                raise ValueError("repair requires a recorded defect")
            if a.box is not None and a.box != finding["region"]:
                raise ValueError("explicit box does not match reviewed defect")
            a.box = finding["region"]
            receipt["defectId"] = a.defect
        if a.box is None:
            raise ValueError("provide a reviewed inspection or an explicit manual box")
        print(json.dumps(repair(a.source, a.candidate, a.mask, a.output, a.box, a.max_fraction, receipt), indent=2))
        return 0
    except (OSError, ValueError) as e:
        p.exit(2, f"Repair rejected: {e}\n")


if __name__ == "__main__":
    raise SystemExit(main())

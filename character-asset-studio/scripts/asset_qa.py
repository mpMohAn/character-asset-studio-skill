#!/usr/bin/env python3
"""Structural and deterministic visual QA for PNG/WebP assets."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageFilter
except ImportError as exc:
    raise SystemExit("Pillow is required: python3 -m pip install Pillow") from exc

from visual_metrics import (matte_report, checkerboard_report, palette_report,
                            matched_report, swatches, preview, repair_matte)


def inspect(path: Path, args: argparse.Namespace) -> dict:
    with Image.open(path) as source:
        if source.width * source.height > 16_777_216:
            raise ValueError("image exceeds 16 megapixel QA budget")
        image = source.convert("RGBA")
        width, height = image.size
        alpha = image.getchannel("A")
        bbox = alpha.getbbox()
        alpha_min, alpha_max = alpha.getextrema()
        if bbox:
            left, top, right, bottom = bbox
            padding = {"left": left, "top": top, "right": width - right, "bottom": height - bottom}
        else:
            padding = {"left": width, "top": height, "right": width, "bottom": height}

        issues: list[str] = []
        if args.expected_width and width != args.expected_width:
            issues.append(f"width {width} != {args.expected_width}")
        if args.expected_height and height != args.expected_height:
            issues.append(f"height {height} != {args.expected_height}")
        background = getattr(args, "background", "transparent")
        if alpha_min == 255 and background == "transparent":
            issues.append("image is fully opaque; transparent background is absent")
        if background == "opaque" and alpha_min < 255:
            issues.append("opaque output contains transparent pixels")
        if bbox is None:
            issues.append("image is fully transparent")
        transparent = background == "transparent" or (background == "either" and alpha_min < 255)
        if transparent and bbox and any(value < args.min_padding for value in padding.values()):
            issues.append(f"visible content is inside the {args.min_padding}px safe margin or clipped")

        edge_alpha = []
        for edge in (
            alpha.crop((0, 0, width, 1)),
            alpha.crop((0, height - 1, width, height)),
            alpha.crop((0, 0, 1, height)),
            alpha.crop((width - 1, 0, width, height)),
        ):
            pixels = edge.get_flattened_data() if hasattr(edge, "get_flattened_data") else edge.getdata()
            edge_alpha.extend(pixels)
        if transparent and max(edge_alpha, default=0) > 0:
            issues.append("visible pixels touch the canvas edge")

        checks = {}
        threshold = getattr(args, "alpha_threshold", 128)
        solid = alpha.point(lambda a: 255 if a >= threshold else 0)
        if transparent:
            faint = alpha.point(lambda a: 255 if 1 <= a <= 23 else 0)
            distant = ImageChops.subtract(faint, solid.filter(ImageFilter.MaxFilter(9))).histogram()[255]
            checks["alpha"] = {"faintPixels":sum(alpha.histogram()[1:24]),
                               "distantFaintPixels":distant,"opaquePixels":alpha.histogram()[255],
                               "strongBounds":solid.getbbox(),"threshold":threshold}
            if not getattr(args, "allow_translucent", False):
                if alpha_max < 255 and alpha_max > 0:
                    issues.append("no fully opaque pixels; check unintended global translucency")
                if distant:
                    issues.append("faint alpha away from silhouette; inspect for background haze")
        grid = getattr(args, "grid", None)
        if grid:
            cols, rows = grid
            if cols > width or rows > height:
                raise ValueError("grid exceeds image dimensions")
            cells, crossings = [], []
            for row in range(rows):
                for col in range(cols):
                    x0,x1 = col*width//cols,(col+1)*width//cols
                    y0,y1 = row*height//rows,(row+1)*height//rows
                    bounds = solid.crop((x0,y0,x1,y1)).getbbox()
                    touches = bool(bounds and (bounds[0]==0 or bounds[1]==0 or
                                              bounds[2]==x1-x0 or bounds[3]==y1-y0))
                    cells.append({"row":row,"column":col,"bounds":bounds,"touchesBoundary":touches})
            for x in [c*width//cols for c in range(1,cols)]:
                if ImageChops.multiply(solid.crop((x-1,0,x,height)),solid.crop((x,0,x+1,height))).getbbox():
                    crossings.append({"axis":"x","position":x})
            for y in [r*height//rows for r in range(1,rows)]:
                if ImageChops.multiply(solid.crop((0,y-1,width,y)),solid.crop((0,y,width,y+1))).getbbox():
                    crossings.append({"axis":"y","position":y})
            baseline_spread = max((cell["bounds"][3] for cell in cells if cell["bounds"]),default=0)-min((cell["bounds"][3] for cell in cells if cell["bounds"]),default=0)
            checks["grid"] = {"columns":cols,"rows":rows,"cells":cells,"crossings":crossings,
                              "evenCells":width%cols==0 and height%rows==0,"baselineSpreadPx":baseline_spread}
            if crossings or any(c["touchesBoundary"] or not c["bounds"] for c in cells) or not checks["grid"]["evenCells"]:
                issues.append("grid has uneven, empty, or boundary-touching cells; do not blindly slice")
            if getattr(args,"max_baseline_jitter",None) is not None and baseline_spread > args.max_baseline_jitter:
                issues.append("grid baseline spread exceeds requested tolerance")
        if transparent and not getattr(args, "skip_matte", False):
            checks["matte"] = matte_report(image)
            if checks["matte"]["review"]:
                issues.append("possible contrasting matte halo; inspect edge preview")
        else:
            checks["matte"] = {"skipped": True, "reason": "opaque or explicit skip"}
        if transparent:
            checks["checkerboard"] = checkerboard_report(image)
            if checks["checkerboard"]["review"]:
                issues.append("possible baked opaque checkerboard background")
        if getattr(args, "reference_palette", None) is not None:
            checks["palette"] = palette_report(image, args.reference_palette,
                getattr(args, "delta_e", 12.0), getattr(args, "palette_outside_share", .10))
            if checks["palette"]["review"]:
                issues.append("palette drift or unavailable opaque palette samples; review")
        if getattr(args, "reference_image", None) is not None:
            checks["matchedReference"] = matched_report(image, args.reference_image,
                getattr(args, "min_iou", .90), getattr(args, "max_mae", .10))
            if checks["matchedReference"]["review"]:
                issues.append("matched-reference difference exceeds threshold or cannot be measured")

        return {
            "file": str(path),
            "format": source.format,
            "mode": source.mode,
            "width": width,
            "height": height,
            "alpha": {"min": alpha_min, "max": alpha_max},
            "visibleBoundingBox": list(bbox) if bbox else None,
            "padding": padding,
            "status": "pass" if not issues else "review",
            "issues": issues,
            "visualChecks": checks,
        }


def candidates(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    return sorted(path for path in target.rglob("*") if path.suffix.lower() in {".png", ".webp"})


def load_palette(path):
    if path.suffix.lower() in {".png", ".webp", ".jpg", ".jpeg"}:
        with Image.open(path) as image:
            colors = [item["rgb"] for item in swatches(image)]
    else:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data if isinstance(data, list) else data.get("swatches", data.get("palette", []))
        colors = []
        for item in items:
            hex_color = item["hex"]
            if not isinstance(hex_color, str) or len(hex_color) != 7 or hex_color[0] != "#":
                raise ValueError("palette colors must use #RRGGBB")
            colors.append([int(hex_color[i:i+2], 16) for i in (1,3,5)])
    if not colors:
        raise ValueError("reference palette has no usable colors")
    return colors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--expected-width", type=int)
    parser.add_argument("--expected-height", type=int)
    parser.add_argument("--min-padding", type=int, default=0)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--background", choices=("transparent","opaque","either"), default="transparent")
    parser.add_argument("--skip-matte", action="store_true", help="skip heuristic for intentional translucent effects")
    parser.add_argument("--allow-translucent", action="store_true", help="allow intentionally translucent assets")
    parser.add_argument("--alpha-threshold", type=int, default=128, help="strong silhouette threshold for diagnostics only")
    parser.add_argument("--grid", help="explicit sheet layout COLSxROWS")
    parser.add_argument("--max-baseline-jitter", type=int, help="optional baseline spread for same-grounded-pose sheets")
    parser.add_argument("--palette-reference", type=Path, help="approved palette JSON or reference image")
    parser.add_argument("--delta-e", type=float, default=12.0)
    parser.add_argument("--palette-outside-share", type=float, default=.10)
    parser.add_argument("--matched-reference", type=Path, help="same pose, camera, lighting and canvas only")
    parser.add_argument("--min-iou", type=float, default=.90)
    parser.add_argument("--max-mae", type=float, default=.10)
    parser.add_argument("--preview", type=Path, help="save four-background preview (single input)")
    parser.add_argument("--repair-matte", type=Path, help="explicitly save a separate corrected PNG (single input)")
    args = parser.parse_args()
    if not 1 <= args.alpha_threshold <= 255:
        parser.error("alpha threshold must be 1..255")
    if args.grid:
        try:
            args.grid = tuple(map(int,args.grid.lower().split("x")))
            if len(args.grid)!=2 or not all(1<=n<=64 for n in args.grid):
                raise ValueError()
        except ValueError:
            parser.error("grid must be COLSxROWS, each 1..64")
    if args.max_baseline_jitter is not None and (not args.grid or args.max_baseline_jitter < 0):
        parser.error("baseline jitter requires a grid and nonnegative tolerance")
    import math
    if not math.isfinite(args.delta_e) or args.delta_e < 0 or any(not 0 <= v <= 1 for v in
            (args.palette_outside_share,args.min_iou,args.max_mae)):
        parser.error("invalid QA thresholds")
    if args.min_padding < 0 or any(v is not None and v <= 0 for v in
            (args.expected_width,args.expected_height)):
        parser.error("dimensions must be positive and padding nonnegative")
    if (args.preview or args.repair_matte) and not args.target.is_file():
        parser.error("preview and repair require a single input file")
    outputs = [p for p in (args.preview,args.repair_matte,args.report) if p]
    inputs = [p for p in (args.target,args.palette_reference,args.matched_reference) if p]
    if len({p.resolve() for p in outputs}) != len(outputs) or any(p.resolve() == i.resolve() for p in outputs for i in inputs):
        parser.error("outputs must be separate from each other and input files")
    if any(p and (p.exists() or p.suffix.lower() != ".png") for p in (args.preview,args.repair_matte)):
        parser.error("preview and repair must be new .png files")
    if args.repair_matte and (args.skip_matte or args.background == "opaque"):
        parser.error("repair requires a transparent matte check")
    try:
        args.reference_palette = load_palette(args.palette_reference) if args.palette_reference else None
        args.reference_image = None
        if args.matched_reference:
            with Image.open(args.matched_reference) as ref:
                args.reference_image = ref.convert("RGBA")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, Image.DecompressionBombError) as exc:
        print(f"Invalid QA reference: {exc}", file=sys.stderr)
        return 2

    files = candidates(args.target)
    if not files:
        print("No PNG or WebP files found", file=sys.stderr)
        return 2
    # Avoid accidentally overwriting any scanned raster with a report.
    if args.report and any(args.report.resolve() == path.resolve() for path in files):
        parser.error("report must not overwrite an input file")
    results = []
    for path in files:
        try:
            item = inspect(path, args)
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            item = {"file":str(path),"status":"review","issues":[f"cannot read image: {exc}"]}
        results.append(item)
    try:
        if args.preview or args.repair_matte:
            with Image.open(args.target) as source:
                if args.preview:
                    preview(source,args.preview)
                if args.repair_matte:
                    corrected, count = repair_matte(source)
                    corrected.save(args.repair_matte,format="PNG")
                    results[0]["matteRepair"] = {"output":str(args.repair_matte),
                        "changedPixels":count,"requiresReview":True,
                        "outputQA":inspect(args.repair_matte,args)}
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        print(f"Unable to create QA output: {exc}", file=sys.stderr)
        return 2
    report = {
        "summary": {
            "files": len(results),
            "passed": sum(item["status"] == "pass" for item in results),
            "review": sum(item["status"] == "review" for item in results),
        },
        "results": results,
    }
    output = json.dumps(report, indent=2)
    if args.report:
        args.report.write_text(output + "\n", encoding="utf-8")
    print(output)
    return 1 if report["summary"]["review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

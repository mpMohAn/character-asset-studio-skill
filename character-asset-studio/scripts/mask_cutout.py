#!/usr/bin/env python3
"""Deterministic manual-mask cutout; only Pillow and the Python standard library."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from PIL import Image

def file_hash(path):
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()


def publish(output,operation):
    """Run into a fresh staging directory; publish image and provenance together."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"refusing to overwrite {output}")
    output.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".cas-local-",dir=output.parent.resolve()))
    try:
        report=operation(stage)
        (stage/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        if output.exists() or output.is_symlink():
            raise FileExistsError(f"refusing to overwrite {output}")
        stage.rename(output)
        return report
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def apply_mask(image,mask):
    """Preserve source RGB and multiply any original alpha by the mask."""
    from PIL import ImageChops
    image=image.convert("RGBA")
    mask=mask.convert("L")
    if image.size!=mask.size:
        raise ValueError("mask must match exact source dimensions")
    image.putalpha(ImageChops.multiply(image.getchannel("A"),mask))
    return image


def load_mask(path):
    with Image.open(path) as source:
        if getattr(source, "n_frames", 1) != 1:
            raise ValueError("multi-frame input is unsupported; extract and review individual frames")
        if source.width*source.height>16_777_216:
            raise ValueError("mask exceeds 16 megapixels")
        if source.mode!="L":
            raise ValueError("manual mask must be an 8-bit grayscale (L) image")
        return source.copy()


def load_source(path):
    with Image.open(path) as source:
        if getattr(source, "n_frames", 1) != 1:
            raise ValueError("multi-frame input is unsupported; extract and review individual frames")
        if source.width*source.height>16_777_216:
            raise ValueError("source exceeds 16 megapixels")
        return source.convert("RGBA")


def save_cutout(source, output, mask, result, *, mask_path=None,
                method="manual-mask", model=None, refined=False):
    def operation(stage):
        target=stage/"cutout.png"
        result.save(target,format="PNG")
        mask.save(stage/"mask.png",format="PNG")
        return {"adapter":method,"model":model,"sourceSha256":file_hash(source),
                "maskSha256":file_hash(stage/"mask.png"),
                "inputMaskSha256":file_hash(mask_path) if mask_path else None,
                "refinedForeground":refined,"file":target.name,
                "sha256":file_hash(target),"status":"review"}
    return publish(output,operation)


def cutout(source, output, mask_path):
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"refusing to overwrite {output}")
    mask=load_mask(mask_path)
    result=apply_mask(load_source(source),mask)
    return save_cutout(source,output,mask,result,mask_path=mask_path)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--mask",required=True,type=Path)
    args=parser.parse_args(argv)
    try:
        print(json.dumps(cutout(args.source,args.output,args.mask),indent=2,allow_nan=False))
        return 0
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        print(f"Manual cutout failed: {exc}",file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())

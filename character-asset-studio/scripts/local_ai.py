#!/usr/bin/env python3
"""Opt-in local model adapters. No package installs, paid APIs or weight downloads."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image

PERMISSIVE = {"MIT","Apache-2.0","BSD-2-Clause","BSD-3-Clause","ISC","CC0-1.0"}
ADAPTERS = ("mflux-schnell","birefnet-onnx","openclip")
# Only independently reviewed exact artifacts may enter this catalogue.
# Empty deliberately: no upstream weight artifact was acquired and verified yet.
TRUSTED_MODELS = ()


def installed(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError,ValueError):
        return False


def apple_silicon():
    return platform.system()=="Darwin" and platform.machine()=="arm64"


def doctor():
    return {"platform":platform.system(),"architecture":platform.machine(),
            "appleSilicon":apple_silicon(),"defaultPath":"host generation + Pillow QA",
            "adapters":{
                "mflux-schnell":{"runtimeDetected":apple_silicon() and bool(shutil.which("mflux-generate"))},
                "birefnet-onnx":{"runtimeDetected":installed("onnxruntime") and installed("numpy") and installed("PIL")},
                "openclip":{"runtimeDetected":all(installed(n) for n in ("open_clip","torch","safetensors","PIL"))},
                "pymatting":{"runtimeDetected":all(installed(n) for n in ("pymatting","numpy","PIL"))}},
            "trustedModelCount":len(TRUSTED_MODELS),
            "note":"Experimental adapters; runtime detection is not model availability, compatibility or measured performance. No installs or downloads attempted."}


def file_hash(path):
    digest=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(path):
    """Hash a local file, or a directory's sorted path/content digests."""
    if any(p.is_symlink() for p in (path.absolute(), *path.absolute().parents)):
        raise ValueError("model path must not be a symlink")
    if path.is_file():
        return file_hash(path)
    if not path.is_dir():
        raise ValueError("model path does not exist")
    files=[]
    for child in path.rglob("*"):
        if child.is_symlink():
            raise ValueError("model directory must contain no symlinks; materialize actual files")
        if child.is_file():
            files.append(child)
        elif not child.is_dir():
            raise ValueError("model directory contains a special file")
    if not files:
        raise ValueError("model directory is empty")
    digest=hashlib.sha256()
    for child in sorted(files,key=lambda p:p.relative_to(path).as_posix()):
        entry=[child.relative_to(path).as_posix(),file_hash(child)]
        digest.update((json.dumps(entry,ensure_ascii=True,separators=(",",":"))+"\n").encode())
    return digest.hexdigest()


def receipt(path,adapter):
    data=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data,dict) or data.get("schemaVersion")!="1.0.0" or data.get("adapter")!=adapter:
        raise ValueError("model receipt schema or adapter mismatch")
    if data.get("licenseReviewed") is not True or data.get("license") not in PERMISSIVE:
        raise ValueError("reviewed permissive weight license required (code license is insufficient)")
    for field in ("modelId","revision","path","licenseUrl","sourceUrl"):
        if not isinstance(data.get(field),str) or not data[field].strip():
            raise ValueError(f"missing model receipt field {field}")
    if not all(data[k].startswith("https://") for k in ("licenseUrl","sourceUrl")):
        raise ValueError("model receipt must include HTTPS source and license references")
    sha=data.get("sha256")
    if not isinstance(sha,str) or not re.fullmatch("[a-f0-9]{64}",sha):
        raise ValueError("model receipt needs SHA-256 fingerprint")
    fields = ("adapter","modelId","revision","license","licenseUrl","sourceUrl","sha256",
              "architecture","quantizationBits","selfContained")
    if not any(all(data.get(k)==entry.get(k) for k in fields) for entry in TRUSTED_MODELS):
        raise ValueError("unverified model artifact: not in CAS trusted catalogue")
    model=Path(data["path"]).expanduser()
    if not model.is_absolute():
        model=path.parent/model
    if adapter=="mflux-schnell":
        if not model.is_dir() or data["modelId"]!="black-forest-labs/FLUX.1-schnell" or data.get("quantizationBits")!=4 or data["license"]!="Apache-2.0":
            raise ValueError("M1 adapter requires declared 4-bit local FLUX.1-schnell directory")
    elif adapter=="birefnet-onnx":
        if not model.is_file() or model.suffix.lower()!=".onnx" or data.get("architecture")!="birefnet-general-lite-1024-logits" or data.get("selfContained") is not True:
            raise ValueError("expected declared self-contained BiRefNet General Lite 1024 logits ONNX file")
    elif adapter=="openclip":
        if not model.is_file() or model.suffix.lower()!=".safetensors" or data.get("architecture") not in ("ViT-B-32","ViT-B-16"):
            raise ValueError("expected local OpenCLIP ViT-B checkpoint in safetensors format")
    if fingerprint(model)!=sha:
        raise ValueError("model fingerprint mismatch")
    return data,model.resolve()


def offline_env():
    allowed = ("PATH","HOME","USERPROFILE","TMPDIR","TMP","TEMP","SYSTEMROOT",
               "LANG","LC_ALL","LC_CTYPE")
    env={name:os.environ[name] for name in allowed if name in os.environ}
    env.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_DATASETS_OFFLINE="1",
               HF_HUB_DISABLE_TELEMETRY="1",DO_NOT_TRACK="1")
    # Avoid passing common cloud credentials to the explicitly local subprocess.
    for name in ("HF_TOKEN","HUGGING_FACE_HUB_TOKEN","HUGGINGFACE_HUB_TOKEN","OPENAI_API_KEY",
                 "ANTHROPIC_API_KEY","WITHOUTBG_API_KEY","ATLASCLOUD_API_KEY"):
        env.pop(name,None)
    return env


def generation_command(executable,help_text,model,prompt,width,height,seed,steps,target):
    for label,value,low,high in (("width",width,256,1024),("height",height,256,1024),
                                  ("seed",seed,0,2**32-1),("steps",steps,1,4)):
        if type(value) is not int or not low<=value<=high:
            raise ValueError(f"{label} out of supported M1 preset range")
    if width%64 or height%64 or width*height>1024**2:
        raise ValueError("dimensions must be multiples of 64 up to 1024x1024")
    if not isinstance(prompt,str) or not prompt.strip():
        raise ValueError("prompt required")
    flags=("--model","--base-model","--prompt","--width","--height","--seed","--steps","--output","--low-ram")
    if not all(re.search(r"(?<![\w-])"+re.escape(flag)+r"(?![\w-])",help_text) for flag in flags):
        raise ValueError("unsupported MFlux CLI; required local-path / low-RAM flags not found")
    return [executable,"--model",str(model),"--base-model","schnell",f"--prompt={prompt}",
            "--width",str(width),"--height",str(height),"--seed",str(seed),
            "--steps",str(steps),"--output",str(target),"--low-ram"]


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


def generate(args):
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    if not apple_silicon():
        raise ValueError("MFlux adapter is restricted to Apple Silicon; use normal host generation here")
    executable=shutil.which("mflux-generate")
    if not executable:
        raise ValueError("mflux-generate unavailable; install separately or use host generation")
    data,model=receipt(args.receipt,"mflux-schnell")
    help_run=subprocess.run([executable,"--help"],capture_output=True,text=True,timeout=30,env=offline_env())
    if help_run.returncode:
        raise ValueError("MFlux CLI help probe failed")
    def operation(stage):
        target=stage/"generation.png"
        command=generation_command(executable,help_run.stdout+help_run.stderr,model,args.prompt,
                                   args.width,args.height,args.seed,args.steps,target)
        proc=subprocess.run(command,cwd=stage,env=offline_env(),capture_output=True,text=True,timeout=args.timeout)
        if proc.returncode:
            raise ValueError(f"MFlux exited {proc.returncode}: {proc.stderr[-1000:]}")
        from PIL import Image
        with Image.open(target) as image:
            if image.format!="PNG" or image.size!=(args.width,args.height):
                raise ValueError("MFlux output format/dimensions differ from request")
            image.load()
        # Do not distribute arbitrary backend sidecar files.
        for p in stage.iterdir():
            if p!=target:
                if p.is_dir() and not p.is_symlink(): shutil.rmtree(p)
                else: p.unlink()
        return {"adapter":"mflux-schnell","model":{k:v for k,v in data.items() if k!="path"},"seed":args.seed,"steps":args.steps,
                "prompt":args.prompt,"width":args.width,"height":args.height,
                "file":target.name,"sha256":file_hash(target),"status":"review"}
    return publish(args.output,operation)


def apply_mask(image,mask):
    """Preserve source RGB and multiply any original alpha by the mask."""
    from PIL import ImageChops
    image=image.convert("RGBA")
    mask=mask.convert("L")
    if image.size!=mask.size:
        raise ValueError("mask must match exact source dimensions")
    image.putalpha(ImageChops.multiply(image.getchannel("A"),mask))
    return image


def infer_birefnet(image,model):
    import numpy as np
    import onnxruntime as ort
    from PIL import Image
    options=ort.SessionOptions()
    options.intra_op_num_threads=2
    options.inter_op_num_threads=1
    session=ort.InferenceSession(str(model),sess_options=options,providers=["CPUExecutionProvider"])
    inputs=session.get_inputs()
    def compatible(actual, expected):
        return actual is None or isinstance(actual,str) or actual==expected
    if len(inputs)!=1 or len(inputs[0].shape)!=4 or not all(
            compatible(a,b) for a,b in zip(inputs[0].shape,[1,3,1024,1024])) or inputs[0].type!="tensor(float)":
        raise ValueError("unsupported BiRefNet input signature; expected float32 1x3x1024x1024")
    sample=np.asarray(image.convert("RGB").resize((1024,1024),Image.Resampling.BILINEAR),dtype=np.float32)/255
    sample=(sample-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
    outputs=session.run(None,{inputs[0].name:sample.transpose(2,0,1)[None,...]})
    if len(outputs)!=1:
        raise ValueError("ambiguous BiRefNet outputs; a verified single-logits export is required")
    result=outputs[0]
    if result.ndim!=4 or result.shape[:2]!=(1,1) or not 1<=result.shape[2]<=4096 or not 1<=result.shape[3]<=4096 or not np.isfinite(result).all():
        raise ValueError("unexpected BiRefNet logits output")
    mask=1/(1+np.exp(-np.clip(result[0,0],-40,40)))
    # Preserve absolute probabilities rather than stretch a constant/no-confidence mask.
    return Image.fromarray(np.round(mask*255).astype(np.uint8)).resize(image.size,Image.Resampling.LANCZOS)


def refine_foreground(image):
    import numpy as np
    from PIL import Image
    from pymatting import estimate_foreground_ml
    if image.width*image.height>4_194_304:
        raise ValueError("PyMatting refinement capped at 4 megapixels; use a smaller approved working copy")
    rgba=np.asarray(image.convert("RGBA"),dtype=np.float64)/255
    alpha=rgba[:,:,3]
    if not (alpha.min()<1 and alpha.max()>0):
        raise ValueError("refinement requires a nonempty transparent cutout")
    rgb=estimate_foreground_ml(rgba[:,:,:3].copy(),alpha.copy())
    if not np.isfinite(rgb).all():
        raise ValueError("non-finite foreground estimate")
    # Change only partially transparent pixels; preserve opaque and clear RGB.
    out=np.array(image.convert("RGBA"))
    partial=(out[:,:,3]>0)&(out[:,:,3]<255)
    out[:,:,:3][partial]=np.round(np.clip(rgb[partial],0,1)*255).astype(np.uint8)
    return Image.fromarray(out)


def cutout(args):
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    from PIL import Image
    model_data=None
    if args.mask:
        mask_path=args.mask
        with Image.open(mask_path) as source:
            if source.width*source.height>16_777_216:
                raise ValueError("mask exceeds 16 megapixels")
            # Explicit grayscale mask, no accidental alpha/RGB interpretation.
            if source.mode!="L":
                raise ValueError("manual mask must be an 8-bit grayscale (L) image")
            mask=source.copy()
        method="manual-mask"
    else:
        if not doctor()["adapters"]["birefnet-onnx"]["runtimeDetected"]:
            raise ValueError("ONNX Runtime/NumPy unavailable; use host cutout or --mask")
        model_data,model=receipt(args.receipt,"birefnet-onnx")
        method="birefnet-onnx"
    with Image.open(args.source) as source:
        if source.width*source.height>16_777_216:
            raise ValueError("source exceeds 16 megapixels")
        image=source.convert("RGBA")
    if not args.mask:
        mask=infer_birefnet(image,model)
    result=apply_mask(image,mask)
    if args.refine_foreground:
        if not doctor()["adapters"]["pymatting"]["runtimeDetected"]:
            raise ValueError("PyMatting unavailable; retry without --refine-foreground")
        result=refine_foreground(result)
    def operation(stage):
        target=stage/"cutout.png"
        result.save(target,format="PNG")
        mask.save(stage/"mask.png",format="PNG")
        return {"adapter":method,"model":({k:v for k,v in model_data.items() if k!="path"} if model_data else None),"sourceSha256":file_hash(args.source),
                "maskSha256":file_hash(stage/"mask.png"),"inputMaskSha256":file_hash(mask_path) if args.mask else None,
                "refinedForeground":args.refine_foreground,"file":target.name,
                "sha256":file_hash(target),"status":"review"}
    return publish(args.output,operation)


def similarity(args):
    if not doctor()["adapters"]["openclip"]["runtimeDetected"]:
        raise ValueError("OpenCLIP/PyTorch/safetensors unavailable; use reference visual review")
    data,model=receipt(args.receipt,"openclip")
    # Local architecture and safetensors only; no Hub model IDs or arbitrary remote code.
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")
    import torch
    import open_clip
    from PIL import Image
    if args.device=="mps" and not torch.backends.mps.is_available():
        raise ValueError("MPS unavailable; explicitly select --device cpu")
    network,_,preprocess=open_clip.create_model_and_transforms(data["architecture"],
        pretrained=str(model),device=args.device,pretrained_image=False,pretrained_text=False)
    network.eval()
    images=[]
    for path in (args.reference,args.candidate):
        with Image.open(path) as source:
            if source.width*source.height>16_777_216:
                raise ValueError("similarity source exceeds 16 megapixels")
            image=source.convert("RGBA")
        neutral=Image.alpha_composite(Image.new("RGBA",image.size,(128,128,128,255)),image).convert("RGB")
        images.append(preprocess(neutral))
    with torch.no_grad():
        features=network.encode_image(torch.stack(images).to(args.device)).float()
        norms=features.norm(dim=-1,keepdim=True)
        if not torch.isfinite(features).all() or (norms<=0).any():
            raise ValueError("invalid model embeddings")
        features=features/norms
        score=float((features[0]*features[1]).sum().clamp(-1,1).cpu().item())
    if not math.isfinite(score):
        raise ValueError("invalid cosine score")
    return {"adapter":"openclip","model":{k:v for k,v in data.items() if k!="path"},"device":args.device,"method":"gray-composite-cosine",
            "referenceSha256":file_hash(args.reference),"candidateSha256":file_hash(args.candidate),
            "cosineSimilarity":score,"threshold":args.threshold,
            "belowThreshold":score<args.threshold if args.threshold is not None else None,
            "status":"review","note":"Relative similarity signal, not identity or style approval."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("doctor")
    fp=sub.add_parser("fingerprint");fp.add_argument("path",type=Path)
    gen=sub.add_parser("generate");gen.add_argument("receipt",type=Path);gen.add_argument("output",type=Path)
    gen.add_argument("--prompt",required=True);gen.add_argument("--width",type=int,default=512)
    gen.add_argument("--height",type=int,default=512);gen.add_argument("--seed",type=int,required=True)
    gen.add_argument("--steps",type=int,default=4);gen.add_argument("--timeout",type=int,default=900)
    cut=sub.add_parser("cutout");cut.add_argument("source",type=Path);cut.add_argument("output",type=Path)
    mode=cut.add_mutually_exclusive_group(required=True);mode.add_argument("--receipt",type=Path);mode.add_argument("--mask",type=Path)
    cut.add_argument("--refine-foreground",action="store_true")
    sim=sub.add_parser("similarity");sim.add_argument("receipt",type=Path);sim.add_argument("reference",type=Path);sim.add_argument("candidate",type=Path)
    sim.add_argument("--device",choices=("cpu","mps"),default="cpu");sim.add_argument("--threshold",type=float)
    args=parser.parse_args()
    try:
        if args.command=="doctor": result=doctor()
        elif args.command=="fingerprint": result={"sha256":fingerprint(args.path)}
        elif args.command=="generate":
            if not 1<=args.timeout<=3600: raise ValueError("timeout must be 1..3600 seconds")
            result=generate(args)
        elif args.command=="cutout": result=cutout(args)
        else:
            if args.threshold is not None and not -1<=args.threshold<=1: raise ValueError("threshold must be -1..1")
            result=similarity(args)
        print(json.dumps(result,indent=2,allow_nan=False))
        return int(result.get("belowThreshold") is True)
    except (OSError,ValueError,TypeError,KeyError,ImportError,RuntimeError,subprocess.SubprocessError,Image.DecompressionBombError) as exc:
        print(f"Local adapter unavailable or failed: {exc}",file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())

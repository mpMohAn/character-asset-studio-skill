#!/usr/bin/env python3
"""Pack approved RGBA frames into deterministic, non-rotated texture atlases."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import io
from pathlib import Path

from PIL import Image
from asset_dna import validate as validate_dna

ID = re.compile(r"^[a-z0-9][a-z0-9_.-]*$")
MAX_FRAMES = 2048


def safe_id(value):
    if not isinstance(value, str) or not ID.fullmatch(value) or value in (".",".."):
        raise ValueError(f"invalid identifier: {value!r}")
    return value


def integer(value, lo, hi, label):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"{label} must be an integer in {lo}..{hi}")
    return value


def relative_file(root, value):
    if not isinstance(value,str) or not value or Path(value).is_absolute():
        raise ValueError("source path must be relative to the manifest")
    path = (root/value).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"missing or out-of-project source: {value}")
    return path


def read_manifest(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data,dict) or data.get("schemaVersion") != "1.0.0":
        raise ValueError("unsupported atlas manifest schemaVersion")
    name = safe_id(data.get("atlasId"))
    threshold = integer(data.get("alphaThreshold",1),1,255,"alphaThreshold")
    entries = data.get("frames")
    if not isinstance(entries,list) or not 1 <= len(entries) <= MAX_FRAMES:
        raise ValueError(f"frames must contain 1..{MAX_FRAMES} entries")
    frames = {}
    masters = {}
    pixel_budget = 0
    for item in entries:
        if not isinstance(item,dict):
            raise ValueError("frame must be an object")
        key = safe_id(item.get("id"))
        if key in frames:
            raise ValueError(f"duplicate frame ID {key}")
        if item.get("approved") is not True:
            raise ValueError(f"frame {key} is not marked approved")
        path_in = relative_file(path.parent,item.get("file"))
        if path_in.stat().st_size > 128*1024*1024:
            raise ValueError(f"{key}: compressed source exceeds 128 MiB")
        raw = path_in.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        approval = item.get("approval")
        if not isinstance(approval,dict) or approval.get("sha256")!=digest or not all(
                isinstance(approval.get(k),str) and approval[k].strip() for k in ("by","at")):
            raise ValueError(f"{key}: approval must bind exact source bytes and record by/at")
        with Image.open(io.BytesIO(raw)) as opened:
            if opened.format not in ("PNG","WEBP") or getattr(opened,"n_frames",1) != 1:
                raise ValueError(f"{key}: expected single-frame PNG/WebP")
            if opened.width*opened.height > 16_777_216:
                raise ValueError(f"{key}: source canvas exceeds 16 megapixels")
            image = opened.convert("RGBA")
        box = image.getchannel("A").point(lambda a:255 if a>=threshold else 0).getbbox()
        if box is None:
            raise ValueError(f"{key}: fully transparent frame")
        pivot = item.get("pivotPx")
        if not isinstance(pivot,list) or len(pivot) != 2:
            raise ValueError(f"{key}: pivotPx [x,y] required")
        px,py = (integer(p,0,n,f"{key} pivot") for p,n in zip(pivot,image.size))
        duration = integer(item.get("durationMs"),1,60000,f"{key} durationMs")
        origin = item.get("master")
        if not isinstance(origin,dict) or not all(isinstance(origin.get(k),str) and origin[k].strip()
                for k in ("assetId","version")):
            raise ValueError(f"{key}: exact master assetId/version required")
        spec=relative_file(path.parent,origin.get("specRef"))
        if spec not in masters:
            raw_spec=spec.read_bytes()
            master=json.loads(raw_spec)
            if validate_dna(master,ready=True):
                raise ValueError(f"{key}: master spec is not production-ready")
            masters[spec]=(master,hashlib.sha256(raw_spec).hexdigest())
        master,master_hash=masters[spec]
        if any(master[k]!=origin[k] for k in ("assetId","version")) or origin.get("sha256")!=master_hash:
            raise ValueError(f"{key}: master spec identity/version/hash mismatch")
        pixel_budget += (box[2]-box[0])*(box[3]-box[1])
        if pixel_budget > 64_000_000:
            raise ValueError("trimmed frames exceed 64 megapixel batch budget; split into atlas sets")
        frames[key] = {"source":item["file"],"sha256":digest,"approval":approval,"alphaThreshold":threshold,
            "sourceSize":{"w":image.width,"h":image.height},"spriteSourceSize":{"x":box[0],"y":box[1],
            "w":box[2]-box[0],"h":box[3]-box[1]},"pivotPx":[px,py],
            "anchor":{"x":px/image.width,"y":py/image.height},"durationMs":duration,
            "master":origin,"image":image.crop(box)}
    clips = {}
    animations = data.get("animations",[])
    if not isinstance(animations,list):
        raise ValueError("animations must be an array")
    for clip in animations:
        if not isinstance(clip,dict):
            raise ValueError("animation must be an object")
        key = safe_id(clip.get("id"))
        if key in clips:
            raise ValueError(f"duplicate animation {key}")
        sequence = clip.get("frames")
        if not isinstance(sequence,list) or not 1 <= len(sequence) <= MAX_FRAMES or any(
                not isinstance(k,str) or k not in frames for k in sequence):
            raise ValueError(f"{key}: invalid frame sequence")
        loop = clip.get("loop",True)
        if type(loop) is not bool:
            raise ValueError(f"{key}: loop must be boolean")
        start = 0
        timeline = []
        for frame_id in sequence:
            duration = frames[frame_id]["durationMs"]
            timeline.append({"frameId":frame_id,"startMs":start,"durationMs":duration})
            start += duration
        events = clip.get("events",[])
        if not isinstance(events,list):
            raise ValueError(f"{key}: events must be an array")
        resolved_events = []
        seen = set()
        for event in events:
            if not isinstance(event,dict):
                raise ValueError(f"{key}: invalid event")
            event_id = safe_id(event.get("id"))
            if event_id in seen:
                raise ValueError(f"{key}: duplicate event ID {event_id}")
            seen.add(event_id)
            t = integer(event.get("timeMs"),0,start-1,f"{key} event timeMs")
            index = next(i for i,row in enumerate(timeline) if row["startMs"] <= t < row["startMs"]+row["durationMs"])
            resolved_events.append({"id":event_id,"timeMs":t,"frameIndex":index,
                "offsetMs":t-timeline[index]["startMs"]})
        clips[key] = {"loop":loop,"totalDurationMs":start,"timeline":timeline,
                      "events":sorted(resolved_events,key=lambda e:(e["timeMs"],e["id"]))}
    return name,frames,clips


def intersect(a,b):
    x,y,w,h=a; X,Y,W,H=b
    return x<X+W and X<x+w and y<Y+H and Y<y+h


def contains(a,b):
    x,y,w,h=a; X,Y,W,H=b
    return x<=X and y<=Y and x+w>=X+W and y+h>=Y+H


def split_free(free,used):
    unchanged=[]
    generated=[]
    X,Y,W,H=used
    for rect in free:
        if not intersect(rect,used):
            unchanged.append(rect)
            continue
        x,y,w,h=rect
        if X>x: generated.append((x,y,X-x,h))
        if X+W<x+w: generated.append((X+W,y,x+w-X-W,h))
        if Y>y: generated.append((x,y,w,Y-y))
        if Y+H<y+h: generated.append((x,Y+H,w,y+h-Y-H))
    # Existing free rectangles are already mutually non-contained. A newly
    # split rectangle is inside its former rectangle, so it cannot contain
    # an unchanged rectangle. Only generated rectangles need pruning.
    old=set(unchanged)
    new=set(generated)-old
    candidates=old|new
    return sorted(old|{r for r in new if not any(r!=s and contains(s,r) for s in candidates)})


def layout(frames,max_size,padding,extrude):
    # MaxRects best short-side fit, no rotation, stable tie-breaks.
    margin=padding+extrude
    pages=[]
    order=sorted(frames,key=lambda k:(-max(frames[k]["image"].size),
                                      -frames[k]["image"].width*frames[k]["image"].height,k))
    for key in order:
        w,h=frames[key]["image"].size
        W,H=w+2*margin,h+2*margin
        if max(W,H)>max_size:
            raise ValueError(f"{key}: frame plus borders exceeds max atlas size")
        best=None
        for index,page in enumerate(pages):
            for x,y,fw,fh in page["free"]:
                if fw>=W and fh>=H:
                    score=(min(fw-W,fh-H),max(fw-W,fh-H),index,y,x)
                    if best is None or score<best[0]:
                        best=(score,index,(x,y,W,H))
        if best is None:
            if len(pages)>=128:
                raise ValueError("atlas would require more than 128 pages")
            pages.append({"free":[(0,0,max_size,max_size)],"used":[]})
            index=len(pages)-1
            used=(0,0,W,H)
        else:
            _,index,used=best
        page=pages[index]
        page["free"]=split_free(page["free"],used)
        page["used"].append((key,used))
    return pages


def power2(n):
    return 1 << (max(1,n)-1).bit_length()


def rect(x,y,w,h):
    return {"x":x,"y":y,"w":w,"h":h}


def paste_extruded(atlas,image,x,y,e):
    # Unmasked paste retains exact RGBA (including partial alpha).
    w,h=image.size
    atlas.paste(image,(x,y))
    if not e:
        return
    for box,target,size in (
        ((0,0,1,h),(x-e,y),(e,h)),((w-1,0,w,h),(x+w,y),(e,h)),
        ((0,0,w,1),(x,y-e),(w,e)),((0,h-1,w,h),(x,y+h),(w,e)),
        ((0,0,1,1),(x-e,y-e),(e,e)),((w-1,0,w,1),(x+w,y-e),(e,e)),
        ((0,h-1,1,h),(x-e,y+h),(e,e)),((w-1,h-1,w,h),(x+w,y+h),(e,e))):
        atlas.paste(image.crop(box).resize(size,Image.Resampling.NEAREST),target)


def write_json(path,data):
    path.write_text(json.dumps(data,indent=2,sort_keys=True)+"\n",encoding="utf-8")


def animation_preview(path,clip,frames):
    keys=[row["frameId"] for row in clip["timeline"]]
    unique=set(keys)
    # Shared pivot in a canvas encompassing the original frame extents.
    left=max(frames[k]["pivotPx"][0] for k in unique)
    top=max(frames[k]["pivotPx"][1] for k in unique)
    right=max(frames[k]["sourceSize"]["w"]-frames[k]["pivotPx"][0] for k in unique)
    bottom=max(frames[k]["sourceSize"]["h"]-frames[k]["pivotPx"][1] for k in unique)
    size=(left+right,top+bottom)
    if size[0]*size[1]*len(unique)>32_000_000 or size[0]*size[1]*len(keys)>64_000_000:
        raise ValueError("animation preview exceeds pixel budget; pack without --preview")
    aligned={}
    for key in unique:
        f=frames[key]; trim=f["spriteSourceSize"]
        canvas=Image.new("RGBA",size)
        canvas.paste(f["image"],(left-f["pivotPx"][0]+trim["x"],top-f["pivotPx"][1]+trim["y"]))
        aligned[key]=canvas
    images=[aligned[k] for k in keys]
    images[0].save(path,format="PNG",save_all=True,append_images=images[1:],
                   duration=[row["durationMs"] for row in clip["timeline"]],
                   loop=0 if clip["loop"] else 1,disposal=0,blend=0)
    return {"file":path.name,"size":{"w":size[0],"h":size[1]},"pivotPx":[left,top]}


def pack(manifest,output,max_size=2048,padding=2,extrude=2,previews=False):
    integer(max_size,16,4096,"max-size")
    if max_size & (max_size-1):
        raise ValueError("max-size must be a power of two")
    integer(padding,0,32,"padding"); integer(extrude,0,16,"extrude")
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"refusing to overwrite {output}")
    name,frames,clips=read_manifest(manifest)
    pages=layout(frames,max_size,padding,extrude)
    frame_pages={key:i for i,page in enumerate(pages) for key,_ in page["used"]}
    for key,clip in clips.items():
        if len({frame_pages[r["frameId"]] for r in clip["timeline"]})>1:
            raise ValueError(f"{key}: animation spans atlas pages; pack clips separately or increase max-size")
    output.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".cas-atlas-",dir=output.parent))
    try:
        meta={"schemaVersion":"1.0.0","atlasId":name,"algorithm":"MaxRects-BSSF-no-rotation",
              "paddingPx":padding,"extrudePx":extrude,"pages":[],"frames":{},"animations":clips}
        phaser=[]
        layouts={"godot":{},"unity":{}}
        margin=padding+extrude
        for index,page in enumerate(pages):
            w=power2(max(x+W for _,(x,y,W,H) in page["used"]))
            h=power2(max(y+H for _,(x,y,W,H) in page["used"]))
            image_name=f"atlas-{index:03}.png"
            json_name=f"atlas-{index:03}.json"
            atlas=Image.new("RGBA",(w,h))
            frame_data={}
            for key,(X,Y,W,H) in page["used"]:
                f=frames[key]; x,y=X+margin,Y+margin
                fw,fh=f["image"].size
                paste_extruded(atlas,f["image"],x,y,extrude)
                trim=f["spriteSourceSize"]; source=f["sourceSize"]
                entry={"frame":rect(x,y,fw,fh),"rotated":False,
                       "trimmed":trim!=rect(0,0,source["w"],source["h"]),
                       "spriteSourceSize":trim,"sourceSize":source,
                       "anchor":f["anchor"],"pivot":f["anchor"],"duration":f["durationMs"]}
                frame_data[key]=entry
                meta["frames"][key]={**{k:v for k,v in f.items() if k!="image"},
                    "page":index,"frame":entry["frame"],"allocation":rect(X,Y,W,H)}
                # Neutral interchange records, not native engine import files.
                layouts["godot"][key]={"texture":image_name,"region":entry["frame"],
                    "margin":rect(trim["x"],trim["y"],source["w"]-fw,source["h"]-fh),
                    "pivotPx":f["pivotPx"]}
                layouts["unity"][key]={"texture":image_name,"rectBottomLeft":rect(x,h-y-fh,fw,fh),
                    "trimmedPivotPxTopLeft":[f["pivotPx"][0]-trim["x"],f["pivotPx"][1]-trim["y"]],
                    "sourceSize":source,"sourceTrim":trim}
            atlas.save(stage/image_name,format="PNG")
            common={"image":image_name,"format":"RGBA8888","size":{"w":w,"h":h},"scale":"1"}
            per_page_clips={key:[r["frameId"] for r in clip["timeline"]] for key,clip in clips.items()
                            if all(r["frameId"] in frame_data for r in clip["timeline"])}
            write_json(stage/json_name,{"frames":frame_data,"meta":common,"animations":per_page_clips})
            phaser.append({**common,"frames":[{"filename":key,**entry} for key,entry in sorted(frame_data.items())]})
            meta["pages"].append({"index":index,"image":image_name,"metadata":json_name,"width":w,"height":h,
                "sha256":hashlib.sha256((stage/image_name).read_bytes()).hexdigest()})
        if previews:
            for key,clip in clips.items():
                clip["preview"]=animation_preview(stage/f"preview-{key}.png",clip,frames)
                clip["preview"]["sha256"]=hashlib.sha256((stage/clip["preview"]["file"]).read_bytes()).hexdigest()
        write_json(stage/"atlas.json",meta)
        write_json(stage/"phaser-multiatlas.json",{"textures":phaser})
        # Phaser consumes texture metadata, not native animation objects. Keep a
        # separate explicit animation contract for application-side registration.
        write_json(stage/"animations.json",{"schemaVersion":"1.0.0","animations":clips})
        for engine,records in layouts.items():
            write_json(stage/f"{engine}-layout.json",{"schemaVersion":"1.0.0","frames":records,"animations":clips})
        verify(manifest,stage)
        # Stage and destination share a parent; never replace an existing directory.
        if output.exists() or output.is_symlink():
            raise FileExistsError(f"refusing to overwrite {output}")
        stage.rename(output)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return meta


def verify(manifest,output):
    """Check source hashes, placement, exact trimmed RGBA, padding and timing."""
    name,frames,clips=read_manifest(manifest)
    data=json.loads((output/"atlas.json").read_text(encoding="utf-8"))
    if data.get("atlasId")!=name or set(data["frames"])!=set(frames):
        raise ValueError("atlas identity/frame list mismatch")
    if set(data["animations"])!=set(clips):
        raise ValueError("animation list mismatch")
    layouts={"godot":{},"unity":{}}
    for key,clip in clips.items():
        actual=dict(data["animations"][key]); actual.pop("preview",None)
        if actual!=clip:
            raise ValueError(f"{key}: animation timing mismatch")
    seen=set()
    margin=integer(data["paddingPx"],0,32,"padding")+integer(data["extrudePx"],0,16,"extrude")
    for index,page in enumerate(data["pages"]):
        if page["index"]!=index:
            raise ValueError("atlas page index mismatch")
        path=relative_file(output,page["image"])
        if hashlib.sha256(path.read_bytes()).hexdigest()!=page["sha256"]:
            raise ValueError("atlas page checksum mismatch")
        with Image.open(path) as opened:
            atlas=opened.convert("RGBA")
        if atlas.size!=(page["width"],page["height"]):
            raise ValueError("atlas page size mismatch")
        allocations=[]
        engine_data=json.loads(relative_file(output,page["metadata"]).read_text(encoding="utf-8"))
        engine_frames=engine_data["frames"]
        expected_keys={key for key,f in data["frames"].items() if f["page"]==index}
        if set(engine_frames)!=expected_keys:
            raise ValueError("engine frame list mismatch")
        common={"image":page["image"],"format":"RGBA8888","size":{"w":atlas.width,"h":atlas.height},"scale":"1"}
        expected_clips={key:[r["frameId"] for r in clip["timeline"]] for key,clip in clips.items()
                        if all(r["frameId"] in expected_keys for r in clip["timeline"])}
        if engine_data.get("meta")!=common or engine_data.get("animations")!=expected_clips:
            raise ValueError("engine page metadata or animations mismatch")
        for key,f in data["frames"].items():
            if f["page"]!=index:
                continue
            seen.add(key)
            src=frames[key]
            for field in ("sha256","source","sourceSize","spriteSourceSize","pivotPx","anchor","durationMs","master","approval","alphaThreshold"):
                if f[field]!=src[field]:
                    raise ValueError(f"{key}: source metadata mismatch: {field}")
            engine=engine_frames[key]
            if any(engine[field]!=f[field] for field in ("frame","sourceSize","spriteSourceSize","anchor")) or engine["rotated"] is not False or engine["pivot"]!=f["anchor"] or engine["duration"]!=f["durationMs"]:
                raise ValueError(f"{key}: engine metadata mismatch")
            x,y,w,h=(f["frame"][k] for k in ("x","y","w","h"))
            allocation=tuple(f["allocation"][k] for k in ("x","y","w","h"))
            if allocation!=(x-margin,y-margin,w+2*margin,h+2*margin) or not contains((0,0,*atlas.size),allocation):
                raise ValueError(f"{key}: invalid atlas allocation")
            if any(intersect(allocation,r) for r in allocations):
                raise ValueError(f"{key}: overlapping allocations")
            allocations.append(allocation)
            if (w,h)!=src["image"].size:
                raise ValueError(f"{key}: invalid trimmed dimensions")
            trim,source=f["spriteSourceSize"],f["sourceSize"]
            if engine["trimmed"] != (trim!=rect(0,0,source["w"],source["h"])):
                raise ValueError(f"{key}: invalid trim flag")
            layouts["godot"][key]={"texture":page["image"],"region":f["frame"],
                "margin":rect(trim["x"],trim["y"],source["w"]-w,source["h"]-h),"pivotPx":f["pivotPx"]}
            layouts["unity"][key]={"texture":page["image"],"rectBottomLeft":rect(x,atlas.height-y-h,w,h),
                "trimmedPivotPxTopLeft":[f["pivotPx"][0]-trim["x"],f["pivotPx"][1]-trim["y"]],
                "sourceSize":source,"sourceTrim":trim}
            expected=Image.new("RGBA",(w+2*margin,h+2*margin))
            paste_extruded(expected,src["image"],margin,margin,data["extrudePx"])
            X,Y,W,H=allocation
            if atlas.crop((X,Y,X+W,Y+H)).tobytes()!=expected.tobytes():
                raise ValueError(f"{key}: packed pixels, extrusion or padding differ")
    multi=json.loads((output/"phaser-multiatlas.json").read_text(encoding="utf-8"))["textures"]
    if len(multi)!=len(data["pages"]):
        raise ValueError("Phaser multiatlas page count mismatch")
    for page,texture in zip(data["pages"],multi):
        if texture["image"]!=page["image"]:
            raise ValueError("Phaser multiatlas image mismatch")
        if any(texture.get(k)!=v for k,v in {"format":"RGBA8888","size":{"w":page["width"],"h":page["height"]},"scale":"1"}.items()):
            raise ValueError("Phaser multiatlas texture metadata mismatch")
        engine_frames=json.loads(relative_file(output,page["metadata"]).read_text(encoding="utf-8"))["frames"]
        if texture["frames"]!=[{"filename":key,**entry} for key,entry in sorted(engine_frames.items())]:
            raise ValueError("Phaser multiatlas frame metadata mismatch")
    if seen!=set(frames):
        raise ValueError("some frames refer to missing atlas pages")
    for key,clip in clips.items():
        if len({data["frames"][r["frameId"]]["page"] for r in clip["timeline"]})!=1:
            raise ValueError("animation spans atlas pages")
        preview=data["animations"][key].get("preview")
        if preview:
            path=relative_file(output,preview["file"])
            if hashlib.sha256(path.read_bytes()).hexdigest()!=preview["sha256"]:
                raise ValueError("preview checksum mismatch")
            with tempfile.TemporaryDirectory() as tmp:
                expected_path=Path(tmp)/path.name
                expected=animation_preview(expected_path,clip,frames)
                if any(preview.get(k)!=v for k,v in expected.items()):
                    raise ValueError("preview metadata mismatch")
                with Image.open(path) as actual, Image.open(expected_path) as reference:
                    if actual.n_frames!=reference.n_frames or actual.info.get("loop")!=reference.info.get("loop"):
                        raise ValueError("preview frame count or loop mismatch")
                    for i in range(reference.n_frames):
                        actual.seek(i); reference.seek(i)
                        if actual.info.get("duration")!=reference.info.get("duration") or actual.convert("RGBA").tobytes()!=reference.convert("RGBA").tobytes():
                            raise ValueError("preview frame timing or pixel mismatch")
    if json.loads((output/"animations.json").read_text())!={"schemaVersion":"1.0.0","animations":data["animations"]}:
        raise ValueError("animation contract mismatch")
    for engine,records in layouts.items():
        if json.loads((output/f"{engine}-layout.json").read_text())!={"schemaVersion":"1.0.0","frames":records,"animations":data["animations"]}:
            raise ValueError(f"{engine} layout mismatch")
    return {"valid":True,"frames":len(frames),"pages":len(data["pages"]),"animations":len(clips)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    build=sub.add_parser("pack")
    build.add_argument("manifest",type=Path)
    build.add_argument("output",type=Path)
    build.add_argument("--max-size",type=int,default=2048)
    build.add_argument("--padding",type=int,default=2)
    build.add_argument("--extrude",type=int,default=2)
    build.add_argument("--preview",action="store_true")
    check=sub.add_parser("verify")
    check.add_argument("manifest",type=Path)
    check.add_argument("output",type=Path)
    args=parser.parse_args()
    try:
        if args.command=="pack":
            built=pack(args.manifest,args.output,args.max_size,args.padding,args.extrude,args.preview)
            result={"valid":True,"frames":len(built["frames"]),"pages":len(built["pages"]),"animations":len(built["animations"])}
        else:
            result=verify(args.manifest,args.output)
        print(json.dumps(result,indent=2))
        return 0
    except (OSError,ValueError,KeyError,TypeError,IndexError,Image.DecompressionBombError) as exc:
        print(str(exc),file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())

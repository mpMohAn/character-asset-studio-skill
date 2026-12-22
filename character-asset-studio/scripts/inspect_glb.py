#!/usr/bin/env python3
"""Read-only inventory and basic structural checks for glTF 2.0 GLB files.

No rendering, reconstruction, rigging, external resource retrieval or full
Khronos schema validation. JSON chunk is bounded; binary payload is not loaded.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

JSON_LIMIT=16*1024*1024
ARRAYS=("scenes","nodes","meshes","materials","textures","images","skins","animations",
        "buffers","bufferViews","accessors","cameras","samplers")


def read_glb(path):
    size=path.stat().st_size
    with path.open("rb") as stream:
        header=stream.read(12)
        if len(header)!=12:
            raise ValueError("truncated GLB header")
        magic,version,declared=struct.unpack("<4sII",header)
        if magic!=b"glTF" or version!=2 or declared!=size:
            raise ValueError("invalid GLB 2.0 magic, version or length")
        chunks=[]
        data=None
        bin_length=None
        while stream.tell()<size:
            header=stream.read(8)
            if len(header)!=8:
                raise ValueError("truncated GLB chunk header")
            length,kind=struct.unpack("<I4s",header)
            if length%4 or stream.tell()+length>size:
                raise ValueError("invalid GLB chunk alignment or bounds")
            if not chunks and kind!=b"JSON":
                raise ValueError("first GLB chunk must be JSON")
            if kind==b"JSON":
                if data is not None or length>JSON_LIMIT:
                    raise ValueError("duplicate or oversized GLB JSON chunk")
                data=json.loads(stream.read(length).decode("utf-8"))
            else:
                if kind==b"BIN\x00":
                    if bin_length is not None or len(chunks)!=1:
                        raise ValueError("BIN chunk must be second and unique in GLB 2.0")
                    bin_length=length
                stream.seek(length,1)
            chunks.append({"type":kind.decode("ascii",errors="replace"),"byteLength":length})
        if not isinstance(data,dict):
            raise ValueError("missing or invalid glTF JSON object")
    return data,chunks,bin_length,size


def inspect(path,require_skin=False,require_animation=False,self_contained=False):
    data,chunks,bin_length,size=read_glb(path)
    issues=[];warnings=[];external=[];items={}
    asset=data.get("asset")
    if not isinstance(asset,dict) or asset.get("version")!="2.0":
        issues.append("glTF asset.version must be 2.0")
    for key in ARRAYS:
        value=data.get(key,[])
        if not isinstance(value,list):
            issues.append(f"{key} must be an array")
            value=[]
        if any(not isinstance(item,dict) for item in value):
            issues.append(f"{key} contains non-object entries")
            value=[item if isinstance(item,dict) else {} for item in value]
        items[key]=value
    def index(value,group,label):
        if type(value)is not int or not 0<=value<len(items[group]):
            issues.append(f"{label}: invalid {group} index")
            return False
        return True
    def indexes(value,group,label):
        if not isinstance(value,list):
            issues.append(f"{label} must be an array")
            return
        for i,v in enumerate(value):
            index(v,group,f"{label}[{i}]")
    def nonnegative(value):
        return type(value)is int and value>=0

    if "scene" in data: index(data["scene"],"scenes","scene")
    for i,scene in enumerate(items["scenes"]):
        indexes(scene.get("nodes",[]),"nodes",f"scenes[{i}].nodes")
    for i,node in enumerate(items["nodes"]):
        for field,group in (("mesh","meshes"),("skin","skins"),("camera","cameras")):
            if field in node:index(node[field],group,f"nodes[{i}].{field}")
        indexes(node.get("children",[]),"nodes",f"nodes[{i}].children")
        if node.get("skin") is not None and "mesh" not in node:
            issues.append(f"nodes[{i}] has skin without mesh")
    # Detect graph cycles without recursion, even for very deep malformed scenes.
    colors=[0]*len(items["nodes"])
    for start in range(len(colors)):
        if colors[start]:continue
        stack=[(start,False)]
        while stack:
            node,finished=stack.pop()
            if finished:
                colors[node]=2;continue
            if colors[node]==1:
                issues.append("node graph contains a cycle");continue
            if colors[node]==2:continue
            colors[node]=1
            stack.append((node,True))
            children=items["nodes"][node].get("children",[])
            if isinstance(children,list):
                stack.extend((c,False) for c in reversed(children) if type(c)is int and 0<=c<len(colors))
    for i,buf in enumerate(items["buffers"]):
        length=buf.get("byteLength")
        if not nonnegative(length):
            issues.append(f"buffers[{i}].byteLength invalid")
        if "uri" not in buf:
            if i!=0 or bin_length is None or not nonnegative(length) or not 0<=bin_length-length<=3:
                issues.append(f"buffers[{i}] missing or mismatched embedded BIN")
        elif not isinstance(buf["uri"],str) or not buf["uri"]:
            issues.append(f"buffers[{i}].uri invalid")
        elif not buf["uri"].startswith("data:"):
            external.append({"kind":"buffer","index":i,"uri":buf["uri"]})
    for i,view in enumerate(items["bufferViews"]):
        offset,length=view.get("byteOffset",0),view.get("byteLength")
        if index(view.get("buffer"),"buffers",f"bufferViews[{i}].buffer"):
            total=items["buffers"][view["buffer"]].get("byteLength")
            if not all(map(nonnegative,(offset,length,total))) or offset+length>total:
                issues.append(f"bufferViews[{i}] invalid byte range")
    for i,accessor in enumerate(items["accessors"]):
        if "bufferView" in accessor:index(accessor["bufferView"],"bufferViews",f"accessors[{i}].bufferView")
        if not nonnegative(accessor.get("count")) or accessor.get("count")==0:
            issues.append(f"accessors[{i}].count invalid")
    primitive_count=0;skinned_primitives=0;skinned_meshes=set()
    for i,mesh in enumerate(items["meshes"]):
        primitives=mesh.get("primitives")
        if not isinstance(primitives,list) or not primitives:
            issues.append(f"meshes[{i}].primitives missing");continue
        for j,p in enumerate(primitives):
            label=f"meshes[{i}].primitives[{j}]"
            if not isinstance(p,dict):
                issues.append(f"{label} invalid");continue
            primitive_count+=1
            attrs=p.get("attributes")
            if not isinstance(attrs,dict) or not attrs:
                issues.append(f"{label}.attributes missing")
            else:
                for k,v in attrs.items():index(v,"accessors",f"{label}.{k}")
                if "JOINTS_0" in attrs and "WEIGHTS_0" in attrs:
                    skinned_primitives+=1;skinned_meshes.add(i)
            for field,group in (("indices","accessors"),("material","materials")):
                if field in p:index(p[field],group,f"{label}.{field}")
    skin_details=[]
    for i,skin in enumerate(items["skins"]):
        joints=skin.get("joints")
        if not isinstance(joints,list) or not joints:
            issues.append(f"skins[{i}].joints missing")
            joints=[]
        indexes(joints,"nodes",f"skins[{i}].joints")
        if "skeleton" in skin:index(skin["skeleton"],"nodes",f"skins[{i}].skeleton")
        if "inverseBindMatrices" in skin:index(skin["inverseBindMatrices"],"accessors",f"skins[{i}].inverseBindMatrices")
        skin_details.append({"index":i,"name":skin.get("name"),"jointCount":len(joints)})
    animation_details=[]
    for i,anim in enumerate(items["animations"]):
        samplers=anim.get("samplers");channels=anim.get("channels")
        if not isinstance(samplers,list) or not samplers or not isinstance(channels,list) or not channels:
            issues.append(f"animations[{i}] missing samplers/channels");continue
        for j,s in enumerate(samplers):
            if not isinstance(s,dict):
                issues.append(f"animations[{i}].samplers[{j}] invalid");continue
            index(s.get("input"),"accessors",f"animations[{i}].samplers[{j}].input")
            index(s.get("output"),"accessors",f"animations[{i}].samplers[{j}].output")
        for j,c in enumerate(channels):
            if not isinstance(c,dict) or type(c.get("sampler"))is not int or not 0<=c["sampler"]<len(samplers):
                issues.append(f"animations[{i}].channels[{j}] invalid sampler");continue
            target=c.get("target")
            if not isinstance(target,dict):
                issues.append(f"animations[{i}].channels[{j}] missing target")
            elif "node" in target:index(target["node"],"nodes",f"animations[{i}].channels[{j}].target.node")
        animation_details.append({"index":i,"name":anim.get("name"),"channelCount":len(channels)})
    for i,image in enumerate(items["images"]):
        if "uri" in image:
            uri=image["uri"]
            if not isinstance(uri,str) or not uri:issues.append(f"images[{i}].uri invalid")
            elif not uri.startswith("data:"):external.append({"kind":"image","index":i,"uri":uri})
        elif "bufferView" in image:index(image["bufferView"],"bufferViews",f"images[{i}].bufferView")
        else:issues.append(f"images[{i}] missing source")
    for i,texture in enumerate(items["textures"]):
        if "source" in texture:index(texture["source"],"images",f"textures[{i}].source")
        if "sampler" in texture:index(texture["sampler"],"samplers",f"textures[{i}].sampler")
    if require_skin and (not skin_details or not any(type(n.get("mesh")) is int and n["mesh"] in skinned_meshes and type(n.get("skin")) is int and 0<=n["skin"]<len(skin_details) for n in items["nodes"])):
        issues.append("requested skeletal skin with a mesh node and joint/weight attributes not found")
    if require_animation and not animation_details:issues.append("requested animation missing")
    if external:
        warnings.append("external resources declared; not opened or fetched")
        if self_contained:issues.append("self-contained GLB required")
    if data.get("extensionsRequired"):warnings.append("required extensions present; support not evaluated")
    return {"file":str(path),"bytes":size,"format":"GLB 2.0","chunks":chunks,
            "counts":{k:len(v) for k,v in items.items()},"primitiveCount":primitive_count,
            "skinnedPrimitiveCount":skinned_primitives,"skins":skin_details,"animations":animation_details,
            "externalResources":external,"extensionsRequired":data.get("extensionsRequired",[]),
            "status":"review" if issues else "pass","issues":issues,"warnings":warnings,
            "scope":"Basic inventory/structural checks only; no full glTF validation or rig quality assessment."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("file",type=Path);p.add_argument("--require-skin",action="store_true")
    p.add_argument("--require-animation",action="store_true");p.add_argument("--self-contained",action="store_true")
    args=p.parse_args()
    try:result=inspect(args.file,args.require_skin,args.require_animation,args.self_contained)
    except (OSError,ValueError,TypeError,struct.error) as exc:
        result={"file":str(args.file),"status":"review","issues":[str(exc)]}
    print(json.dumps(result,indent=2))
    return int(result["status"]!="pass")


if __name__=="__main__":
    raise SystemExit(main())

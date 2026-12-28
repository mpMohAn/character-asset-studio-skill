"""Build a reproducible synthetic CAS atlas and execute a real Godot gameplay arena.

No generated character is approved by this test. The deliberately geometric
fixtures have known ground anchors, source bounds and exact state timings.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw
from test_scripts import ROOT, qa
import pack_atlas


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def build(root):
    source = root / "sources"
    source.mkdir()
    master = json.loads((ROOT / "assets/templates/dna-character.template.json").read_text())
    master.update(assetId="character.gameplay-fixture", status="design-locked")
    master["identity"] = {"description":"Synthetic geometric regression sprite",
                          "distinguishingFeatures":["cyan body", "gold weapon"] }
    master["approval"]["designLock"] = True
    master["locks"] = dict.fromkeys(master["locks"], "locked")
    spec = root / "master.json"
    write_json(spec, master)
    master_ref = {"assetId":master["assetId"], "version":master["version"],
                  "specRef":"master.json", "sha256":hashlib.sha256(spec.read_bytes()).hexdigest()}
    states = {
        "idle": ([160, 140], True),
        "run": ([80, 100, 80, 100], True),
        "jump": ([100, 120, 130], True),
        "attack": ([100, 120, 140], False),
        "hurt": ([80, 140], False),
        "defeat": ([120, 180, 200], False),
    }
    manifest = {"schemaVersion":"1.0.0","atlasId":"gameplay-test","frames":[],"animations":[]}
    for state, (durations, loop) in states.items():
        clip = {"id":state,"frames":[],"loop":loop,"events":[]}
        if state == "attack":
            # Intra-frame hit event, not merely a frame boundary.
            clip["events"] = [{"id":"hit","timeMs":135},{"id":"recover","timeMs":260}]
        for i, duration in enumerate(durations):
            key = f"{state}-{i}"
            # Vary source dimensions/pivot while preserving world-scale body and ground.
            w, h = 68 + 4 * (i % 3), 60 + 2 * (i % 2)
            px, py = 27 + (i % 3) * 2, h - 6
            image = Image.new("RGBA",(w,h))
            draw = ImageDraw.Draw(image)
            color = (59,196,204,255) if state != "hurt" else (239,112,101,255)
            if state == "defeat" and i == 2:
                draw.rectangle((px-18,py-13,px+18,py-1),fill=color)
            else:
                draw.rectangle((px-10,py-41,px+10,py-30),fill=(232,222,185,255))
                draw.rectangle((px-12,py-29,px+12,py-12),fill=color)
                stride = [-5,0,5,0][i % 4] if state == "run" else 0
                draw.rectangle((px-10+stride,py-11,px-3+stride,py-1),fill=color)
                draw.rectangle((px+3-stride,py-11,px+10-stride,py-1),fill=color)
                reach = (12,30,18)[i] if state == "attack" else 9
                draw.rectangle((px+9,py-24,px+reach+4,py-21),fill=(255,194,87,255))
            path = source / f"{key}.png"
            image.save(path)
            result=qa.inspect(path,argparse.Namespace(expected_width=w,expected_height=h,min_padding=3))
            if result["status"]!="pass":
                raise ValueError(f"fixture failed structural QA: {key}: {result['issues']}")
            manifest["frames"].append({"id":key,"file":f"sources/{key}.png","approved":True,
                "approval":{"by":"synthetic-regression-fixture","at":"2026-01-01T00:00:00Z",
                            "sha256":hashlib.sha256(path.read_bytes()).hexdigest()},
                "master":master_ref,"pivotPx":[px,py],"durationMs":duration})
            clip["frames"].append(key)
        manifest["animations"].append(clip)
    manifest_path=root/"frames.json"
    write_json(manifest_path,manifest)
    data=pack_atlas.pack(manifest_path,root/"atlas",max_size=512,previews=True)
    verified=pack_atlas.verify(manifest_path,root/"atlas")
    for path in (ROOT/"tests/gameplay").iterdir():
        if path.is_file() and path.suffix in (".gd",".godot",".tscn",".md"):
            shutil.copy2(path,root/path.name)
    return {"frames":len(data["frames"]),"clips":len(data["animations"]),"pages":len(data["pages"]),
            "verified":verified}


def run(root, executable, rates):
    reports=[]
    for rate in rates:
        command=[executable,"--headless","--path",str(root),"--fixed-fps",str(rate),"--","--validate"]
        result=subprocess.run(command,capture_output=True,text=True,timeout=45)
        print(result.stdout,flush=True)
        if result.stderr:
            print(result.stderr,file=sys.stderr,flush=True)
        lines=[line.removeprefix("CAS_GAMEPLAY_RESULT ") for line in result.stdout.splitlines()
               if line.startswith("CAS_GAMEPLAY_RESULT ")]
        if len(lines)!=1 or result.returncode or "SCRIPT ERROR" in result.stderr:
            raise RuntimeError(f"Godot gameplay validation failed at {rate} FPS")
        report=json.loads(lines[0])
        if not report["passed"] or not all(item["pass"] for item in report["checks"]):
            raise RuntimeError(f"Gameplay checks failed at {rate} FPS: {report}")
        reports.append({"fixedRenderFps":rate,**report})
    return reports


def fault_audit(root, executable):
    """Prove the arena's assertions reject intentionally broken gameplay imports."""
    faults=[
        ("pivot-drift","sprite.offset = -Vector2(pivot[0],pivot[1])","sprite.offset = Vector2.ZERO",
         "variable-canvas pivot stays fixed"),
        ("double-damage","enemy_health -= HIT_DAMAGE","enemy_health -= HIT_DAMAGE*2",
         "in-range hit deals one damage"),
        ("event-delay","time_ms+0.01 >= event.timeMs","time_ms+0.01 >= event.timeMs+70.0",
         "event latency bounded"),
        ("wall-floor-collision-disabled","player.collision_mask = 1","player.collision_mask = 0",
         "spawn grounded"),
    ]
    results=[]
    for name, old,new,expected in faults:
        with tempfile.TemporaryDirectory(prefix="cas-gameplay-fault-") as tmp:
            target=Path(tmp)/"arena"
            shutil.copytree(root,target,ignore=shutil.ignore_patterns(".godot"))
            script=target/"arena.gd"
            original=script.read_text()
            if original.count(old)!=1:
                raise ValueError(f"Fault target not unique: {name}")
            script.write_text(original.replace(old,new,1))
            result=subprocess.run([executable,"--headless","--path",str(target),"--fixed-fps","60","--","--validate"],
                                  capture_output=True,text=True,timeout=45)
            lines=[line.removeprefix("CAS_GAMEPLAY_RESULT ") for line in result.stdout.splitlines()
                   if line.startswith("CAS_GAMEPLAY_RESULT ")]
            checks=json.loads(lines[0])["checks"] if len(lines)==1 else []
            caught=bool(result.returncode and any(not c["pass"] and expected in c["name"] for c in checks)
                        and "SCRIPT ERROR" not in result.stderr)
            results.append({"fault":name,"caught":caught,"expectedFailure":expected})
            print(("CAUGHT " if caught else "MISSED ")+name,flush=True)
    if not all(r["caught"] for r in results):
        raise RuntimeError(f"Gameplay fault audit failed: {results}")
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,help="retain a new playable project and reports")
    parser.add_argument("--rates",type=int,nargs="+",default=[30,60,120])
    parser.add_argument("--fault-audit",action="store_true")
    args=parser.parse_args()
    executable=shutil.which("godot") or shutil.which("godot4")
    if not executable:
        raise SystemExit("Godot unavailable; gameplay acceptance NOT run")
    if args.output:
        root=args.output.resolve()
        root.mkdir(parents=True,exist_ok=False)
        result={"fixture":build(root),"runtime":run(root,executable,args.rates)}
        if args.fault_audit:
            result["faultAudit"]=fault_audit(root,executable)
        write_json(root/"gameplay-report.json",result)
    else:
        with tempfile.TemporaryDirectory(prefix="cas-gameplay-") as tmp:
            root=Path(tmp)
            result={"fixture":build(root),"runtime":run(root,executable,args.rates)}
            if args.fault_audit:
                result["faultAudit"]=fault_audit(root,executable)
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()

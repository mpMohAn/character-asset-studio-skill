"""Deterministic packing, timing, pivot and failure-path regressions."""
import hashlib
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from test_scripts import ROOT, load_module

atlas = load_module("pack_atlas",ROOT/"scripts/pack_atlas.py")


class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.manifest=self.root/"frames.json"
        self.data={"schemaVersion":"1.0.0","atlasId":"test","frames":[],"animations":[]}
        master=json.loads((ROOT/"assets/templates/dna-character.template.json").read_text())
        master.update(assetId="character.test",status="design-locked")
        master["approval"]["designLock"]=True
        master["locks"]=dict.fromkeys(master["locks"],"locked")
        self.master=self.root/"master.json";self.master.write_text(json.dumps(master))

    def add(self,key,size,box,pivot,duration=100,color=(100,130,170,180)):
        image=Image.new("RGBA",size)
        image.paste(color,box)
        image.save(self.root/f"{key}.png")
        self.data["frames"].append({"id":key,"file":f"{key}.png","approved":True,
             "approval":{"by":"test-reviewer","at":"2026-12-22T00:00:00Z",
                         "sha256":hashlib.sha256((self.root/f"{key}.png").read_bytes()).hexdigest()},
             "master":{"assetId":"character.test","version":"1.0.0","specRef":"master.json",
                       "sha256":hashlib.sha256(self.master.read_bytes()).hexdigest()},
             "pivotPx":pivot,"durationMs":duration})
        return image

    def save(self):
        self.manifest.write_text(json.dumps(self.data))

    def sample(self):
        self.add("a",(30,30),(4,8,24,28),[14,28],80)
        self.add("b",(36,32),(10,4,30,24),[20,24],120,color=(200,50,30,255))
        self.data["animations"]=[{"id":"walk","frames":["a","b","a"],"loop":True,
                                  "events":[{"id":"hit","timeMs":80},{"id":"end","timeMs":279}]}]
        self.save()

    def test_roundtrip_pixels_extrusion_padding_and_timing(self):
        self.sample()
        target=self.root/"out"
        data=atlas.pack(self.manifest,target,max_size=64,previews=True)
        self.assertEqual(atlas.verify(self.manifest,target)["frames"],2)
        self.assertEqual(data["animations"]["walk"]["totalDurationMs"],280)
        self.assertEqual(data["animations"]["walk"]["events"][0]["frameIndex"],1)
        self.assertEqual(data["animations"]["walk"]["events"][1]["offsetMs"],79)
        f=data["frames"]["a"]
        with Image.open(target/data["pages"][f["page"]]["image"]) as image:
            x,y=f["frame"]["x"],f["frame"]["y"]
            self.assertEqual(image.getpixel((x,y)),(100,130,170,180))
            self.assertEqual(image.getpixel((x-2,y-2)),(100,130,170,180))
            self.assertEqual(image.getpixel((x-3,y)),(0,0,0,0))
        with Image.open(target/"preview-walk.png") as image:
            self.assertEqual(image.n_frames,3)
            pivot=data["animations"]["walk"]["preview"]["pivotPx"]
            for index,time in enumerate((80,120,80)):
                image.seek(index)
                self.assertEqual(image.info["duration"],time)
                self.assertEqual(image.convert("RGBA").getchannel("A").getbbox()[3],pivot[1])

    def test_deterministic_bytes(self):
        self.sample()
        first,second=self.root/"first",self.root/"second"
        for path in (first,second):
            atlas.pack(self.manifest,path,max_size=64,previews=True)
        self.assertEqual({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in first.iterdir()},
                         {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in second.iterdir()})

    def test_multiple_pages_and_engine_metadata(self):
        for i in range(5):
            self.add(f"f{i}",(32,32),(2,2,30,30),[16,30])
        self.save()
        output=self.root/"pack"
        data=atlas.pack(self.manifest,output,max_size=64)
        self.assertGreater(len(data["pages"]),1)
        phaser=json.loads((output/"phaser-multiatlas.json").read_text())
        self.assertEqual(sum(len(t["frames"]) for t in phaser["textures"]),5)
        for page in data["pages"]:
            self.assertEqual(page["width"] & (page["width"]-1),0)
            self.assertEqual(page["height"] & (page["height"]-1),0)
        unity=json.loads((output/"unity-layout.json").read_text())["frames"]["f0"]
        native=data["frames"]["f0"]
        self.assertEqual(unity["rectBottomLeft"]["y"],data["pages"][native["page"]]["height"]-native["frame"]["y"]-native["frame"]["h"])
        self.assertEqual(unity["trimmedPivotPxTopLeft"],[14,28])
        godot=json.loads((output/"godot-layout.json").read_text())["frames"]["f0"]
        self.assertEqual(godot["margin"],{"x":2,"y":2,"w":4,"h":4})

    def test_random_rectangles_nonoverlap(self):
        rng=random.Random(72)
        for i in range(30):
            w,h=rng.randint(5,30),rng.randint(5,30)
            self.add(f"f{i}",(w+4,h+4),(2,2,w+2,h+2),[2,h+2])
        self.save()
        output=self.root/"random"
        atlas.pack(self.manifest,output,max_size=64)
        self.assertEqual(atlas.verify(self.manifest,output)["frames"],30)

    def test_incremental_pruning_matches_full_pruning(self):
        rng=random.Random(913)
        def reference(free,used):
            result=[]
            X,Y,W,H=used
            for r in free:
                if not atlas.intersect(r,used):
                    result.append(r);continue
                x,y,w,h=r
                if X>x: result.append((x,y,X-x,h))
                if X+W<x+w: result.append((X+W,y,x+w-X-W,h))
                if Y>y: result.append((x,y,w,Y-y))
                if Y+H<y+h: result.append((x,Y+H,w,y+h-Y-H))
            unique=sorted(set(result))
            return [r for r in unique if not any(r!=s and atlas.contains(s,r) for s in unique)]
        free=[(0,0,256,256)]
        for _ in range(300):
            if not free:break
            x,y,w,h=rng.choice(free)
            used=(x,y,rng.randint(1,min(w,20)),rng.randint(1,min(h,20)))
            expected=reference(free,used)
            free=atlas.split_free(free,used)
            self.assertEqual(free,expected)

    def test_reject_unapproved_duplicate_invalid_pivot_event(self):
        self.sample()
        for mutation in ("unapproved","duplicate","pivot","event","path"):
            with self.subTest(mutation=mutation):
                original=json.loads(json.dumps(self.data))
                if mutation=="unapproved": self.data["frames"][0]["approved"]=False
                if mutation=="duplicate": self.data["frames"].append(self.data["frames"][0])
                if mutation=="pivot": self.data["frames"][0]["pivotPx"]=[31,30]
                if mutation=="event": self.data["animations"][0]["events"][0]["timeMs"]=280
                if mutation=="path": self.data["frames"][0]["file"]="../not-allowed.png"
                self.save()
                with self.assertRaises(ValueError):
                    atlas.pack(self.manifest,self.root/"bad",max_size=64)
                self.assertFalse((self.root/"bad").exists())
                self.data=original

    def test_reject_oversize_and_existing_output(self):
        self.sample()
        with self.assertRaises(ValueError):
            atlas.pack(self.manifest,self.root/"oversize",max_size=16)
        out=self.root/"exists";out.mkdir()
        with self.assertRaises(FileExistsError):
            atlas.pack(self.manifest,out,max_size=64)

    def test_source_or_atlas_tampering(self):
        self.sample();out=self.root/"out"
        atlas.pack(self.manifest,out,max_size=64)
        p=out/"atlas-000.json"
        original=p.read_bytes()
        data=json.loads(original)
        data["frames"]["a"]["frame"]["x"]+=1
        p.write_text(json.dumps(data))
        with self.assertRaises(ValueError): atlas.verify(self.manifest,out)
        p.write_bytes(original)
        with Image.open(self.root/"a.png") as source:
            im=source.convert("RGBA")
        im.putpixel((10,10),(1,2,3,255));im.save(self.root/"a.png")
        with self.assertRaises(ValueError): atlas.verify(self.manifest,out)

    def test_cli(self):
        self.sample()
        command=[sys.executable,str(ROOT/"scripts/pack_atlas.py")]
        out=self.root/"cli"
        result=subprocess.run(command+["pack",str(self.manifest),str(out),"--max-size","64"],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(json.loads(result.stdout)["valid"])
        result=subprocess.run(command+["verify",str(self.manifest),str(out)],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_approval_hash_blocks_repack(self):
        self.sample()
        Image.new("RGBA",(30,30),"red").save(self.root/"a.png")
        with self.assertRaisesRegex(ValueError,"approval"):
            atlas.pack(self.manifest,self.root/"out",max_size=64)

    def test_master_spec_change_blocks_repack(self):
        self.sample()
        data=json.loads(self.master.read_text());data["style"]["medium"]="changed"
        self.master.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,"master spec identity/version/hash"):
            atlas.pack(self.manifest,self.root/"out",max_size=64)

    def test_cross_page_animation_rejected(self):
        self.add("a",(64,64),(0,0,60,60),[30,60])
        self.add("b",(64,64),(0,0,60,60),[30,60])
        self.data["animations"]=[{"id":"walk","frames":["a","b"]}]
        self.save()
        with self.assertRaisesRegex(ValueError,"spans atlas pages"):
            atlas.pack(self.manifest,self.root/"out",max_size=128,padding=20)

    def test_all_export_metadata_checked(self):
        self.sample();out=self.root/"out"
        atlas.pack(self.manifest,out,max_size=64,previews=True)
        for name in ("godot-layout.json","unity-layout.json","animations.json","atlas-000.json","phaser-multiatlas.json","preview-walk.png"):
            with self.subTest(name=name):
                path=out/name; original=path.read_bytes()
                if name=="atlas-000.json":
                    data=json.loads(original);data["animations"]={};path.write_text(json.dumps(data))
                elif name=="phaser-multiatlas.json":
                    data=json.loads(original);data["textures"][0]["frames"]=[];path.write_text(json.dumps(data))
                elif name.endswith(".json"):
                    path.write_text("{}")
                else:
                    path.write_bytes(original+b"tampered")
                with self.assertRaises((ValueError,KeyError)):
                    atlas.verify(self.manifest,out)
                path.write_bytes(original)

    def test_threshold_trim_and_anchor(self):
        self.add("a",(32,32),(10,10,20,20),[16,20])
        path=self.root/"a.png"
        with Image.open(path) as opened: image=opened.copy()
        image.putpixel((0,0),(1,2,3,1));image.save(path)
        self.data["frames"][0]["approval"]["sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
        self.data["alphaThreshold"]=24;self.save()
        data=atlas.pack(self.manifest,self.root/"out",max_size=64)
        f=data["frames"]["a"]
        self.assertEqual(f["spriteSourceSize"],{"x":10,"y":10,"w":10,"h":10})
        self.assertEqual(f["anchor"],{"x":.5,"y":.625})

    def test_overlap_with_identical_pixels_is_rejected(self):
        for key in ("a","b"):
            self.add(key,(32,32),(4,4,24,24),[14,24])
        self.save();out=self.root/"out"
        atlas.pack(self.manifest,out,max_size=64)
        def edit(name,fn):
            path=out/name;data=json.loads(path.read_text());fn(data);path.write_text(json.dumps(data))
        def canonical(data):
            for field in ("frame","allocation"):
                data["frames"]["b"][field]=data["frames"]["a"][field]
        edit("atlas.json",canonical)
        edit("atlas-000.json",lambda d:d["frames"].update(b=d["frames"]["a"]))
        edit("phaser-multiatlas.json",lambda d:d["textures"][0]["frames"].__setitem__(1,{**d["textures"][0]["frames"][0],"filename":"b"}))
        for engine in ("godot","unity"):
            edit(f"{engine}-layout.json",lambda d:d["frames"].update(b=d["frames"]["a"]))
        with self.assertRaisesRegex(ValueError,"overlapping"):
            atlas.verify(self.manifest,out)

    def test_nonloop_preview(self):
        self.sample()
        self.data["animations"][0]["loop"]=False;self.save()
        out=self.root/"out"
        atlas.pack(self.manifest,out,max_size=64,previews=True)
        with Image.open(out/"preview-walk.png") as opened:
            self.assertEqual(opened.info["loop"],1)

    def test_other_format_and_animated_input_rejected(self):
        self.add("a",(32,32),(4,4,24,24),[14,24])
        path=self.root/"a.png"
        for kind in ("JPEG","animated"):
            if kind=="JPEG":
                Image.new("RGB",(32,32),"red").save(path,format="JPEG")
            else:
                Image.new("RGBA",(32,32),"red").save(path,format="PNG",save_all=True,
                    append_images=[Image.new("RGBA",(32,32),"blue")],duration=100)
            self.data["frames"][0]["approval"]["sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
            self.save()
            with self.assertRaisesRegex(ValueError,"single-frame PNG/WebP"):
                atlas.pack(self.manifest,self.root/"out",max_size=64)

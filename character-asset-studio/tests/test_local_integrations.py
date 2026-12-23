"""Test local adapter contracts without downloading model weights."""
import argparse
import json
import os
import struct
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_scripts import ROOT, load_module

local=load_module("local_ai",ROOT/"scripts/local_ai.py")
glb=load_module("inspect_glb",ROOT/"scripts/inspect_glb.py")


class AdapterTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.model=self.root/"model.onnx"
        self.model.write_bytes(b"test fixture, not weights")
        self.record={"schemaVersion":"1.0.0","adapter":"birefnet-onnx","modelId":"test-fixture",
                     "revision":"test","path":"model.onnx","license":"MIT","licenseReviewed":True,
                     "licenseUrl":"https://example.invalid/license","sourceUrl":"https://example.invalid/model",
                     "sha256":local.fingerprint(self.model),"architecture":"birefnet-general-lite-1024-logits",
                     "selfContained":True}
        self.path=self.root/"receipt.json"

    def save(self):
        self.path.write_text(json.dumps(self.record))

    def test_license_and_hash_gate(self):
        self.save()
        with self.assertRaisesRegex(ValueError,"trusted catalogue"):
            local.receipt(self.path,"birefnet-onnx")
        trusted=patch.object(local,"TRUSTED_MODELS",(self.record.copy(),))
        trusted.start();self.addCleanup(trusted.stop)
        self.assertEqual(local.receipt(self.path,"birefnet-onnx")[1],self.model)
        for field,value in (("license","CC-BY-NC-4.0"),("licenseReviewed",False),("sha256","0"*64),
                            ("adapter","openclip"),("selfContained",False),("licenseUrl","http://example.invalid/license"),
                            ("modelId","untrusted-model")):
            with self.subTest(field=field):
                before=self.record[field];self.record[field]=value;self.save()
                with self.assertRaises(ValueError):local.receipt(self.path,"birefnet-onnx")
                self.record[field]=before
        self.save();self.model.write_bytes(b"changed")
        with self.assertRaises(ValueError):local.receipt(self.path,"birefnet-onnx")

    def test_directory_fingerprint_and_symlink(self):
        folder=self.root/"weights";folder.mkdir()
        (folder/"a").write_text("a");(folder/"b").write_text("b")
        digest=local.fingerprint(folder)
        self.assertEqual(digest,local.fingerprint(folder))
        (folder/"b").write_text("c")
        self.assertNotEqual(digest,local.fingerprint(folder))
        (folder/"linked").symlink_to(self.model)
        with self.assertRaises(ValueError):local.fingerprint(folder)

    def test_doctor_no_heavy_imports_and_fallback(self):
        with patch.object(local,"installed",return_value=False),patch.object(local,"apple_silicon",return_value=False):
            report=local.doctor()
            self.assertTrue(all(not adapter["runtimeDetected"] for adapter in report["adapters"].values()))
            self.assertIn("Pillow",report["defaultPath"])

    def test_generation_flags_and_prompt_as_data(self):
        help_text="--model --base-model --prompt --width --height --seed --steps --output --low-ram"
        prompt="text ; echo not a shell command"
        result=local.generation_command("mflux-generate",help_text,self.root,prompt,512,512,42,4,self.root/"output.png")
        self.assertIn("--prompt="+prompt,result)
        self.assertIn("--prompt=--output",local.generation_command("mflux-generate",help_text,self.root,"--output",512,512,42,4,self.root/"out"))
        self.assertIn("--low-ram",result)
        with self.assertRaises(ValueError):local.generation_command("mflux-generate","--model",self.root,prompt,512,512,42,4,self.root/"out")
        with self.assertRaises(ValueError):local.generation_command("mflux-generate",help_text,self.root,prompt,2048,2048,42,4,self.root/"out")

    def test_generate_mocked_runtime_and_atomic_publish(self):
        weights=self.root/"weights";weights.mkdir();(weights/"w.safetensors").write_bytes(b"fixture")
        self.record.update(adapter="mflux-schnell",modelId="black-forest-labs/FLUX.1-schnell",
                           path="weights",license="Apache-2.0",quantizationBits=4,sha256=local.fingerprint(weights))
        self.save()
        args=argparse.Namespace(receipt=self.path,output=self.root/"gen",width=512,height=512,
                                seed=42,steps=4,prompt="original prop",timeout=30)
        def fake_run(command,**kwargs):
            if "--help" in command:
                return types.SimpleNamespace(returncode=0,stdout="--model --base-model --prompt --width --height --seed --steps --output --low-ram",stderr="")
            self.assertEqual(kwargs["env"]["HF_HUB_OFFLINE"],"1")
            Image.new("RGB",(512,512)).save(command[command.index("--output")+1])
            return types.SimpleNamespace(returncode=0,stdout="",stderr="")
        with patch.object(local,"TRUSTED_MODELS",(self.record.copy(),)),patch.object(local,"apple_silicon",return_value=True),patch.object(local.shutil,"which",return_value="mflux-generate"),patch.object(local.subprocess,"run",side_effect=fake_run):
            result=local.generate(args)
            self.assertEqual(result["seed"],42)
            self.assertTrue((args.output/"receipt.json").is_file())
            with self.assertRaises(FileExistsError):local.generate(args)
        with patch.object(local,"apple_silicon",return_value=False):
            args.output=self.root/"other"
            with self.assertRaises(ValueError):local.generate(args)

    def test_manual_cutout_preserves_rgb_and_alpha(self):
        source=self.root/"source.png";mask=self.root/"mask.png"
        Image.new("RGBA",(8,8),(15,25,35,128)).save(source)
        Image.new("L",(8,8),128).save(mask)
        out=self.root/"out"
        result=local.cutout(argparse.Namespace(source=source,output=out,mask=mask,receipt=None,refine_foreground=False))
        with Image.open(out/"cutout.png") as image:
            self.assertEqual(image.getpixel((0,0)),(15,25,35,64))
        self.assertEqual(result["status"],"review")
        self.assertEqual(result["sourceSha256"],local.file_hash(source))

    def test_manual_mask_size_and_failed_publish(self):
        with self.assertRaises(ValueError):
            local.apply_mask(Image.new("RGBA",(4,4)),Image.new("L",(3,3)))
        output=self.root/"failure"
        def fail(stage):
            (stage/"partial.png").write_text("partial")
            raise ValueError("simulated failure")
        with self.assertRaises(ValueError):local.publish(output,fail)
        self.assertFalse(output.exists())
        self.assertFalse(list(self.root.glob(".cas-local-*")))

    @unittest.skipUnless(local.installed("numpy"),"optional NumPy mock coverage")
    def test_onnx_preprocess_and_output_with_fake_session(self):
        import numpy as np
        class FakeSession:
            def __init__(self,*a,**kw):
                if kw["providers"]!=["CPUExecutionProvider"]:raise AssertionError("CPU only")
            def get_inputs(self):return [types.SimpleNamespace(shape=["batch",3,1024,1024],type="tensor(float)",name="image")]
            def run(self,_,inputs):
                assert inputs["image"].shape==(1,3,1024,1024)
                return [np.array([[[[-20,20],[-20,20]]]],dtype=np.float32)]
        fake=types.SimpleNamespace(InferenceSession=FakeSession,SessionOptions=types.SimpleNamespace)
        with patch.dict("sys.modules",{"onnxruntime":fake}):
            mask=local.infer_birefnet(Image.new("RGB",(2,2)),self.model)
        self.assertEqual(list(mask.get_flattened_data() if hasattr(mask,"get_flattened_data") else mask.getdata()),[0,255,0,255])



    @unittest.skipUnless(local.installed("numpy"),"optional NumPy mock coverage")
    def test_foreground_refinement_changes_partial_rgb_only(self):
        import numpy as np
        image=Image.new("RGBA",(3,1))
        image.putdata([(10,20,30,0),(10,20,30,128),(10,20,30,255)])
        fake=types.SimpleNamespace(estimate_foreground_ml=lambda rgb,alpha:np.ones_like(rgb))
        with patch.dict("sys.modules",{"pymatting":fake}):
            result=local.refine_foreground(image)
        self.assertEqual([result.getpixel((x,0)) for x in range(3)],
                         [(10,20,30,0),(255,255,255,128),(10,20,30,255)])

    @unittest.skipUnless(local.installed("numpy"),"optional NumPy mock coverage")
    def test_similarity_mocked_local_checkpoint_and_score(self):
        import numpy as np
        from contextlib import nullcontext
        model=self.root/"model.safetensors";model.write_bytes(b"fixture")
        self.record.update(adapter="openclip",path=model.name,sha256=local.fingerprint(model),architecture="ViT-B-32")
        self.save()
        a=self.root/"a.png";b=self.root/"b.png"
        Image.new("RGBA",(4,4),(40,50,60,255)).save(a)
        Image.new("RGBA",(4,4),(90,100,110,255)).save(b)
        class Tensor:
            def __init__(self,data):self.data=np.asarray(data)
            def norm(self,dim,keepdim):return Tensor(np.linalg.norm(self.data,axis=dim,keepdims=keepdim))
            def float(self):return self
            def to(self,device):return self
            def __le__(self,n):return Tensor(self.data<=n)
            def __truediv__(self,other):return Tensor(self.data/other.data)
            def __mul__(self,other):return Tensor(self.data*other.data)
            def __getitem__(self,i):return Tensor(self.data[i])
            def __bool__(self):return bool(self.data)
            def all(self):return bool(self.data.all())
            def any(self):return bool(self.data.any())
            def sum(self):return Tensor(self.data.sum())
            def clamp(self,a,b):return Tensor(np.clip(self.data,a,b))
            def cpu(self):return self
            def item(self):return self.data.item()
        fake_torch=types.SimpleNamespace(no_grad=nullcontext,stack=lambda images:Tensor([1,2]),
                                         isfinite=lambda t:Tensor(np.isfinite(t.data)))
        network=types.SimpleNamespace(eval=lambda:None,encode_image=lambda images:Tensor([[1,0],[0,1]]))
        def create(architecture,**kwargs):
            self.assertEqual(architecture,"ViT-B-32")
            self.assertEqual(kwargs["pretrained"],str(model))
            self.assertFalse(kwargs["pretrained_image"])
            return network,None,lambda im: im
        fake_clip=types.SimpleNamespace(create_model_and_transforms=create)
        args=argparse.Namespace(receipt=self.path,reference=a,candidate=b,device="cpu",threshold=.5)
        with patch.object(local,"TRUSTED_MODELS",(self.record.copy(),)),patch.dict("sys.modules",{"torch":fake_torch,"open_clip":fake_clip}),patch.object(local,"doctor",return_value={"adapters":{"openclip":{"runtimeDetected":True}}}):
            result=local.similarity(args)
        self.assertEqual(result["cosineSimilarity"],0)
        self.assertTrue(result["belowThreshold"])
        self.assertEqual(result["status"],"review")

    def test_environment_allowlist(self):
        with patch.dict(os.environ,{"AWS_SECRET_ACCESS_KEY":"test","GITHUB_TOKEN":"test","HTTP_PROXY":"test","CUSTOM_SECRET":"test"}):
            env=local.offline_env()
        for name in ("AWS_SECRET_ACCESS_KEY","GITHUB_TOKEN","HTTP_PROXY","CUSTOM_SECRET"):
            self.assertNotIn(name,env)
        self.assertEqual(env["HF_HUB_OFFLINE"],"1")

    def test_https_independent_of_catalogue(self):
        self.record["licenseUrl"]="http://example.invalid/license"
        self.save()
        with patch.object(local,"TRUSTED_MODELS",(self.record.copy(),)):
            with self.assertRaisesRegex(ValueError,"HTTPS"):
                local.receipt(self.path,"birefnet-onnx")


def write_glb(path,data,binary=b""):
    raw=json.dumps(data).encode()
    raw+=b" "*((-len(raw))%4)
    chunks=struct.pack("<I4s",len(raw),b"JSON")+raw
    if binary:
        binary+=b"\x00"*((-len(binary))%4)
        chunks+=struct.pack("<I4s",len(binary),b"BIN\x00")+binary
    path.write_bytes(struct.pack("<4sII",b"glTF",2,len(chunks)+12)+chunks)


class GLBTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/"scene.glb"

    def test_inventory_and_requested_capabilities(self):
        data={"asset":{"version":"2.0"},"buffers":[{"byteLength":4}],
              "bufferViews":[{"buffer":0,"byteLength":4}],
              "accessors":[{"bufferView":0,"count":1}],
              "meshes":[{"primitives":[{"attributes":{"POSITION":0,"JOINTS_0":0,"WEIGHTS_0":0}}]}],
              "nodes":[{"mesh":0,"skin":0},{"name":"root"}],"skins":[{"joints":[1]}],
              "animations":[{"samplers":[{"input":0,"output":0}],"channels":[{"sampler":0,"target":{"node":1,"path":"translation"}}]}]}
        write_glb(self.path,data,b"1234")
        result=glb.inspect(self.path,True,True,True)
        self.assertEqual(result["status"],"pass",result)
        self.assertEqual(result["skins"][0]["jointCount"],1)
        self.assertEqual(result["animations"][0]["channelCount"],1)

    def test_external_resource_never_loaded(self):
        write_glb(self.path,{"asset":{"version":"2.0"},"images":[{"uri":"https://example.invalid/texture.png"}]})
        report=glb.inspect(self.path,self_contained=True)
        self.assertEqual(report["status"],"review")
        self.assertEqual(len(report["externalResources"]),1)

    def test_invalid_buffers_and_cycle(self):
        write_glb(self.path,{"asset":{"version":"2.0"},"buffers":[{"byteLength":100}],
            "bufferViews":[{"buffer":0,"byteOffset":95,"byteLength":10}],
            "nodes":[{"children":[1]},{"children":[0]}] },b"1234")
        result=glb.inspect(self.path,require_skin=True)
        for term in ("BIN","byte range","cycle","skin"):
            self.assertTrue(any(term in msg for msg in result["issues"]),result)

    def test_truncated_container(self):
        write_glb(self.path,{"asset":{"version":"2.0"}})
        self.path.write_bytes(self.path.read_bytes()[:-1])
        with self.assertRaises(ValueError):glb.inspect(self.path)

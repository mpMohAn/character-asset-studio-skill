"""Dependency-free structural GLB inspection tests."""
import json
import struct
import tempfile
import unittest
from pathlib import Path
from test_scripts import ROOT, load_module

glb=load_module("inspect_glb",ROOT/"scripts/inspect_glb.py")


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

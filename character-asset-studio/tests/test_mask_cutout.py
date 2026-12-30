"""Core mask cutout, legacy command migration and dependency boundary."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from test_scripts import ROOT, load_module

mask = load_module("mask_cutout", ROOT/"scripts/mask_cutout.py")
legacy = load_module("local_ai", ROOT/"scripts/local_ai.py")


class MaskTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root/"source.png"
        self.mask = self.root/"mask.png"
        self.output = self.root/"output"
        Image.new("RGBA",(8,8),(15,25,35,128)).save(self.source)
        Image.new("L",(8,8),128).save(self.mask)

    def test_manual_cutout_preserves_rgb_alpha_and_receipt(self):
        report=mask.cutout(self.source,self.output,self.mask)
        with Image.open(self.output/"cutout.png") as image:
            self.assertEqual(image.getpixel((0,0)),(15,25,35,64))
        self.assertEqual(report["status"],"review")
        self.assertEqual(report["sourceSha256"],mask.file_hash(self.source))
        self.assertEqual(report["inputMaskSha256"],mask.file_hash(self.mask))
        self.assertEqual(report["sha256"],mask.file_hash(self.output/"cutout.png"))
        self.assertEqual(report,json.loads((self.output/"receipt.json").read_text()))
        with self.assertRaises(FileExistsError):
            mask.cutout(self.source,self.output,self.mask)

    def test_reject_wrong_size_and_mask_mode(self):
        for mode,size in (("RGB",(8,8)),("L",(3,3))):
            Image.new(mode,size).save(self.mask)
            with self.assertRaises(ValueError):
                mask.cutout(self.source,self.output,self.mask)
            self.assertFalse(self.output.exists())

    def test_publish_failure_cleans_staging(self):
        def fail(stage):
            (stage/"partial.png").write_text("partial")
            raise ValueError("simulated failure")
        with self.assertRaises(ValueError):
            mask.publish(self.output,fail)
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.root.glob(".cas-local-*")))

    def test_core_cli_and_legacy_manual_command(self):
        args=list(map(str,(self.source,self.output)))+["--mask",str(self.mask)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(mask.main(args),0)
            self.assertEqual(mask.main(args),2)
            args[1]=str(self.root/"legacy")
            self.assertEqual(legacy.main(["cutout",*args]),0)
        self.assertEqual((self.output/"cutout.png").read_bytes(),
                         (self.root/"legacy"/"cutout.png").read_bytes())

    def test_legacy_does_not_dispatch_models(self):
        for args in (["doctor"],["generate"],["similarity"],["fingerprint"],
                     ["cutout","a","b","--receipt=model.json"],
                     ["cutout","a","b","--mask","c","--refine-foreground"]):
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(legacy.main(args),2)
            self.assertIn("extensions/cas-local-ai",stderr.getvalue())

    def test_core_has_no_model_imports_or_receipts(self):
        # Run the actual core CLI with forbidden ML modules blocked, even if installed.
        script = """
import importlib.abc, runpy, sys
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, *args):
        if fullname.split('.')[0] in {'numpy','torch','open_clip','onnxruntime','pymatting','mlx','mflux'}:
            raise AssertionError('unexpected local runtime import: '+fullname)
sys.meta_path.insert(0,Block())
script=sys.argv.pop(1)
sys.argv[0]=script
runpy.run_path(script,run_name='__main__')
"""
        result=subprocess.run([sys.executable,"-c",script,str(ROOT/"scripts/mask_cutout.py"),
                               str(self.source),str(self.output),"--mask",str(self.mask)],
                              capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse((ROOT/"assets/templates/local-model.template.json").exists())
        self.assertFalse((ROOT/"references/local-integrations.md").exists())

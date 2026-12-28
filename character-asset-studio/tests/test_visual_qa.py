"""Synthetic discriminating fixtures for the deterministic QA signals."""
import argparse
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
from test_scripts import ROOT, qa
import visual_metrics as metrics


def asset(color=(35,60,80,255), border=None):
    image = Image.new("RGBA",(64,64))
    if border:
        image.paste(border,(11,11,53,53))
    image.paste(color,(12,12,52,52))
    return image


def checker():
    image = Image.new("RGBA",(96,96),"white")
    draw = ImageDraw.Draw(image)
    for y in range(0,96,8):
        for x in range(0,96,8):
            if (x//8+y//8)%2:
                draw.rectangle((x,y,x+7,y+7),fill="#a0a0a0")
    image.paste("#b04080",(34,34,62,62))
    return image


class VisualQATests(unittest.TestCase):
    def inspect(self,image,**kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"asset.png"
            image.save(path)
            config = dict(expected_width=None,expected_height=None,min_padding=0)
            config.update(kwargs)
            return qa.inspect(path,argparse.Namespace(**config))

    def test_dark_halo_detected(self):
        result = self.inspect(asset((230,180,150,255),(0,0,0,128)))
        self.assertEqual(result["status"],"review")
        self.assertGreater(result["visualChecks"]["matte"]["darkPixels"],0)

    def test_wider_and_colored_halos(self):
        for rgb in ((255,255,255),(0,255,0),(128,128,128)):
            image=Image.new("RGBA",(64,64))
            image.paste((*rgb,128),(9,9,55,55))
            image.paste((35,60,80,255),(12,12,52,52))
            self.assertTrue(metrics.matte_report(image)["review"],rgb)

    def test_faint_alpha_subopaque_and_grid(self):
        image=Image.new("RGBA",(64,64))
        image.paste((35,60,80,254),(25,5,40,25))
        image.putpixel((1,1),(35,60,80,5))
        report=self.inspect(image,grid=(2,2))
        self.assertEqual(report["visualChecks"]["alpha"]["opaquePixels"],0)
        self.assertEqual(report["visualChecks"]["alpha"]["distantFaintPixels"],1)
        self.assertTrue(report["visualChecks"]["grid"]["crossings"])
        self.assertTrue(any("no fully opaque" in issue for issue in report["issues"]))
        self.assertTrue(any("haze" in issue for issue in report["issues"]))

    def test_missing_palette_color(self):
        image=asset((220,30,30,255))
        report=metrics.palette_report(image,[[220,30,30],[0,40,240]])
        self.assertEqual(report["outsideShare"],0)
        self.assertTrue(report["review"])
        self.assertEqual(report["missingReferenceSwatches"],[[0,40,240]])

    def test_clean_antialias_and_true_white_outline(self):
        for rgb in [(35,60,80),(255,255,255),(0,0,0)]:
            with self.subTest(rgb=rgb):
                self.assertEqual(self.inspect(asset((*rgb,255),(*rgb,128)))["status"],"pass")

    def test_translucent_profile_explicit_skip(self):
        result = self.inspect(asset(border=(255,255,255,128)),skip_matte=True)
        self.assertEqual(result["status"],"pass")
        self.assertTrue(result["visualChecks"]["matte"]["skipped"])

    def test_repair_preserves_alpha_and_opaque_pixels(self):
        image = asset(border=(255,255,255,128))
        fixed,count = metrics.repair_matte(image)
        self.assertGreater(count,0)
        self.assertEqual(image.getchannel("A").tobytes(),fixed.getchannel("A").tobytes())
        self.assertEqual(image.crop((12,12,52,52)).tobytes(),fixed.crop((12,12,52,52)).tobytes())
        self.assertFalse(metrics.matte_report(fixed)["review"])
        self.assertTrue(metrics.matte_report(image)["review"])

    def test_checkerboard_around_subject(self):
        report = self.inspect(checker())
        self.assertTrue(report["visualChecks"]["checkerboard"]["review"])
        self.assertEqual(report["status"],"review")

    def test_lossy_checkerboard(self):
        import io
        buffer=io.BytesIO()
        checker().convert("RGB").save(buffer,format="JPEG",quality=85)
        buffer.seek(0)
        with Image.open(buffer) as image:
            self.assertTrue(metrics.checkerboard_report(image)["review"])

    def test_small_four_pixel_halo_cluster(self):
        image=asset()
        for x in range(20,24):
            image.putpixel((x,11),(255,255,255,128))
        self.assertTrue(metrics.matte_report(image)["review"])

    def test_stripes_and_actual_alpha_not_checkerboard(self):
        image = Image.new("RGBA",(64,64),"white")
        for x in range(0,64,16):
            image.paste("#aaaaaa",(x,0,x+8,64))
        self.assertFalse(metrics.checkerboard_report(image)["review"])
        self.assertFalse(metrics.checkerboard_report(asset())["review"])

    def test_opaque_contract_opt_in(self):
        image = Image.new("RGBA",(64,64),"green")
        self.assertEqual(self.inspect(image,background="opaque",min_padding=4)["status"],"pass")
        self.assertEqual(self.inspect(image)["status"],"review")
        self.assertEqual(self.inspect(asset(),background="opaque")["status"],"review")

    def test_ciede2000_reference_pairs(self):
        # Published CIEDE2000 supplementary numerical test pairs.
        pairs = [
            ((50,2.6772,-79.7751),(50,0,-82.7485),2.0425),
            ((50,3.1571,-77.2803),(50,0,-82.7485),2.8615),
            ((50,2.8361,-74.0200),(50,0,-82.7485),3.4412),
            ((50,0,0),(50,-1,2),2.3669),
        ]
        for a,b,result in pairs:
            self.assertAlmostEqual(metrics.delta_e00(a,b),result,places=4)
            self.assertAlmostEqual(metrics.delta_e00(b,a),result,places=4)
        self.assertEqual(metrics.delta_e00((30,20,10),(30,20,10)),0)

    def test_palette_ignores_transparent_rgb_and_detects_drift(self):
        image = asset((220,30,30,255))
        image.paste((0,255,0,0),(0,0,10,10))
        close = self.inspect(image,reference_palette=[[220,30,30]])
        self.assertFalse(close["visualChecks"]["palette"]["review"])
        far = self.inspect(image,reference_palette=[[0,40,240]])
        self.assertEqual(far["visualChecks"]["palette"]["outsideShare"],1)
        self.assertEqual(far["status"],"review")

    def test_palette_unavailable_for_translucent_asset(self):
        image = Image.new("RGBA",(32,32),(40,100,220,128))
        self.assertTrue(metrics.palette_report(image,[[40,100,220]])["review"])

    def test_matched_reference_same_and_moved(self):
        source = asset()
        same = metrics.matched_report(source,source)
        self.assertEqual(same["silhouetteIoU"],1)
        self.assertEqual(same["compositeMAE"],0)
        self.assertFalse(same["review"])
        shifted = Image.new("RGBA",(64,64))
        shifted.paste((35,60,80,255),(20,12,60,52))
        self.assertTrue(metrics.matched_report(shifted,source)["review"])
        self.assertTrue(metrics.matched_report(source,Image.new("RGBA",(32,32)))["review"])

    def test_cli_preview_repair_report_and_input_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/"source.png"
            asset(border=(255,255,255,128)).save(source)
            original = source.read_bytes()
            palette = root/"palette.json"
            palette.write_text(json.dumps({"swatches":[{"hex":"#233C50"}]}))
            cmd = [sys.executable,str(ROOT/"scripts/asset_qa.py"),str(source),
                   "--preview",str(root/"preview.png"),"--repair-matte",str(root/"fixed.png"),
                   "--palette-reference",str(palette),"--report",str(root/"report.json")]
            process = subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(process.returncode,1,process.stderr)
            report = json.loads((root/"report.json").read_text())
            self.assertEqual(report["results"][0]["matteRepair"]["outputQA"]["status"],"pass")
            self.assertEqual(original,source.read_bytes())
            with Image.open(root/"preview.png") as preview:
                self.assertEqual(preview.size,(128,172))
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,2)

    def test_cli_corrupt_input_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"broken.png"
            path.write_bytes(b"not a png")
            process = subprocess.run([sys.executable,str(ROOT/"scripts/asset_qa.py"),str(path)],capture_output=True,text=True)
            self.assertEqual(process.returncode,1)
            self.assertEqual(json.loads(process.stdout)["results"][0]["status"],"review")

    def invoke_main(self,*argv):
        out,err=io.StringIO(),io.StringIO()
        with patch.object(sys,"argv",["asset_qa.py",*map(str,argv)]),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            try:
                code=qa.main()
            except SystemExit as exc:
                code=exc.code
        return code,out.getvalue(),err.getvalue()

    def test_qa_cli_direct_batch_and_error_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/"source.png"
            asset().save(source)
            (root/"broken.webp").write_bytes(b"bad")
            code,output,_=self.invoke_main(root,"--report",root/"qa.json")
            self.assertEqual(code,1)
            self.assertEqual(json.loads(output)["summary"],{"files":2,"passed":1,"review":1})
            self.assertEqual(self.invoke_main(source,"--report",source)[0],2)
            self.assertEqual(self.invoke_main(source,"--grid","0x3")[0],2)
            self.assertEqual(self.invoke_main(source,"--alpha-threshold",0)[0],2)
            self.assertEqual(self.invoke_main(source,"--max-baseline-jitter",3)[0],2)
            self.assertEqual(self.invoke_main(source,"--delta-e","nan")[0],2)
            self.assertEqual(self.invoke_main(source,"--min-padding",-1)[0],2)
            self.assertEqual(self.invoke_main(root,"--preview",root/"preview.png")[0],2)
            self.assertEqual(self.invoke_main(source,"--repair-matte",root/"fixed.png","--skip-matte")[0],2)
            self.assertEqual(self.invoke_main(source,"--palette-reference",root/"missing.json")[0],2)
            empty=root/"empty";empty.mkdir()
            self.assertEqual(self.invoke_main(empty)[0],2)
            with patch.object(qa,"inspect",side_effect=Image.DecompressionBombError("oversized")):
                code,output,_=self.invoke_main(source)
                self.assertEqual(code,1)
                self.assertIn("oversized",json.loads(output)["results"][0]["issues"][0])

    def test_qa_cli_direct_correction_and_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/"source.png";reference=root/"reference.png"
            asset(border=(255,255,255,128)).save(source)
            asset().save(reference)
            code,output,_=self.invoke_main(source,"--palette-reference",reference,
                "--matched-reference",reference,"--preview",root/"preview.png",
                "--repair-matte",root/"fixed.png")
            self.assertEqual(code,1)
            report=json.loads(output)["results"][0]
            self.assertTrue(report["matteRepair"]["requiresReview"])
            self.assertGreater(report["matteRepair"]["changedPixels"],0)
            self.assertTrue((root/"preview.png").is_file())
            self.assertTrue((root/"fixed.png").is_file())

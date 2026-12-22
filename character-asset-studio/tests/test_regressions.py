"""Protect existing asset contracts while the v2 architecture evolves."""
import argparse
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from test_scripts import ROOT, load_module, qa

locks = load_module("validate_asset_locks", ROOT / "scripts/validate_asset_locks.py")


def template(name):
    return json.loads((ROOT / "assets/templates" / f"{name}.template.json").read_text())


class AssetQATests(unittest.TestCase):
    def inspect(self, image, width=64):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "asset.png"
            image.save(path)
            return qa.inspect(path, argparse.Namespace(
                expected_width=width, expected_height=64, min_padding=4))

    def test_clean_rgba(self):
        image = Image.new("RGBA", (64, 64))
        image.paste((64, 80, 120, 255), (12, 12, 52, 52))
        report = self.inspect(image)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["visibleBoundingBox"], [12, 12, 52, 52])

    def test_opaque_and_empty(self):
        for alpha, issue in [(255, "fully opaque"), (0, "fully transparent")]:
            with self.subTest(alpha=alpha):
                report = self.inspect(Image.new("RGBA", (64, 64), (0, 0, 0, alpha)))
                self.assertEqual(report["status"], "review")
                self.assertTrue(any(issue in msg for msg in report["issues"]))

    def test_edge_and_size(self):
        image = Image.new("RGBA", (64, 64))
        image.paste((64, 80, 120, 255), (0, 12, 52, 52))
        report = self.inspect(image, width=32)
        self.assertEqual(report["status"], "review")
        for fragment in ("width", "safe margin", "canvas edge"):
            self.assertTrue(any(fragment in msg for msg in report["issues"]))

    @unittest.expectedFailure
    def test_known_gap_white_matte_halo(self):
        # A semi-transparent white border around an otherwise dark solid asset.
        image = Image.new("RGBA", (64, 64))
        image.paste((255, 255, 255, 128), (11, 11, 53, 53))
        image.paste((25, 35, 45, 255), (12, 12, 52, 52))
        self.assertEqual(self.inspect(image)["status"], "review")


class LockRegressionTests(unittest.TestCase):
    def test_v12_compatibility_and_v13_requirements(self):
        data = template("character")
        self.assertEqual(data["schemaVersion"], "1.3")
        garment = data["identity"]["clothing"]["garments"][0]
        garment["closure"].update(type="buttons", totalCount=2,
                                  openPositions=[1], fastenedPositions=[1])
        garment["neckline"]["shape"] = ""
        data["identity"]["body"]["physicalMeasurements"].pop("highChestCircumference")
        newer = locks.validate(data)
        self.assertTrue(any("neckline.shape" in msg for msg in newer))
        self.assertTrue(any("highChestCircumference" in msg for msg in newer))
        data["schemaVersion"] = "1.2"
        older = locks.validate(data)
        self.assertFalse(any("neckline.shape" in msg or "highChestCircumference" in msg for msg in older))
        self.assertTrue(any("open/fastened positions overlap" in msg for msg in older))

    def test_fusion_v14_final_review_is_required(self):
        data = template("fusion")
        self.assertEqual(data["schemaVersion"], "1.4")
        self.assertFalse(any("fusion final review" in msg for msg in locks.validate(data)))
        issues = locks.validate(data, final=True)
        self.assertTrue(any("fusion final review lacks passed status" in msg for msg in issues))
        self.assertTrue(any("fusion final review paletteAndSaturation" in msg for msg in issues))

    def test_equipment_lock_and_invalid_fields(self):
        data = template("equipment")
        data.update(assetId="tool", version="1", status="design-locked", description="Handle")
        data["source"].update(reference="master.png", sourceId="source")
        data["approval"]["designLock"] = True
        data["locks"] = dict.fromkeys(data["locks"], "locked")
        data["dimensions"].update(masterPx={"width":56,"height":56},
            silhouetteBoundsNormalized={"width":.5,"height":.8},
            relativeToCharacter={"lengthInHeadUnits":1,"widthInHeadUnits":.5},
            aspectRatio=.625, allowedScaleRange=[.9,1.1])
        data["geometry"]["silhouette"] = "rectangular"
        data["palette"] = [{"role":"main","hex":"#123456","tolerance":"exact","sourceReference":"master.png"}]
        data["style"].update(medium="raster", edges="crisp", shading="flat")
        data["behavior"].update(function="carry", massClass="light", balancePointNormalized=[.5,.5],
            gripPointsNormalized=[[.5,.8]], requiredHands="one", permittedActions=["hold"])
        data["attachment"]["zOrder"] = "front"
        self.assertEqual(locks.validate(data), [])
        data["palette"][0]["hex"] = "bogus"
        data["behavior"]["gripPointsNormalized"] = [[1.5,.8]]
        issues = locks.validate(data)
        self.assertTrue(any("palette[0]" in msg for msg in issues))
        self.assertTrue(any("invalid point" in msg for msg in issues))

    def test_reference_version_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "spec.json").write_text(json.dumps({"kind":"equipment","assetId":"tool","version":"1"}))
            issues = locks.verify_reference(root, "spec.json", "equipment", "tool", "2", "source")
            self.assertTrue(any("identity/version does not match" in msg for msg in issues))


if __name__ == "__main__":
    unittest.main()

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import visual_review as vr
import repair_patch as rp
import repair_review as rr
from mask_cutout import file_hash


class VisualReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.master, self.candidate, self.dna, self.contract, self.report = [
            self.root / p for p in ("master.png", "candidate.png", "dna.json", "contract.json", "report.json")]
        Image.new("RGBA", (16, 16), (13, 29, 17, 255)).save(self.master)
        Image.new("RGBA", (16, 16), (23, 29, 17, 255)).save(self.candidate)
        spec = json.loads((ROOT / "assets/templates/dna-character.template.json").read_text())
        spec.update(status="design-locked", approval={"designLock": True, "productionLock": False})
        spec["locks"] = {k: "locked" for k in spec["locks"]}
        self.dna.write_text(json.dumps(spec))
        self.c = {"schemaVersion": "1.0", "masterSha256": file_hash(self.master),
                  "dnaSha256": file_hash(self.dna), "intent": "run",
                  "checks": sorted(vr.BASE_CHECKS),
                  "output": {"width": 16, "height": 16, "background": "opaque", "minPadding": 0},
                  "components": [{"id": "pocket", "description": "cargo pocket",
                                  "quantity": 1, "attachment": "right thigh",
                                  "relativeTo": "", "relationship": "below holster",
                                  "visibility": "required-visible"}]}
        self.r = {"schemaVersion": "1.0", "candidateSha256": file_hash(self.candidate),
                  "canvas": [16, 16], "reviewer": "fixture reviewer",
                  "findings": [{"id": k, "status": "pass", "evidence": "fixture observation"}
                               for k in self.c["checks"]] +
                              [{"id": "pocket", "status": "pass", "evidence": "observed", "observedQuantity": 1}]}

    def write(self):
        self.contract.write_text(json.dumps(self.c))
        self.r["contractSha256"] = file_hash(self.contract)
        self.report.write_text(json.dumps(self.r))

    def inspect(self):
        self.write()
        return vr.inspect(self.contract, self.report, self.master, self.dna, self.candidate, file_hash(self.contract))

    def test_pass_and_defect_and_unknown(self):
        self.assertEqual(self.inspect()["status"], "inspection-pass")
        self.r["findings"][-1].update(status="defect", region=[2, 3, 8, 9])
        self.assertEqual(self.inspect()["blocked"], ["pocket"])
        self.r["findings"][-1]["status"] = "uncertain"
        self.assertEqual(self.inspect()["status"], "review")

    def test_missing_duplicate_and_unknown_findings(self):
        original = self.r["findings"][:]
        for rows in (original[:-1], original + original[-1:],
                     original[:-1] + [{"id": "unlocked", "status": "pass", "evidence": "x"}]):
            self.r["findings"] = rows
            with self.assertRaises(ValueError):
                self.inspect()

    def test_count_and_occlusion(self):
        item = self.r["findings"][-1]
        item["observedQuantity"] = 0
        with self.assertRaises(ValueError):
            self.inspect()
        item["status"] = "occluded"
        with self.assertRaises(ValueError):
            self.inspect()
        self.c["components"][0]["visibility"] = "allow-occlusion"
        self.assertEqual(self.inspect()["status"], "inspection-pass")

    def test_hashes_canvas_and_schema(self):
        self.write()
        Image.new("RGBA", (16, 16)).save(self.candidate)
        with self.assertRaisesRegex(ValueError, "stale"):
            vr.inspect(self.contract, self.report, self.master, self.dna, self.candidate, file_hash(self.contract))
        self.r["candidateSha256"] = file_hash(self.candidate)
        self.r["canvas"] = [17, 16]
        with self.assertRaises(ValueError):
            self.inspect()
        self.r["canvas"] = [16, 16]
        self.dna.write_text('{"edit":true}')
        with self.assertRaisesRegex(ValueError, "hash"):
            self.inspect()
        self.c["dnaSha256"] = file_hash(self.dna)
        self.r["findings"][0]["evidence"] = " "
        with self.assertRaises(ValueError):
            self.inspect()

    def test_regions_and_relationship(self):
        item = self.r["findings"][-1]
        item["status"] = "defect"
        with self.assertRaises(ValueError):
            self.inspect()
        for box in ([0, 0, 17, 3], [0, 2, 4, 2], [0.5, 0, 4, 4]):
            item["region"] = box
            with self.assertRaises(ValueError):
                self.inspect()
        item["region"] = [0, 0, 4, 4]
        self.c["components"][0]["relativeTo"] = "missing"
        with self.assertRaises(ValueError):
            self.inspect()
        self.c["components"][0]["relativeTo"] = "other"
        self.c["components"].append(dict(self.c["components"][0], id="other", relativeTo="pocket"))
        with self.assertRaisesRegex(ValueError, "cyclic"):
            self.inspect()

    def test_binding_for_repair_cli(self):
        self.r["findings"][-1].update(status="defect", region=[2, 3, 8, 9])
        self.write()
        edit = self.root / "edit.png"
        Image.new("RGBA", (16, 16), (99, 2, 3, 255)).save(edit)
        mask = self.root / "mask.png"
        m = Image.new("L", (16, 16))
        ImageDraw.Draw(m).rectangle((3, 4, 5, 6), fill=255)
        m.save(mask)
        output = self.root / "out"
        args = list(map(str, (self.candidate, edit, mask, output))) + [
            "--contract", str(self.contract), "--findings", str(self.report),
            "--master", str(self.master), "--dna", str(self.dna), "--frozen-sha", file_hash(self.contract), "--defect", "pocket"]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                rp.main(args + ["--box", "0", "0", "16", "16"])
            with self.assertRaises(SystemExit):
                rp.main(args[:-1] + ["geometry"])
            self.assertEqual(rp.main(args), 0)
        data = json.loads((output / "receipt.json").read_text())
        self.assertEqual(data["inspection"]["defectId"], "pocket")
        self.assertEqual(data["region"], [2, 3, 8, 9])

    def test_frozen_contract_rejects_inventory_omission(self):
        self.write()
        frozen = vr.freeze(self.contract, self.master, self.dna)["contractSha256"]
        self.c["components"] = []
        self.r["findings"].pop()
        self.write()
        with self.assertRaisesRegex(ValueError, "frozen job"):
            vr.inspect(self.contract, self.report, self.master, self.dna, self.candidate, frozen)

    def test_invalid_dna_and_master(self):
        self.dna.write_text("{}")
        self.c["dnaSha256"] = file_hash(self.dna)
        with self.assertRaisesRegex(ValueError, "invalid design-locked DNA"):
            self.inspect()

    def test_multiframe_candidate(self):
        a = Image.new("RGBA", (16, 16), "red")
        b = Image.new("RGBA", (16, 16), "blue")
        a.save(self.candidate, save_all=True, append_images=[b], duration=100)
        self.r["candidateSha256"] = file_hash(self.candidate)
        with self.assertRaisesRegex(ValueError, "multi-frame"):
            self.inspect()

    def test_repair_review_and_feedback(self):
        self.r["findings"][-1].update(status="defect", region=[2, 3, 8, 9])
        self.write()
        frozen = vr.freeze(self.contract, self.master, self.dna)["contractSha256"]
        pre = vr.inspect(self.contract, self.report, self.master, self.dna, self.candidate, frozen)
        pre["defectId"] = "pocket"
        edit = self.root / "edit.png"
        mask = self.root / "mask.png"
        Image.new("RGBA", (16, 16), "red").save(edit)
        m = Image.new("L", (16, 16))
        m.putpixel((3, 4), 255)
        m.save(mask)
        patch = self.root / "patch"
        rp.repair(self.candidate, edit, mask, patch, [2, 3, 8, 9], inspection=pre)
        after = self.root / "after.json"
        self.r["candidateSha256"] = file_hash(patch / "repair.png")
        self.r["findings"][-1].update(status="pass", evidence="fixture corrected")
        after.write_text(json.dumps(self.r))
        def run(output, decision="pending", feedback=""):
            return rr.review(self.contract, self.report, after, self.master, self.dna,
                self.candidate, patch, frozen, "pocket", self.root / output, decision, feedback)
        result = run("accepted", "accepted", "fixture approved")
        self.assertEqual(result["decision"], "accepted")
        self.assertEqual(result["pixelMetrics"]["outsideChangedPixels"], 0)
        self.assertEqual(result["status"], "eligible-for-review")
        for name, digest in result["files"].items():
            self.assertEqual(file_hash(self.root / "accepted" / name), digest)
        self.r["findings"][-1]["status"] = "uncertain"
        after.write_text(json.dumps(self.r))
        with self.assertRaisesRegex(ValueError, "cannot accept"):
            run("bad", "accepted", "fixture")
        self.assertFalse((self.root / "bad").exists())
        self.assertEqual(run("rejected", "rejected", "still uncertain")["status"], "review")
        receipt_path = patch / "receipt.json"
        saved = receipt_path.read_text()
        receipt = json.loads(saved)
        receipt["sourceSha256"] = "0" * 64
        receipt_path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, "receipt does not match"):
            run("forged")
        receipt_path.write_text(saved)
        with self.assertRaisesRegex(ValueError, "explicit feedback"):
            run("missing-feedback", "rejected")
        self.r["candidateSha256"] = file_hash(self.candidate)
        after.write_text(json.dumps(self.r))
        with self.assertRaisesRegex(ValueError, "stale"):
            run("stale")

    def test_cli_and_duplicate_json(self):
        self.write()
        args = [str(self.contract), str(self.report), "--master", str(self.master),
                "--dna", str(self.dna), "--candidate", str(self.candidate), "--frozen-sha", file_hash(self.contract)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(vr.main(args), 0)
            self.r["findings"][-1]["status"] = "uncertain"
            self.write()
            self.assertEqual(vr.main(args), 1)
            self.report.write_text('{"a":1,"a":2}')
            with self.assertRaises(SystemExit) as e:
                vr.main(args)
            self.assertEqual(e.exception.code, 2)


class RepairTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source, self.edit, self.mask, self.output = [
            self.root / p for p in ("base.png", "edit.png", "mask.png", "out")]
        Image.new("RGBA", (10, 10), (11, 22, 33, 0)).save(self.source)
        Image.new("RGBA", (10, 10), (101, 22, 33, 255)).save(self.edit)
        m = Image.new("L", (10, 10))
        ImageDraw.Draw(m).rectangle((2, 2, 4, 4), fill=255)
        m.putpixel((5, 5), 64)
        m.save(self.mask)
        self.box = [2, 2, 6, 6]

    def test_patch_preserves_outside_and_receipt(self):
        r = rp.repair(self.source, self.edit, self.mask, self.output, self.box)
        self.assertEqual(r["outsidePixels"], 90)
        self.assertEqual(r["outsideChangedPixels"], 0)
        self.assertEqual(r["changedPixels"], 10)
        self.assertEqual(r["status"], "review")
        self.assertEqual(r["sha256"], file_hash(self.output / "repair.png"))
        with Image.open(self.output / "repair.png") as im:
            self.assertEqual(im.getpixel((0, 0)), (11, 22, 33, 0))
            self.assertEqual(im.getpixel((2, 2)), (101, 22, 33, 255))
            self.assertNotEqual(im.getpixel((5, 5)), (11, 22, 33, 0))
        with self.assertRaises(FileExistsError):
            rp.repair(self.source, self.edit, self.mask, self.output, self.box)

    def test_rgb_only_drift_at_zero_alpha(self):
        b = Image.new("RGBA", (10, 10), (10, 20, 30, 0))
        changed = b.copy()
        changed.putpixel((0, 0), (11, 20, 30, 0))
        with Image.open(self.mask) as mask:
            with self.assertRaisesRegex(ValueError, "outside-mask"):
                rp.verify_patch(b, changed, mask)

    def test_invalid_repairs(self):
        def run(**kwargs):
            return rp.repair(self.source, self.edit, self.mask, self.output, kwargs.pop("box", self.box), **kwargs)
        for kwargs in ({"box": [2, 2, 4, 4]}, {"max_fraction": .01},
                       {"max_fraction": float("nan")}, {"max_fraction": 1}):
            with self.assertRaises(ValueError):
                run(**kwargs)
        Image.new("L", (10, 10)).save(self.mask)
        with self.assertRaisesRegex(ValueError, "empty"):
            run()
        Image.new("L", (2, 2), 255).save(self.mask)
        with self.assertRaises(ValueError):
            run()
        self.assertFalse(self.output.exists())

    def test_multiframe_repair_inputs(self):
        for path in (self.source, self.edit, self.mask):
            saved = path.read_bytes()
            mode = "L" if path == self.mask else "RGBA"
            a = Image.new(mode, (10, 10), 0)
            b = Image.new(mode, (10, 10), 255)
            a.save(path, save_all=True, append_images=[b], duration=100)
            with self.assertRaisesRegex(ValueError, "multi-frame"):
                rp.repair(self.source, self.edit, self.mask, self.output, self.box)
            path.write_bytes(saved)

    def test_noop_and_cli(self):
        with self.assertRaisesRegex(ValueError, "no pixel"):
            rp.repair(self.source, self.source, self.mask, self.output, self.box)
        args = list(map(str, (self.source, self.edit, self.mask, self.output))) + ["--box", "2", "2", "6", "6"]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(rp.main(args), 0)
            with self.assertRaises(SystemExit) as e:
                rp.main(args)
            self.assertEqual(e.exception.code, 2)

"""Universal DNA contracts and legacy project compatibility."""
import copy
import json
import subprocess
import sys
import unittest
from test_scripts import ROOT, load_module, manifest

dna = load_module("asset_dna", ROOT / "scripts/asset_dna.py")


def draft(kind):
    return json.loads((ROOT / "assets/templates" / f"dna-{kind}.template.json").read_text())


def locked(kind):
    data = draft(kind)
    data["status"] = "design-locked"
    data["approval"]["designLock"] = True
    data["locks"] = dict.fromkeys(data["locks"], "locked")
    return data


class DNATests(unittest.TestCase):
    def test_all_eight_draft_and_locked_domains(self):
        for kind in dna.KINDS:
            with self.subTest(kind=kind):
                self.assertEqual(dna.validate(draft(kind)), [])
                self.assertEqual(dna.validate(locked(kind), ready=True), [])
                self.assertTrue(dna.validate(draft(kind), ready=True))

    def test_wrong_domain_and_no_anatomy(self):
        data = draft("vehicle")
        self.assertNotIn("identity.body", str(data))
        data["domain"] = draft("character")["domain"]
        self.assertTrue(any("vehicleClass" in issue for issue in dna.validate(data)))

    def test_invalid_fields_and_unknown_kind(self):
        for field, value in [("identity", None), ("schemaVersion", "1.3"), ("kind", "unknown"),
                             ("version", "1"), ("locks", []), ("palette", [])]:
            with self.subTest(field=field):
                data = draft("prop")
                data[field] = value
                self.assertTrue(dna.validate(data))
        self.assertTrue(dna.validate([]))

    def test_bad_palette_and_pivot(self):
        data = draft("sprite")
        data["palette"][0]["hex"] = "red"
        data["domain"]["pivot"] = [1.2, 0.5]
        issues = dna.validate(data)
        self.assertTrue(any("hex" in issue for issue in issues))
        self.assertTrue(any("pivot" in issue for issue in issues))

    def test_master_provenance_pair(self):
        data = draft("vehicle")
        data["references"] = [{"ref":"master.png","role":"master"}]
        self.assertTrue(dna.validate(data))
        data["references"][0].update(assetId="vehicle.master",version="1.0.0")
        self.assertEqual(dna.validate(data), [])

    def test_approval_and_archived_gates(self):
        data = locked("creature")
        self.assertTrue(dna.validate(data, final=True))
        inconsistent=copy.deepcopy(data)
        inconsistent["approval"].update(designLock=False,productionLock=True)
        self.assertIn("production lock requires design lock",dna.validate(inconsistent))
        data["status"] = "production-approved"
        data["approval"]["productionLock"] = True
        self.assertTrue(dna.validate(data,final=True))
        data["approval"]["receipt"]={"by":"reviewer","at":"2026-12-22T00:00:00Z","sha256":dna.approval_digest(data)}
        self.assertEqual(dna.validate(data, final=True), [])
        changed=copy.deepcopy(data);changed["approval"]["productionLock"]=False
        self.assertTrue(any("final approval requires" in issue for issue in dna.validate(changed,final=True)))
        changed=copy.deepcopy(data);changed["style"]["medium"]="changed"
        self.assertTrue(dna.validate(changed,final=True))
        data["status"] = "archived"
        self.assertEqual(dna.validate(data), [])
        self.assertTrue(dna.validate(data, ready=True))

    def test_physical_properties_lock(self):
        data = locked("equipment")
        data["physicalProperties"] = {"massClass":"light"}
        self.assertTrue(dna.validate(data))
        data["locks"]["physicalProperties"] = "locked"
        self.assertEqual(dna.validate(data), [])

    def test_variant_changes_only_mutable_data(self):
        master = locked("character")
        variant = copy.deepcopy(master)
        variant["variant"] = {"pose":"running","view":"side"}
        self.assertEqual(dna.compare_variant(master, variant), [])
        variant["domain"]["silhouette"] = "different"
        self.assertTrue(any("domain" in issue for issue in dna.compare_variant(master, variant)))
        variant = copy.deepcopy(master)
        variant["version"] = "2.0.0"
        self.assertTrue(dna.compare_variant(master, variant))

    def test_exact_patterns_and_variant_status(self):
        data=locked("character")
        for field,value in (("assetId","kaia\n"),("version","1.0.0\n")):
            changed=copy.deepcopy(data);changed[field]=value
            self.assertTrue(dna.validate(changed))
        changed=copy.deepcopy(data);changed["palette"][0]["hex"]+="\n"
        self.assertTrue(dna.validate(changed))
        for status in ("draft","archived"):
            changed=copy.deepcopy(data);changed["status"]=status
            self.assertTrue(dna.compare_variant(data,changed))
        changed=copy.deepcopy(data);changed["physicalProperties"]={"massClass":"heavy"}
        self.assertTrue(dna.compare_variant(data,changed))

    def test_cli_draft_ready_exit_codes(self):
        path = ROOT / "assets/templates/dna-vehicle.template.json"
        cmd = [sys.executable, str(ROOT / "scripts/asset_dna.py"), str(path)]
        self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run(cmd + ["--ready"], capture_output=True).returncode, 1)

    def test_project_index_backward_compatibility(self):
        project = manifest.load_json(ROOT / "assets/templates/project.template.json")
        project.pop("assets")
        self.assertEqual(manifest.validate_project(project), [])
        entry = {"assetId":"vehicle.example","kind":"vehicle","version":"1.0.0","specRef":"masters/assets/vehicle.json"}
        project["assets"] = [entry]
        self.assertEqual(manifest.validate_project(project), [])
        project["assets"].append(entry.copy())
        self.assertTrue(any("duplicate asset" in issue for issue in manifest.validate_project(project)))

    def test_project_reference_validation(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            spec=locked("vehicle")
            entry={"assetId":spec["assetId"],"kind":"vehicle","version":spec["version"],"specRef":"vehicle.json"}
            project={"assets":[entry]}
            self.assertTrue(manifest.validate_references(project,root))
            (root/"vehicle.json").write_text(json.dumps(spec))
            self.assertEqual(manifest.validate_references(project,root),[])
            entry["version"]="9.0.0"
            self.assertTrue(manifest.validate_references(project,root))
